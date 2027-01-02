"""Bring a spice down on a vertical kitchen carousel, extract the tin and stand it on the mat."""

import numpy as np
from pydantic import Field, PositiveFloat
from scipy.spatial.transform import Rotation

from env.seed import sample_choice
from tasks.core.base_task import (BaseTask, Config, Outcome, StableRelease, body_pose, local_frame,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, corner_motion_mm, tilt_deg

TINS = tuple(f"Tin{i}" for i in range(8))
OTHERS = ("Sage", "Cumin", "Pepper", "Curry", "Salt", "Clove")


def layout(seed):
    """Only the two upper prints encode the answer. The drum angle and other tins vary independently."""
    first = sample_choice(seed, "spice.chilli", (-1, 1))
    angle = sample_choice(seed, "spice.tilt", (-6, 6))
    step = sample_choice(seed, "spice.stock", (-1, 1))
    ends = ("Chilli", "Basil")[::first]
    return angle, (ends[0], *OTHERS[::step], ends[1])


class SpiceLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    withdrawal_mm: PositiveFloat
    centre_mm: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: float = Field(gt=0, lt=45)
    bottom_deg: float = Field(gt=0, lt=22.5)
    station_motion_mm: PositiveFloat
    other_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class WheelConfig(WorkstationConfig):
    assets = {"Wheel": "spice_wheel", "Mat": "spice_trivet", **dict.fromkeys(TINS, "spice_tin")}
    success: SpiceLimits


def roll_deg(matrix):
    return float(np.degrees(np.arctan2(matrix[2, 1], matrix[1, 1])))


class FetchSpiceTin(BaseTask):
    Config = WheelConfig

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        angle, labels = layout(seed)
        self.tin = TINS[labels.index("Chilli")]
        self.seat = local_frame(self.objects["Mat"], "Seat")
        wheel = self.objects["Wheel"]
        drum = wheel.GetChild("Drum")
        self.grip = local_frame(drum, "Grip")
        self.handle = local_frame(self.objects[self.tin], "Handle")
        report_contacts(drum)
        UsdGeom.XformCommonAPI(drum).SetRotate(Gf.Vec3f(angle, 0, 0))
        # Slot frames belong to the drum. The eight loose tins start level with
        # the backs of their own sleeves, then settle under gravity.
        world = np.asarray(UsdGeom.Xformable(drum).ComputeLocalToWorldTransform(0)).T
        self.slots = {}
        for i, name in enumerate(TINS):
            tin = self.objects[name]
            slot = local_frame(drum, f"Slot{i}")
            self.slots[name] = slot
            pose = world @ slot
            UsdGeom.XformCommonAPI(tin).SetTranslate(Gf.Vec3d(*pose[:3, 3]))
            q = Rotation.from_matrix(pose[:3, :3]).as_quat()
            UsdGeom.Xformable(tin).AddOrientOp().Set(Gf.Quatf(float(q[3]), Gf.Vec3f(*q[:3])))
            select_variant(tin, "Ingredient", labels[i])
        report_contacts(self.objects[self.tin])
        y, z = self.slots[self.tin][1:3, 3]
        self.bottom = float(np.degrees(np.arctan2(-y, -z)))

    def _reset(self, simulation):
        paths = ["Wheel/Stand", "Wheel/Drum", "Mat", *TINS]
        self._bodies = {name: simulation.scene.rigid_objects["/World/"+name] for name in paths}
        self._start = {name: body_pose(body) for name, body in self._bodies.items()}
        self._turn = Contacts(simulation, "/World/Wheel/Drum")
        self._grip = Contacts(simulation, "/World/"+self.tin, "/World/Mat")
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._turned = self._presented = self._drawn = False
        self._failure = None

    def play_once(self, p):
        p.look("top of the wheel")
        axle = p.pose("Wheel/Drum")
        centre = p.fixture("Wheel/Drum", self.grip)[:3, 3]
        direction = np.sign(self.bottom)
        front = p.rotation("y", 90)
        grip = p.rotation("x", -90*direction) @ front
        start = axle[:3, :3] @ grip
        finish = p.pose("Wheel/Stand")[:3, :3] @ p.rotation("x", self.bottom) @ grip
        # Clear the handle without folding the wrist into the forearm.
        p.move("L", centre - (40, 0, 0), rot=start, gap=44, t=2.56, tag="reach for handwheel")
        p.move("L", centre, rot=start, linear=True, t=.92, tag="align with pads")
        p.grip("L", 21.6, tag="grasp handwheel")
        p.look("follow the wheel")
        p.move("L", centre, rot=finish, linear=True, t=6.8, wait=.56, tag="bring chilli down")
        p.grip("L", 47, tag="release handwheel")
        p.move("L", centre - (45, 0, 0), rot=finish, linear=True, t=1.08, tag="clear handwheel")
        p.home("L", t=2.68)
        p.look("bottom station")
        # Incline the wrist to clear the folded forearm while the jaws stay
        # parallel to the sides of the cap. Rotate the tin upright after extraction.
        self._remove(p, p.rotation("y", 24) @ front)

    def _remove(self, p, front):
        centre = p.fixture(self.tin, self.handle)[:3, 3]
        p.move("L", centre - (65, 0, 0), rot=front, gap=80, t=2.6, tag="approach chilli")
        p.move("L", centre, rot=front, linear=True, t=1.24, tag="align with lid")
        p.grip("L", 59, tag="grasp chilli")
        p.move("L", centre - (187, 0, 0), rot=front, linear=True, t=2.52, tag="extract chilli")
        seat = p.fixture("Mat", self.seat)[:3, 3]
        upright = p.rotation("z", 90) @ p.rotation("y", 90) @ front
        above = np.array([*seat[:2], 152.])
        p.move("L", above, rot=upright, linear=True, t=3.6, tag="turn tin upright")
        goal = above + seat - p.pose(self.tin)[:3, 3]
        p.move("L", goal + (0, 0, 2), rot=upright, linear=True, t=1.16, tag="stand on mat")
        p.grip("L", 81, wait=.36, tag="release chilli")
        p.move("L", above, rot=upright, linear=True, t=.96, tag="clear mat")
        p.home("L", t=2.68)

    def _evaluate(self):
        limits = self.config.success
        poses = {name: body_pose(body) for name, body in self._bodies.items()}
        drum, tin = poses["Wheel/Drum"], poses[self.tin]
        stand = poses["Wheel/Stand"]
        station = max(corner_motion_mm(stand, self._start["Wheel/Stand"], (220, 400, 406)),
                      corner_motion_mm(poses["Mat"], self._start["Mat"], (128, 128, 10)))
        other = max(corner_motion_mm(poses[k], drum @ self.slots[k], (64, 64, 108)) for k in TINS if k != self.tin)
        if station > limits.station_motion_mm:
            self._failure = "station_moved"
        elif other > limits.other_motion_mm:
            self._failure = "another_tin_displaced"

        turn = self._turn.read(limits.contact_n)
        grip = self._grip.read(limits.contact_n)
        angle = roll_deg(np.linalg.solve(stand, drum))
        error = abs(angle-self.bottom)
        if turn.touched and abs(angle - roll_deg(self._start["Wheel/Drum"])) > 1:
            self._turned = True
        slot = drum @ self.slots[self.tin]
        if self._turned and error <= limits.bottom_deg and corner_motion_mm(tin, slot, (64, 64, 108)) < limits.other_motion_mm:
            self._presented = True
        pull = float((tin[:3, 3]-slot[:3, 3]) @ slot[:3, 2])*1000
        if self._presented and grip.pinched and pull >= limits.withdrawal_mm:
            self._drawn = True

        relative = np.linalg.solve(poses["Mat"] @ self.seat, tin)
        dx, dy, z = relative[:3, 3]*1000
        radius = float(np.hypot(dx, dy))
        tilt = tilt_deg(relative)
        placed = (self._drawn and turn.released and grip.released and radius <= limits.centre_mm
                  and abs(z) <= limits.height_mm and tilt <= limits.tilt_deg)
        supported = float(grip.support[0] @ poses["Mat"][:3, 2]) >= limits.support_n
        stable = self._rest.update(placed=placed, contact=supported)
        metrics = dict(station_motion_mm=station, other_motion_mm=other, angle_deg=angle, bottom_error_deg=error,
                       presented=self._presented, extracted=self._drawn, centre_mm=radius, tilt_deg=tilt,
                       supported=self._rest.supported, stable_seconds=stable)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
