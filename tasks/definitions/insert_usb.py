"""Insert a USB-A flash drive into one of three rear bays."""

from dataclasses import dataclass
from math import degrees

import numpy as np
from pydantic import Field, PositiveFloat, field_validator
from scipy.spatial.transform import Rotation

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, TaskConfig
from tasks.core.base_task import body_pose, local_frame, report_contacts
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
    drive_y_offsets_mm: list[float] = Field(min_length=1)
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


class InsertUsb(BaseTask):
    Config = USBConfig

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        case, drive = self.objects["MiniPC"], self.objects["USBDrive"]
        self.drive_offset_mm = sample_choice(seed, "drive_y", self.config.drive_y_offsets_mm)
        x, y, z = self.config.objects["USBDrive"].position
        UsdGeom.XformCommonAPI(drive).SetTranslate(Gf.Vec3d(x, y + .001 * self.drive_offset_mm, z))

        ports = case.GetVariantSet("port")
        if len(ports.GetVariantNames()) != 3:
            raise ValueError(f"{case.GetPath()} requires three rear port variants")
        self.layout = sample_choice(seed, "rear_port", ports.GetVariantNames())
        ports.SetVariantSelection(self.layout)
        self._mouth = local_frame(case, "Port")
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
        """Keep the rear port in view while aligning, seating and releasing the drive."""
        p.look("drive and chassis")
        x, y, _ = p.pose("USBDrive")[:3, 3]
        x += 1.1
        p.move("L", (x, y, 69), gap=31.68, t=2.72, tag="over drive")
        p.move("L", (x, y, 14), t=0.88, wait=0.16, linear=True, tag="descend")
        p.look("back panel")
        p.grip("L", 14.96, t=0.36, wait=0.16, tag="grasp")
        p.move("L", (x, y, 59), t=0.84, wait=0.2, linear=True, tag="lift")
        p.move("L", (x, y, 112), t=1.0, wait=0.24, linear=True, tag="high")
        p.look("scan bays")
        p.look("last bay")
        p.look("follow connector")
        case = p.pose("MiniPC")
        axes = case[:3, :3] @ self._mouth[:3, :3]
        port = case[:3, 3] + case[:3, :3] @ (1000 * self._mouth[:3, 3])
        angle = np.rad2deg(np.arctan2(axes[1, 0], axes[0, 0]))
        rot = axes @ p.vertical(0)
        tcp = port + axes @ [37.0, -0.02, 9.045]
        # Pitch the drive clear of the recessed I/O panel before advancing axially.
        p.move("L", (-162, 12, 132), -76, t=1.88, tag="round chassis")
        p.move("L", tcp + 26 * axes[:, 0], angle, rot=rot, t=1.76, wait=0.32, tag="carry")
        p.move("L", tcp + axes[:, 0], angle, rot=rot, t=1.12, wait=0.20, linear=True, tag="align")
        p.move("L", tcp - 11.95 * axes[:, 0], angle, rot=rot, t=2.36, wait=0.32, linear=True, tag="seat")
        # Let the spring-loaded fingers unload before clearing the body. Excess
        # pressure against the hard stop can eject the plug as the grip opens.
        p.grip("L", 18.8, t=0.44, wait=0.16, tag="ease grip")
        p.grip("L", 31.68, t=0.52, wait=0.48, tag="release")
        p.move("L", tcp + axes @ [-10, 0, 20], angle, rot=rot, t=0.88, wait=0.2, linear=True, tag="clear")
        p.move("L", tcp + axes @ [-5, 46, 26], angle, rot=rot, t=0.96, tag="withdraw")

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
        metrics = dict(layout=self.layout, drive_y_offset_mm=self.drive_offset_mm,
                       lifted=self._lifted, seated=seated, released=contact.released, supported=self._release.supported,
                       stable_seconds=elapsed, **vars(pose))
        return Outcome(elapsed >= limits.stable_s, metrics)
