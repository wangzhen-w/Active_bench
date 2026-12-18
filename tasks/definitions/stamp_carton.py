"""Point the imprint toward the recessed opening tab of a closed carton."""

import numpy as np
from pydantic import Field, PositiveFloat, model_validator

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Config, Outcome, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg

# Convex hull of the raised rubber artwork in the die frame (mm).
ARROW = np.array([[-16, -4.5], [1, -12], [16, 0], [1, 12], [-16, 4.5]])
IMMEDIATE_SEPARATION_MM = 2.


def layout(seed):
    return (sample_choice(seed, "stamp.plate_deg", (0, 90, 180, 270)),
            sample_choice(seed, "stamp.opening", ("left", "right")),
            sample_choice(seed, "stamp.offset_mm", (-13, 13)))


class StampLimits(Config):
    contact_n: PositiveFloat
    lift_mm: PositiveFloat
    press_n: PositiveFloat
    press_s: PositiveFloat
    separation_mm: float = Field(gt=0, lt=IMMEDIATE_SEPARATION_MM)
    separation_s: PositiveFloat
    tilt_deg: float = Field(gt=0, lt=20.)
    yaw_deg: float = Field(gt=0, lt=45.)
    smear_mm: PositiveFloat
    carton_motion_mm: PositiveFloat

    @model_validator(mode="after")
    def force_thresholds(self):
        if self.press_n <= self.contact_n:
            raise ValueError("The press force must exceed the contact threshold")
        return self


class StampConfig(WorkstationConfig):
    assets = {"Stamp": "arrow_stamp", "Pad": "ink_pad", "Carton": "shipping_carton"}
    success: StampLimits


def impression(pose, limits):
    """The ink transfers at the die's actual XY position, without a second mirror."""
    corners = 1000 * pose[:3, 3] + ARROW @ pose[:3, :2].T
    xy = corners[:, :2]
    inside = bool(np.abs(xy).max() <= 26.)
    tilt = tilt_deg(pose)
    yaw = float(abs(np.degrees(np.arctan2(pose[1, 0], pose[0, 0]))))
    gap = float(pose[2, 3] * 1000)
    correct = inside and abs(gap) <= 1.2 and tilt <= limits.tilt_deg and yaw <= limits.yaw_deg
    return correct, xy, dict(inside=inside, height_mm=gap, min_gap_mm=float(corners[:, 2].min()),
                             tilt_deg=tilt, yaw_deg=yaw)


def ink_mesh(carton):
    """A non-colliding print carried by the lid. Coverage is independent of the task score."""
    from pxr import UsdGeom, UsdShade

    mesh = UsdGeom.Mesh.Define(carton.GetStage(), carton.GetPath().AppendChild("Impression"))
    mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    mesh.CreatePointsAttr([(x*.001, y*.001, 0.) for x, y in
                           [(-16, -4.5), (1, -4.5), (1, 4.5), (-16, 4.5), (1, -12), (16, 0), (1, 12)]])
    mesh.CreateFaceVertexCountsAttr([4, 3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 3, 4, 5, 6])
    ink = UsdShade.Material.Get(carton.GetStage(), carton.GetPath().AppendPath("Looks/Print"))
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(ink)
    mesh.CreateVisibilityAttr(UsdGeom.Tokens.invisible)
    mesh.AddTranslateOp()
    mesh.AddRotateZOp()
    return mesh


def transfer_ink(mesh, carton_from_die, lid_height):
    """Model a single flat, rigid impression. No ink is transferred by the back or handle."""
    from pxr import Gf, UsdGeom

    x, y, z = carton_from_die[:3, 3]
    if abs(z-lid_height) > .002 or carton_from_die[2, 2] < .99:
        return
    yaw = np.degrees(np.arctan2(carton_from_die[1, 0], carton_from_die[0, 0]))
    mesh.GetPrim().GetAttribute("xformOp:translate").Set(Gf.Vec3d(float(x), float(y), float(lid_height + .000055)))
    mesh.GetPrim().GetAttribute("xformOp:rotateZ").Set(float(yaw))
    mesh.GetVisibilityAttr().Set(UsdGeom.Tokens.inherited)


class StampCarton(BaseTask):
    Config = StampConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.die_deg, self.opening, offset = layout(seed)
        stamp, carton = self.objects["Stamp"], self.objects["Carton"]
        select_variant(stamp, "Angle", self.die_deg)
        select_variant(carton, "Opening", self.opening)
        arrange(carton, self.config.objects["Carton"], dy_mm=offset)
        self._die = local_frame(stamp, "Die")
        self._target = local_frame(carton, "Print")
        # The stamp square is centred on the lid. Its +X axis points
        # along the long side of the carton toward the orange pull tab.
        sign = 1 if local_frame(carton, "Pull")[1, 3] > 0 else -1
        self._target[:2, :2] = [[0, -sign], [sign, 0]]
        self._print = ink_mesh(carton)
        report_contacts(stamp)

    def _reset(self, simulation):
        self._print.GetVisibilityAttr().Set('invisible')
        self._sim = simulation
        self._stamp = simulation.scene.rigid_objects["/World/Stamp"]
        self._carton = simulation.scene.rigid_objects["/World/Carton"]
        self._start_z = body_pose(self._stamp)[2, 3]
        self._start = body_pose(self._carton)
        self._contacts = Contacts(simulation, "/World/Stamp", "/World/Carton")
        self._lifted = self._separated = False
        self._first = self._failure = None
        self._pressed_s = self._unloaded_s = self._smear_mm = 0.

    def play_once(self, p):
        """Check the tear tab, orient the cap arrow, press once and lift to inspect the print."""
        p.look("opening tab")
        p.look("watch stamp")
        stamp = p.fixture("Stamp", self._die)
        target = p.fixture("Carton", self._target)
        relative = target[:3, :3] @ stamp[:3, :3].T
        turns = round(np.arctan2(relative[1, 0], relative[0, 0]) / (np.pi / 2))
        # The square grip permits a choice of starting faces. Reserve enough
        # wrist travel for a half-turn without ever inverting the stamp.
        start = 90 if abs(turns) == 2 else -90 if turns == 1 else 0
        finish = -90 if abs(turns) == 2 else start + turns * 90
        x, y, z = stamp[:3, 3]
        cx, cy, lid = target[:3, 3]
        tcp = 33.4
        high = lid + tcp + 22
        p.move("L", (x, y, high), start, gap=43, t=2.52, tag="find handle")
        p.move("L", (x, y, z + tcp), start, t=1.04, linear=True, tag="gripper at stem")
        p.grip("L", 24.5, t=0.36, tag="pinch stamp")
        p.move("L", (x, y, high), start, t=1.0, linear=True, tag="lift stamp")
        if abs(turns) == 2:
            p.move("L", (x, (y + cy) / 2, high), 0, t=1.44, linear=True, tag="turn stamp")
        p.move("L", (cx, cy, high), finish, t=1.84, linear=True, tag="square")
        p.move("L", (cx, cy, lid + tcp + 4), finish, t=0.84, linear=True, tag="over lid")
        p.move("L", (cx, cy, lid + tcp - 0.74), finish, t=0.64, wait=0.32, linear=True, tag="press")
        p.move("L", (cx, cy, high), finish, t=0.96, linear=True, tag="lift die")
        p.move("L", (x, y, high), finish, t=1.64, linear=True, tag="read print")

    def _evaluate(self):
        limits = self.config.success
        carton, stamp = body_pose(self._carton), body_pose(self._stamp)
        pose = np.linalg.solve(carton @ self._target, stamp @ self._die)
        aligned, xy, metrics = impression(pose, limits)
        motion = corner_motion_mm(carton, self._start, (124., 186., 60.))
        contact = self._contacts.read(limits.contact_n)
        normal = float(contact.support[0] @ carton[:3, 2])
        if contact.pinched and 1000 * (stamp[2, 3] - self._start_z) >= limits.lift_mm:
            self._lifted = True
        if motion > limits.carton_motion_mm:
            self._failure = "carton_moved"

        # Latch the first effective press, then track all artwork corners to catch smearing.
        if normal >= limits.press_n and self._first is None:
            self._first = xy
            transfer_ink(self._print, self._target @ pose, self._target[2, 3])
        if self._first is not None:
            if normal < limits.press_n and self._pressed_s < limits.press_s:
                # Separate brief impacts must not add up to a sustained press.
                self._pressed_s = 0.
            # An unloaded die can rock on one edge. Require the whole artwork to
            # stay clear briefly for small gaps, or to lift well clear in one tick.
            gap = metrics["min_gap_mm"]
            if normal <= limits.contact_n and gap > limits.separation_mm:
                self._unloaded_s += self._sim.control_dt
            else:
                self._unloaded_s = 0.
            if normal > limits.contact_n:
                self._smear_mm = max(self._smear_mm, float(np.linalg.norm(xy - self._first, axis=1).max()))
                if self._separated:
                    self._failure = "repeated_press"
                elif not self._lifted or not contact.pinched or not aligned:
                    self._failure = "bad_impression"
                elif self._smear_mm > limits.smear_mm:
                    self._failure = "smeared"
                elif normal >= limits.press_n:
                    self._pressed_s += self._sim.control_dt
            elif gap > IMMEDIATE_SEPARATION_MM or self._unloaded_s >= limits.separation_s:
                self._separated = True
                if self._pressed_s < limits.press_s:
                    self._failure = "short_press"

        clear = self._separated and contact.pinched and metrics["height_mm"] >= limits.lift_mm
        metrics.update(die_deg=self.die_deg, opening=self.opening, lifted=self._lifted,
                       normal_n=normal, press_seconds=self._pressed_s, separated=self._separated,
                       smear_mm=self._smear_mm, carton_motion_mm=motion, clear=clear)
        return Outcome(self._failure is None and clear and self._pressed_s >= limits.press_s,
                       metrics, self._failure)
