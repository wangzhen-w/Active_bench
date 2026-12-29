"""Point a single stamped arrow toward OPEN on one of four carton walls."""

import numpy as np
from pydantic import Field, PositiveFloat, model_validator

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg

# Convex hull of the raised rubber artwork in the die frame (mm).
ARROW = np.array([[-16, -4.5], [1, -12], [16, 0], [1, 12], [-16, 4.5]])
STEM = np.array([[-16, -4.5], [1, -4.5], [1, 4.5], [-16, 4.5]])
INK_FACES = (STEM * .001, ARROW[1:4] * .001)
IMMEDIATE_SEPARATION_MM = 2.
FACES = ("front", "back", "left", "right")


def layout(seed):
    return (sample_choice(seed, "stamp.plate_deg", (0, 90, 180, 270)),
            sample_choice(seed, "stamp.mark", FACES))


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
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat

    @model_validator(mode="after")
    def force_thresholds(self):
        if self.press_n <= self.contact_n:
            raise ValueError("The press force must exceed the contact threshold")
        return self


class StampConfig(WorkstationConfig):
    assets = {"Stamp": "arrow_stamp", "Pad": "ink_pad", "Carton": "shipping_carton"}
    carton_range_mm: tuple[PositiveFloat, PositiveFloat]
    pad_range_mm: tuple[PositiveFloat, PositiveFloat]
    stamp_range_mm: tuple[PositiveFloat, PositiveFloat]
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
    return correct, corners, dict(inside=inside, height_mm=gap, min_gap_mm=float(corners[:, 2].min()),
                                  tilt_deg=tilt, yaw_deg=yaw)


def touching_faces(pose, reach_mm):
    """Clip each raised ink face against the contact plane in die coordinates."""
    faces = []
    for face in INK_FACES:
        gap = 1000 * (face @ pose[2, :2] + pose[2, 3]) - reach_mm
        points = []
        for i, point in enumerate(face):
            # Intersect edges that cross the plane. Keep points on the plane once.
            if gap[i-1] * gap[i] < 0:
                fraction = gap[i-1] / (gap[i-1] - gap[i])
                points.append(face[i-1] + fraction * (point - face[i-1]))
            if gap[i] <= 0:
                points.append(point)
        if len(points) >= 3:
            faces.append(points)
    return faces


def draw_ink(mesh, faces):
    points = [(x, y, 0.) for face in faces for x, y in face]
    mesh.CreatePointsAttr().Set(points)
    mesh.CreateFaceVertexCountsAttr().Set([len(face) for face in faces])
    mesh.CreateFaceVertexIndicesAttr().Set(list(range(len(points))))


def ink_mesh(carton):
    """A non-colliding print carried by the lid. Coverage is independent of the task score."""
    from pxr import UsdGeom, UsdShade

    mesh = UsdGeom.Mesh.Define(carton.GetStage(), carton.GetPath().AppendChild("Impression"))
    mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    draw_ink(mesh, INK_FACES)
    ink = UsdShade.Material.Get(carton.GetStage(), carton.GetPath().AppendPath("Looks/Print"))
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(ink)
    mesh.CreateVisibilityAttr(UsdGeom.Tokens.invisible)
    mesh.AddTranslateOp()
    mesh.AddRotateZOp()
    return mesh


def transfer_ink(mesh, carton_from_die, lid_height, inside, faces):
    """Leave the contacting part of the raised artwork on the real lid."""
    from pxr import Gf, UsdGeom

    x, y, z = carton_from_die[:3, 3]
    if not faces or abs(z-lid_height) > .002 or carton_from_die[2, 2] < .99:
        return
    yaw = np.arctan2(carton_from_die[1, 0], carton_from_die[0, 0])
    if not inside:
        from shapely.geometry import MultiPoint, Polygon
        from shapely.geometry.polygon import orient

        # A missed press can straddle a rounded edge. Only print where
        # the rubber overlaps the flat top of the actual lid.
        lid = mesh.GetPrim().GetParent().GetChild("Visuals").GetChild("Lid")
        points = np.asarray(UsdGeom.Mesh(lid).GetPointsAttr().Get())
        top = points[np.abs(points[:, 2] - lid_height) < 1e-7, :2]
        rot = np.array([[np.cos(yaw), -np.sin(yaw)], [np.sin(yaw), np.cos(yaw)]])
        outline = MultiPoint((top - [x, y]) @ rot).convex_hull
        clipped = [outline.intersection(Polygon(face)) for face in faces]
        faces = [list(orient(p).exterior.coords)[:-1] for p in clipped if p.area > 0.]
        if not faces:
            return
    draw_ink(mesh, faces)
    mesh.GetPrim().GetAttribute("xformOp:translate").Set(Gf.Vec3d(float(x), float(y), float(lid_height + .000055)))
    mesh.GetPrim().GetAttribute("xformOp:rotateZ").Set(float(np.degrees(yaw)))
    mesh.GetVisibilityAttr().Set(UsdGeom.Tokens.inherited)


class StampCarton(BaseTask):
    Config = StampConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.die_deg, self.face = layout(seed)
        stamp, carton = self.objects["Stamp"], self.objects["Carton"]
        select_variant(stamp, "Angle", self.die_deg)
        select_variant(carton, "MarkedFace", self.face)
        cx, cy = sample_xy(seed, "stamp.carton", *self.config.carton_range_mm)
        px, py = sample_xy(seed, "stamp.pad", *self.config.pad_range_mm)
        sx, sy = sample_xy(seed, "stamp.handle", *self.config.stamp_range_mm)
        arrange(carton, self.config.objects["Carton"], dx_mm=cx, dy_mm=cy)
        arrange(self.objects["Pad"], self.config.objects["Pad"], dx_mm=px, dy_mm=py)
        arrange(stamp, self.config.objects["Stamp"], dx_mm=px+sx, dy_mm=py+sy)
        self._die = local_frame(stamp, "Die")
        self._target = local_frame(carton, "Print")
        # Score against the actual wall normal while retaining the lid centre.
        self._target[:3, :3] = local_frame(carton, "Mark")[:3, :3]
        self._print = ink_mesh(carton)
        report_contacts(stamp)

    def _reset(self, simulation):
        self._print.GetVisibilityAttr().Set('invisible')
        draw_ink(self._print, INK_FACES)
        self._sim = simulation
        self._stamp = simulation.scene.rigid_objects["/World/Stamp"]
        self._carton = simulation.scene.rigid_objects["/World/Carton"]
        self._start_z = body_pose(self._stamp)[2, 3]
        self._start = body_pose(self._carton)
        self._pad = simulation.scene.rigid_objects["/World/Pad"]
        self._contacts = Contacts(simulation, "/World/Stamp", "/World/Carton", "/World/Pad")
        self._rest = StableRelease(simulation, self.config.success, self._stamp, self._pad)
        self._cleared = False
        self._lifted = self._separated = False
        self._partial = False
        self._first = self._failure = None
        self._pressed_s = self._unloaded_s = self._smear_mm = 0.

    def play_once(self, p):
        """Check two adjacent walls at once, then search only as far as needed."""
        p.look("front and right")
        if self.face in ("front", "right"):
            p.look("work from right")
        else:
            p.look("left wall")
            if self.face == "back":
                p.look("back wall")
            p.look("work from " + self.face)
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
        p.move("L", (x, y, z + tcp + 0.4), finish, t=1.12, linear=True, tag="return to pad")
        p.grip("L", 43, tag="release stamp")
        p.move("L", (x, y, high), finish, t=0.88, linear=True, tag="clear stamp")
        p.home("L", t=2.44)

    def _evaluate(self):
        limits = self.config.success
        carton, stamp = body_pose(self._carton), body_pose(self._stamp)
        pose = np.linalg.solve(carton @ self._target, stamp @ self._die)
        aligned, corners, metrics = impression(pose, limits)
        xy = corners[:, :2]
        motion = corner_motion_mm(carton, self._start, (116., 186., 60.))
        contact = self._contacts.read(limits.contact_n)
        normal = float(contact.support[0] @ carton[:3, 2])
        if contact.pinched and 1000 * (stamp[2, 3] - self._start_z) >= limits.lift_mm:
            self._lifted = True
        if motion > limits.carton_motion_mm:
            self._failure = "carton_moved"

        # The same small clearance defines both loss of contact and ink reach.
        # A stamp can first land on its tip, then settle flat in the same press.
        loaded = normal >= limits.press_n
        flat = bool(corners[:, 2].max() <= limits.separation_mm)
        if loaded and (self._first is None or (self._partial and flat and not self._separated)):
            if self._first is None:
                self._first = xy
            faces = INK_FACES if flat else touching_faces(pose, limits.separation_mm)
            transfer_ink(self._print, self._target @ pose, self._target[2, 3], metrics["inside"], faces)
            self._partial = not flat
        if self._first is not None:
            if not (loaded and flat) and self._pressed_s < limits.press_s:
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
                elif loaded and flat:
                    self._pressed_s += self._sim.control_dt
            elif gap > IMMEDIATE_SEPARATION_MM or self._unloaded_s >= limits.separation_s:
                self._separated = True
                if self._pressed_s < limits.press_s:
                    self._failure = "short_press"

        clear = self._separated and contact.pinched and metrics["height_mm"] >= limits.lift_mm
        # The straight lift completes the impression. An expert can then
        # put the stamp back on the 58 mm ink bed without losing the score.
        self._cleared |= clear
        pad = body_pose(self._pad)
        die = np.linalg.solve(pad, stamp @ self._die)
        position = 1000 * die[:3, 3] + ARROW @ die[:3, :2].T
        on_bed = (self._cleared and contact.released and tilt_deg(die) <= limits.tilt_deg
                  and np.abs(position[:, :2]).max() <= 28.
                  and np.abs(position[:, 2] - 10.).max() <= .4)
        stable_s = self._rest.update(placed=on_bed, contact=contact.support[1] @ pad[:3, 2] > limits.contact_n)
        returned = stable_s >= limits.stable_s
        metrics.update(die_deg=self.die_deg, marked_face=self.face, lifted=self._lifted,
                       normal_n=normal, press_seconds=self._pressed_s, separated=self._separated,
                       smear_mm=self._smear_mm, carton_motion_mm=motion, clear=clear,
                       returned=returned, stable_s=stable_s)
        return Outcome(self._failure is None and (clear or returned) and self._pressed_s >= limits.press_s,
                       metrics, self._failure)
