"""Find and replace the missing deep socket in an opaque hinged case."""

from itertools import permutations
from math import atan2, degrees, pi

import numpy as np
from pydantic import Field

from env.seed import sample_choice
from tasks.base import BaseTask, Outcome, StableRelease, body_pose, local_frame, place_object, report_contacts
from tasks.contacts import Contacts
from tasks.handling import SelectionLimits, WorkstationConfig, corner_motion_mm, tilt_deg

SIZES = (10, 13, 17)
ORDERS = tuple(permutations(SIZES))
# In the lower 15 mm, the 17 mm socket's stepped shoulder reaches OD 19.25.
WELL_CLEARANCE_MM = {10: 4.5, 13: 3.75, 17: 3.375}


class Success(SelectionLimits):
    open_deg: float = Field(gt=0, le=102)
    closed_deg: float = Field(gt=0, lt=5)


class CaseConfig(WorkstationConfig):
    assets = {"Case": "socket_case", "Lid": "socket_case_lid",
              **{f"{kind}{size}": f"deep_socket_{size}" for kind in ("Spare", "Stored") for size in SIZES}}
    success: Success


def layout(seed):
    order = sample_choice(seed, "socket_case.order", ORDERS)
    missing = sample_choice(seed, "socket_case.missing", SIZES)
    return order, missing


def _hinge(stage, base, lid):
    from pxr import Gf, UsdPhysics

    hinge = UsdPhysics.RevoluteJoint.Define(stage, lid.GetPath().AppendChild("Hinge"))
    hinge.CreateBody0Rel().SetTargets([base.GetPath()])
    hinge.CreateBody1Rel().SetTargets([lid.GetPath()])
    hinge.CreateLocalPos0Attr(Gf.Vec3f(*local_frame(base, "Pivot")[:3, 3]))
    hinge.CreateLocalPos1Attr(Gf.Vec3f(*local_frame(lid, "Pivot")[:3, 3]))
    hinge.CreateAxisAttr("Y")
    hinge.CreateLowerLimitAttr(0.)
    hinge.CreateUpperLimitAttr(102.)
    # The through pin and the mechanical end stops are represented by the joint.
    hinge.CreateCollisionEnabledAttr(False)
    bearing = UsdPhysics.DriveAPI.Apply(hinge.GetPrim(), "angular")
    bearing.CreateTypeAttr("force")
    bearing.CreateDampingAttr(.06*pi/180)  # 0.06 N m s/rad, converted to N m s/degree.


def seated_in_well(relative, size, limits):
    xyz = relative[:3, 3]*1000
    tilt = tilt_deg(relative)
    # Test both the end on the lining and the shaft crossing the insert.
    at_rim = xyz[:2] + relative[:2, 2]*15
    offset = float(np.abs([xyz[:2], at_rim]).max())
    inside = (offset <= WELL_CLEARANCE_MM[size]+.1 and abs(float(xyz[2])) <= limits.height_mm
              and tilt <= limits.tilt_deg)
    return inside, dict(offset_mm=offset, height_mm=float(xyz[2]), tilt_deg=tilt)


class Task(BaseTask):
    Config = CaseConfig

    def setup(self, stage, *, seed):
        from pxr import UsdGeom

        order, self.size = layout(seed)
        specs = self.config.objects
        self._target = f"Spare{self.size}"
        slots = {f"Spare{size}": specs[f"Spare{slot}"].position for slot, size in zip(SIZES, order)}
        self.objects = {}
        for name, spec in specs.items():
            if name == f"Stored{self.size}":
                continue
            if name in slots:
                spec = spec.model_copy(update={"position": slots[name]})
            self.objects[name] = place_object(stage, name, spec)
        case, lid = self.objects["Case"], self.objects["Lid"]
        pose = np.asarray(UsdGeom.Xformable(case).GetLocalTransformation()).T
        if not np.allclose(pose, np.asarray(UsdGeom.Xformable(lid).GetLocalTransformation()).T):
            raise ValueError("Case and lid must share the closed pose")
        self._well = local_frame(case, f"Well{self.size}")
        _hinge(stage, case, lid)
        for name in ("Case", "Lid", self._target):
            report_contacts(self.objects[name])

    def reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._case = bodies["/World/Case"]
        self._lid = bodies["/World/Lid"]
        self._spare = bodies["/World/"+self._target]
        self._start = body_pose(self._case)
        self._start_z = body_pose(self._spare)[2, 3]
        self._others = []
        for name in self.objects.keys() - {"Case", "Lid", self._target}:
            body = bodies["/World/"+name]
            packed = name.startswith("Stored")
            start = body_pose(body)
            self._others.append((body, packed, np.linalg.solve(self._start, start) if packed else start))
        self._lid_contact = Contacts(simulation, "/World/Lid")
        self._case_contact = Contacts(simulation, "/World/Case")
        self._spare_contact = Contacts(simulation, "/World/"+self._target, "/World/Case")
        self._release = StableRelease(simulation, self.config.success, self._case, self._lid, self._spare)
        self._operated = self._opened = self._lifted = self._filled = False
        self._failure = None

    def evaluate(self):
        limits = self.config.success
        case = body_pose(self._case)
        inverse = np.linalg.inv(case)
        lid = inverse @ body_pose(self._lid)
        angle = degrees(atan2(lid[0, 2], lid[2, 2]))
        spare = body_pose(self._spare)
        case_motion = corner_motion_mm(case, self._start, (100, 194, 29))
        other_motion = max(corner_motion_mm(inverse @ body_pose(body) if packed else body_pose(body),
                                            start, (23, 23, 60)) for body, packed, start in self._others)
        if case_motion > limits.station_motion_mm:
            self._failure = "case_moved"
        elif other_motion > limits.other_motion_mm:
            self._failure = "other_socket_moved"

        cover = self._lid_contact.read(limits.contact_n)
        base = self._case_contact.read(limits.contact_n)
        contact = self._spare_contact.read(limits.contact_n)
        if cover.touched and angle > limits.closed_deg:
            self._operated = True
        if self._operated and angle >= limits.open_deg:
            self._opened = True
        if contact.pinched and 1000*(spare[2, 3]-self._start_z) >= limits.lift_mm:
            self._lifted = True
        seated, metrics = seated_in_well(np.linalg.solve(self._well, inverse @ spare), self.size, limits)
        # The socket may be asleep by the time the lid closes. Remember support
        # only while it stays upright on the lining and out of the gripper.
        if not seated or not contact.released:
            self._filled = False
        elif self._opened and self._lifted and float(contact.support[0] @ case[:3, 2]) >= limits.support_n:
            self._filled = True
        released = contact.released and cover.released and base.released
        closed = abs(angle) <= limits.closed_deg
        stable = self._release.update(placed=closed and released and self._filled, contact=self._filled)
        metrics.update(size_mm=self.size, lid_deg=angle, opened=self._opened, lifted=self._lifted,
                       seated=seated, supported=self._filled, closed=closed, released=released,
                       case_motion_mm=case_motion, other_motion_mm=other_motion, stable_seconds=stable)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
