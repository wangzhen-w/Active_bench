"""A single sustained impression by a die whose underside is hidden on the pad."""

import numpy as np
from pydantic import Field, PositiveFloat, model_validator

from env.seed import sample_choice
from tasks.base import BaseTask, Config, Outcome, body_pose, local_frame, report_contacts, select_variant
from tasks.contacts import Contacts
from tasks.handling import WorkstationConfig, arrange, corner_motion_mm, tilt_deg

# Convex hull of the raised rubber artwork in the die frame (mm).
ARROW = np.array([[-16, -4.5], [1, -12], [16, 0], [1, 12], [-16, 4.5]])
IMMEDIATE_SEPARATION_MM = 2.


def layout(seed):
    return (sample_choice(seed, "stamp.plate_deg", (0, 90, 180, 270)),
            sample_choice(seed, "stamp.carton_deg", (0, 90, 180, 270)))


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
    assets = {"Stamp": "arrow_stamp", "Pad": "ink_pad", "Carton": "carton_blank"}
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
    """A non-colliding print carried by the sheet. Coverage is independent of the task score."""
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


def transfer_ink(mesh, sheet_from_die):
    """Model a single flat, rigid impression. No ink is transferred by the back or handle."""
    from pxr import Gf, UsdGeom

    x, y, z = sheet_from_die[:3, 3]
    if abs(z-.003) > .002 or sheet_from_die[2, 2] < .99:
        return
    yaw = np.degrees(np.arctan2(sheet_from_die[1, 0], sheet_from_die[0, 0]))
    mesh.GetPrim().GetAttribute("xformOp:translate").Set(Gf.Vec3d(float(x), float(y), .003055))
    mesh.GetPrim().GetAttribute("xformOp:rotateZ").Set(float(yaw))
    mesh.GetVisibilityAttr().Set(UsdGeom.Tokens.inherited)


class Task(BaseTask):
    Config = StampConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.die_deg, self.carton_deg = layout(seed)
        stamp, carton = self.objects["Stamp"], self.objects["Carton"]
        select_variant(stamp, "Angle", self.die_deg)
        arrange(carton, self.config.objects["Carton"], yaw_deg=self.carton_deg)
        self._die = local_frame(stamp, "Die")
        self._target = local_frame(carton, "Print")
        self._print = ink_mesh(carton)
        report_contacts(stamp)

    def reset(self, simulation):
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

    def evaluate(self):
        limits = self.config.success
        carton, stamp = body_pose(self._carton), body_pose(self._stamp)
        pose = np.linalg.solve(carton @ self._target, stamp @ self._die)
        aligned, xy, metrics = impression(pose, limits)
        motion = corner_motion_mm(carton, self._start, (208., 144., 3.))
        contact = self._contacts.read(limits.contact_n)
        normal = float(contact.support[0] @ carton[:3, 2])
        if contact.pinched and 1000 * (stamp[2, 3] - self._start_z) >= limits.lift_mm:
            self._lifted = True
        if motion > limits.carton_motion_mm:
            self._failure = "carton_moved"

        # Latch the first effective press, then track all artwork corners to catch smearing.
        if normal >= limits.press_n and self._first is None:
            self._first = xy
            transfer_ink(self._print, self._target @ pose)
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
        metrics.update(die_deg=self.die_deg, carton_deg=self.carton_deg, lifted=self._lifted,
                       normal_n=normal, press_seconds=self._pressed_s, separated=self._separated,
                       smear_mm=self._smear_mm, carton_motion_mm=motion, clear=clear)
        return Outcome(self._failure is None and clear and self._pressed_s >= limits.press_s,
                       metrics, self._failure)
