"""Read the rear-panel numbers and insert the drive in the requested USB-A socket."""

from dataclasses import dataclass
from itertools import permutations
from math import degrees

import numpy as np
from pydantic import PositiveFloat, field_validator
from scipy.spatial.transform import Rotation

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, TaskConfig
from tasks.core.base_task import body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts


class Success(Config):
    lift_mm: PositiveFloat
    contact_n: PositiveFloat
    depth_mm: tuple[PositiveFloat, PositiveFloat]
    lateral_mm: PositiveFloat
    vertical_mm: PositiveFloat
    rotation_deg: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat

    @field_validator("depth_mm")
    @classmethod
    def ordered_depth(cls, limits):
        if limits[0] >= limits[1]:
            raise ValueError("Expected increasing depth limits in mm")
        return limits


class USBConfig(TaskConfig):
    case_range_mm: tuple[PositiveFloat, PositiveFloat]
    drive_range_mm: tuple[PositiveFloat, PositiveFloat]
    success: Success

    @field_validator("objects")
    @classmethod
    def required_objects(cls, objects):
        if not {"MiniPC", "Stand", "USBDrive"} <= objects.keys():
            raise ValueError("Expected MiniPC, Stand and USBDrive")
        return objects


@dataclass(frozen=True)
class Insertion:
    depth_mm: float
    lateral_mm: float
    vertical_mm: float
    rotation_deg: float

    @classmethod
    def measure(cls, mouth, tip):
        # +X points out of the case. Use the full rotation to reject upside-down plugs.
        relative = np.linalg.inv(mouth) @ tip
        x, y, z = (relative[:3, 3] * 1000).tolist()
        return cls(-x, y, z, degrees(Rotation.from_matrix(relative[:3, :3]).magnitude()))

    def seated(self, limits: Success):
        return (limits.depth_mm[0] <= self.depth_mm <= limits.depth_mm[1]
                and abs(self.lateral_mm) <= limits.lateral_mm
                and abs(self.vertical_mm) <= limits.vertical_mm
                and self.rotation_deg <= limits.rotation_deg)


def requested_port(seed):
    return sample_choice(seed, "requested_port", (1, 2, 3))


def rear_labels(seed):
    """The three numbers in physical order along the rear panel."""
    return sample_choice(seed, "rear_wiring", permutations("123"))


class InsertUsb(BaseTask):
    Config = USBConfig

    def instruction_for(self, seed):
        return self.config.instruction.format(port=requested_port(seed))

    def camera_offsets(self, seed):
        dx, dy = sample_xy(seed, "case", *self.config.case_range_mm)
        # Read all three labels first. Only the later close-up follows the
        # selected physical bay. Adjacent sockets are 26 mm apart along Y.
        bay = rear_labels(seed).index(str(requested_port(seed)))
        return {
            "back panel": (dx, dy, 0.),
            "follow connector": (dx, dy + 26. * (bay - 1), 0.),
        }

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        case, stand, drive = self.objects["MiniPC"], self.objects["Stand"], self.objects["USBDrive"]
        self.case_offset = sample_xy(seed, "case", *self.config.case_range_mm)
        self.drive_offset = sample_xy(seed, "drive", *self.config.drive_range_mm)
        # A separate stand supports the computer by friction alone. Match the
        # rear-panel slope to the rails, then let the four rubber feet settle.
        pitch = stand.GetChild("Deck").GetAttribute("xformOp:rotateY").Get()
        UsdGeom.XformCommonAPI(case).SetRotate(Gf.Vec3f(0, pitch, 0))
        for prim, (dx, dy) in ((case, self.case_offset), (stand, self.case_offset), (drive, self.drive_offset)):
            x, y, z = self.config.objects[prim.GetName()].position
            UsdGeom.XformCommonAPI(prim).SetTranslate(Gf.Vec3d(x + .001*dx, y + .001*dy, z))

        # Wiring order and requested socket are independent. All three sockets mate.
        self.port = requested_port(seed)
        self.layout = "ports_" + "".join(rear_labels(seed))
        select_variant(case, "wiring", self.layout)
        self._mouth = local_frame(case, f"Port{self.port}")
        self._tip = local_frame(drive, "Tip")
        report_contacts(drive)

    def _reset(self, simulation):
        objects = simulation.scene.rigid_objects
        self._case = objects["/World/MiniPC"]
        self._drive = objects["/World/USBDrive"]
        self._start_z = body_pose(self._drive)[2, 3]
        self._contacts = Contacts(simulation, "/World/USBDrive", "/World/MiniPC")
        self._lifted = False
        self._release = StableRelease(simulation, self.config.success, self._case, self._drive)

    def play_once(self, p):
        """Look over the case, then bring the plug round its left side."""
        # All three bays fit in one close view, before the wrist reaches the case.
        p.look("back panel")
        p.look("drive and chassis")
        x, y, _ = p.pose("USBDrive")[:3, 3]
        # Pinch the rubber strips. The oblique wrist clears the table and case.
        x += 10.
        rot = p.rotation("y", -20.) @ p.vertical(0)
        p.move("L", (x, y, 69), rot=rot, gap=31.68, t=2.72, tag="over drive")
        p.move("L", (x, y, 17.25), rot=rot, t=0.88, wait=0.16, linear=True, tag="descend")
        p.grip("L", 16.9, t=0.36, wait=0.16, tag="grasp")
        p.move("L", (x, y, 59), rot=rot, t=0.84, wait=0.2, linear=True, tag="lift")
        p.move("L", (x, y, 134), rot=rot, t=1.0, wait=0.24, linear=True, tag="high")
        p.look("follow connector")
        # Approach from the side. All subsequent moves use the inclined socket frame.
        target = p.fixture("MiniPC", self._mouth)
        basis = target[:3, :3]
        target[:3, 3] -= basis @ (1000 * self._tip[:3, 3])
        around = target[:3, 3] + basis @ [15., 0., 12.65]
        around[1] = p.pose("MiniPC")[1, 3] + 92.
        p.move("L", around, rot=basis @ rot, t=2.76, tag="round chassis")
        p.guide("L", "USBDrive", target, (4., 0., 0.), 2., "carry")
        p.guide("L", "USBDrive", target, (.4, 0., -.065), .8, "align")
        p.guide("L", "USBDrive", target, (-5.35, 0., -.11), 2.12, "engage")
        p.guide("L", "USBDrive", target, (-10.7, 0., -.07), 2., "seat")
        self._finish_press(p)

        p.grip("L", 20.6, t=.44, wait=.16, tag="ease grip")
        p.grip("L", 31.68, t=.52, wait=.48, tag="release")
        p.move("L", target[:3, 3] + basis @ [7.45, 0., 32.],
               rot=basis @ rot, t=.88, wait=.2, linear=True, tag="clear")
        p.move("L", target[:3, 3] + basis @ [6.4, 100., 43.], rot=basis @ rot, t=1.44, tag="withdraw")

    def _finish_press(self, p):
        # The spring leaves resist the final millimetre. Advance in small
        # increments along the socket axis, allowing the arm to unload before
        # measuring the remaining stroke. Stop early if the plug is off axis.
        travel = 0.
        for _ in range(4):
            mouth = p.fixture("MiniPC", self._mouth)
            offset = mouth[:3, 3] - p.fixture("USBDrive", self._tip)[:3, 3]
            depth, lateral, vertical = offset @ mouth[:3, :3]
            if depth >= 9.96 or depth < 8.75 or abs(lateral) > .29 or abs(vertical) > .30:
                break
            step = min(.36, .72 * (10.20 - depth), 1.32 - travel)
            command = p.chains["L"].fk(p.current("L")[:6])
            push = command[:3, 3] - mouth[:3, 0] * step
            p.move("L", push, rot=command[:3, :3], t=.36, wait=.12, linear=True, tag="finish press")
            travel += step

    def _evaluate(self):
        limits = self.config.success
        case, drive = body_pose(self._case), body_pose(self._drive)
        pose = Insertion.measure(case @ self._mouth, drive @ self._tip)
        seated = pose.seated(limits)
        contact = self._contacts.read(limits.contact_n)
        if contact.pinched and not seated and drive[2, 3] > self._start_z + .001 * limits.lift_mm:
            self._lifted = True

        elapsed = self._release.update(placed=self._lifted and contact.released and seated,
                                       contact=bool(np.linalg.norm(contact.support[0]) > limits.contact_n))
        metrics = dict(layout=self.layout, port=self.port,
                       case_x_offset_mm=self.case_offset[0], case_y_offset_mm=self.case_offset[1],
                       drive_x_offset_mm=self.drive_offset[0], drive_y_offset_mm=self.drive_offset[1],
                       lifted=self._lifted, seated=seated, released=contact.released, supported=self._release.supported,
                       stable_seconds=elapsed, **vars(pose))
        return Outcome(elapsed >= limits.stable_s, metrics)
