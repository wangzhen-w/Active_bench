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
from tasks.core.transfer_task import arrange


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
        if not {"MiniPC", "USBDrive"} <= objects.keys():
            raise ValueError("Expected MiniPC and USBDrive")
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
        # Read all three labels first. Only the tracking shot follows the
        # selected bay. The sockets are spaced along the case's local Y.
        bay = rear_labels(seed).index(str(requested_port(seed)))
        yaw = np.radians(self.config.objects["MiniPC"].yaw)
        shift = 26. * (bay - 1)
        return {
            "back panel": (dx, dy, 0.),
            "follow connector": (dx - shift*np.sin(yaw), dy + shift*np.cos(yaw), 0.),
        }

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        case, drive = self.objects["MiniPC"], self.objects["USBDrive"]
        self.case_offset = sample_xy(seed, "case", *self.config.case_range_mm)
        self.drive_offset = sample_xy(seed, "drive", *self.config.drive_range_mm)
        for prim, (dx, dy) in ((case, self.case_offset), (drive, self.drive_offset)):
            arrange(prim, self.config.objects[prim.GetName()], dx_mm=dx, dy_mm=dy)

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
        """Read the rear labels, lift the drive over the case and seat it horizontally."""
        # Make room for the camera arm to descend behind the computer.
        drive = p.pose("USBDrive")
        wrist = p.rotation("y", 15.) @ p.vertical(180.)
        rot = drive[:3, :3] @ wrist
        p.move("L", (-65., 500., 96.), rot=rot, gap=31.68, t=2.52, tag="ready")
        p.look("back panel")
        p.look("drive and chassis")

        # Pinch the rubber strips close to the centre of mass.
        grip = 1.
        x, y, _ = drive[:3, 3] + grip * drive[:3, 0]
        p.move("L", (x, y, 69.), rot=rot, t=1.56, tag="over drive")
        p.move("L", (x, y, 17.25), rot=rot, t=.88, wait=.16, linear=True, tag="descend")
        p.grip("L", 16.9, t=.36, wait=.16, tag="grasp")
        p.move("L", (x, y, 59.), rot=rot, t=.84, wait=.2, linear=True, tag="lift")
        p.move("L", (x, y, 170.), rot=rot, t=1.28, wait=.24, linear=True, tag="high")
        p.look("follow connector")
        target = p.fixture("MiniPC", self._mouth)
        basis = target[:3, :3]
        target[:3, 3] -= basis @ (1000 * self._tip[:3, 3])
        rot = basis @ wrist
        # Stay above the lid until the entire plug clears the rear face.
        p.move("L", target[:3, 3] + basis @ [grip + 12., 0., 74.],
               rot=rot, t=3.68, tag="over bay")
        p.move("L", target[:3, 3] + basis @ [grip + 12., 0., 12.45],
               rot=rot, t=1., linear=True, tag="lower")
        p.guide("L", "USBDrive", target, (4., 0., 0.), 1.16, "carry")
        p.guide("L", "USBDrive", target, (.4, 0., -.065), .8, "align")
        p.guide("L", "USBDrive", target, (-5.35, 0., -.11), 2.12, "engage")
        p.guide("L", "USBDrive", target, (-10.7, 0., -.07), 2., "seat")
        self._finish_press(p)
        self._release_drive(p)

        p.move("L", target[:3, 3] + basis @ [grip - 10.4, 0., 40.],
               rot=rot, t=.88, wait=.2, linear=True, tag="clear")
        p.move("L", target[:3, 3] + basis @ [grip, -70., 60.], rot=rot, t=1.44, tag="withdraw")
        # Keep the socket in view as the wrist clears the drive. The same
        # sightline shows the plug and any gap left at the rear panel.
        p.move("L", (x, y, 170.), rot=drive[:3, :3] @ wrist, t=2., tag="retreat")

    def _remaining_press(self, p):
        """Return the inward stroke and socket axis only for a safely engaged plug."""
        mouth = p.fixture("MiniPC", self._mouth)
        offset = mouth[:3, 3] - p.fixture("USBDrive", self._tip)[:3, 3]
        depth, lateral, vertical = offset @ mouth[:3, :3]
        if 8.75 <= depth < 9.96 and abs(lateral) <= .29 and abs(vertical) <= .30:
            return 10.20 - depth, mouth[:3, 0]
        return None

    def _finish_press(self, p):
        # The spring leaves resist the final millimetre. Advance in small
        # increments along the socket axis, allowing the arm to unload before
        # measuring the remaining stroke. Stop early if the plug is off axis.
        travel = 0.
        for _ in range(4):
            remaining = self._remaining_press(p)
            if remaining is None:
                break
            distance, axis = remaining
            step = min(.36, .72 * distance, 1.32 - travel)
            command = p.chains["L"].fk(p.current("L")[:6])
            push = command[:3, 3] - axis * step
            p.move("L", push, rot=command[:3, :3], t=.36, wait=.12, linear=True, tag="finish press")
            travel += step

    def _release_drive(self, p):
        p.grip("L", 20.6, t=.44, wait=.16, tag="ease grip")
        # The spring can push a seated plug partway out as the fingers open.
        # Check again while the pads still straddle the rubber strips.
        if self._remaining_press(p) is not None:
            p.grip("L", 16.9, t=.4, wait=.16, tag="regrip")
            self._finish_press(p)
            p.grip("L", 20.6, t=.64, wait=.24, tag="unload")
        p.grip("L", 31.68, t=.52, wait=.48, tag="release")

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
