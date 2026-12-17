"""Contact and pose checks shared by the tabletop handling tasks."""

from abc import abstractmethod
from itertools import product
from typing import ClassVar

import numpy as np
from pydantic import Field, PositiveFloat, field_validator

from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, TaskConfig, body_pose, report_contacts
from tasks.core.contact_sensors import Contacts


class WorkstationConfig(TaskConfig):
    assets: ClassVar[dict[str, str]]

    @field_validator("objects")
    @classmethod
    def check_assembly(cls, objects):
        if {name: spec.asset for name, spec in objects.items()} != cls.assets:
            raise ValueError(f"Expected objects and assets {cls.assets}")
        return objects


def arrange(prim, spec, *, dx_mm=0., dy_mm=0., yaw_deg=0.):
    from pxr import Gf, UsdGeom

    x, y, z = spec.position
    transform = UsdGeom.XformCommonAPI(prim)
    transform.SetTranslate(Gf.Vec3d(x + .001 * dx_mm, y + .001 * dy_mm, z))
    transform.SetRotate(Gf.Vec3f(0, 0, spec.yaw + yaw_deg))


def corner_motion_mm(pose, start, dimensions_mm):
    """Maximum corner travel from a reference pose, over one pose or a sequence."""
    w, d, h = dimensions_mm
    corners = np.array(list(product((-w/2, w/2), (-d/2, d/2), (0., h), (1000.,)))).T
    return float(np.linalg.norm((pose - start) @ corners, axis=-2).max())


def tilt_deg(relative):
    return float(np.degrees(np.arccos(np.clip(relative[2, 2], -1., 1.))))


class TransferLimits(Config):
    contact_n: PositiveFloat
    lift_mm: PositiveFloat
    support_n: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: float = Field(gt=0, lt=90)
    station_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class SelectionLimits(TransferLimits):
    other_motion_mm: PositiveFloat


class TransferTask(BaseTask):
    """A released load must still rest on the destination after the gripper leaves."""

    station: str
    item: str
    station_mm: tuple[float, float, float]
    item_mm: tuple[float, float, float]  # Bounding box of identical candidates, if present.

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        for name, prim in self.objects.items():
            if name != self.station:
                report_contacts(prim)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._station = bodies["/World/" + self.station]
        self._start = body_pose(self._station)
        self._item = bodies["/World/" + self.item]
        self._start_z = body_pose(self._item)[2, 3]
        others = [bodies["/World/" + name] for name in self.objects if name not in (self.station, self.item)]
        self._others = [(body, body_pose(body)) for body in others]
        self._contacts = Contacts(simulation, "/World/" + self.item, "/World/" + self.station)
        self._release = StableRelease(simulation, self.config.success, self._station, self._item)
        self._lifted = False
        self._failure = None

    @abstractmethod
    def placement(self, relative):
        """Check the current item pose in the destination frame and return diagnostics."""

    def _evaluate(self):
        limits = self.config.success
        item, station = body_pose(self._item), body_pose(self._station)
        motion = corner_motion_mm(station, self._start, self.station_mm)
        other_motion = max((corner_motion_mm(body_pose(b), start, self.item_mm)
                            for b, start in self._others), default=0.)
        if motion > limits.station_motion_mm:
            self._failure = "station_moved"
        elif self._others and other_motion > limits.other_motion_mm:
            self._failure = "other_item_moved"

        contact = self._contacts.read(limits.contact_n)
        if contact.pinched and 1000 * (item[2, 3] - self._start_z) >= limits.lift_mm:
            self._lifted = True
        seated, metrics = self.placement(np.linalg.solve(station, item))
        support = float(contact.support[0] @ station[:3, 2])
        seconds = self._release.update(placed=self._lifted and seated and contact.released,
                                       contact=support >= limits.support_n)
        metrics.update(item=self.item, station_motion_mm=motion, other_motion_mm=other_motion,
                       lifted=self._lifted, seated=seated, released=contact.released,
                       supported=self._release.supported, stable_seconds=seconds)
        return Outcome(self._failure is None and seconds >= limits.stable_s, metrics, self._failure)
