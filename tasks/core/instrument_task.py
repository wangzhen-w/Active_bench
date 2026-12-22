"""Joint readouts and release conditions for free-standing instruments."""

from abc import abstractmethod
from math import atan2, degrees
from typing import ClassVar

import numpy as np
from pydantic import PositiveFloat, field_validator
from scipy.spatial.transform import Rotation

from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, TaskConfig, body_pose, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import arrange


class Limits(Config):
    contact_n: PositiveFloat
    base_motion_mm: PositiveFloat
    base_rotation_deg: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class InstrumentConfig(TaskConfig):
    device: ClassVar[str]
    on_riser: ClassVar[bool] = False
    success: Limits

    @field_validator("objects")
    @classmethod
    def single_assembly(cls, objects):
        expected = {cls.device}
        if cls.on_riser:
            expected.add("Riser")
        if set(objects) != expected:
            support = " and a monitor riser" if cls.on_riser else ""
            raise ValueError(f"Expected a single {cls.device} assembly{support}")
        if cls.on_riser and objects["Riser"].asset != "monitor_riser/standard":
            raise ValueError("Riser must use the standard monitor riser")
        return objects


def pitch_deg(relative_pose):
    return degrees(atan2(relative_pose[0, 2], relative_pose[2, 2]))


def set_slide_start(prim, x_mm, *, guide="Slide"):
    """Place a passive X slider and align both joint frames before starting PhysX."""
    from pxr import UsdGeom, UsdPhysics

    joint = UsdPhysics.PrismaticJoint(prim.GetParent().GetChild(guide))
    if not joint or joint.GetBody1Rel().GetTargets() != [prim.GetPath()] or joint.GetAxisAttr().Get() != "X":
        raise ValueError(f"Missing {guide} X guide for {prim.GetPath()}")
    pos = prim.GetAttribute("xformOp:translate").Get()
    pivot = joint.GetLocalPos0Attr().Get()
    # A large initial joint coordinate triggers a disjoint-frames warning.
    # Re-zero at the sampled position, keeping the physical end stops fixed.
    start = .001*x_mm
    delta = start-pivot[0]
    lo, hi = joint.GetLowerLimitAttr(), joint.GetUpperLimitAttr()
    # USD joint limits are float32 metres. A nominal end stop may round to the inside.
    if not lo.Get()-1e-8 <= delta <= hi.Get()+1e-8:
        raise ValueError(f"{x_mm} mm lies outside the guide travel for {prim.GetPath()}")
    lo.Set(min(0., lo.Get()-delta))
    hi.Set(max(0., hi.Get()-delta))
    pos[0] = pivot[0] = start
    joint.GetLocalPos0Attr().Set(pivot)
    UsdGeom.XformCommonAPI(prim).SetTranslate(pos)


class InstrumentTask(BaseTask):
    """A captive control must be adjusted and the whole instrument left at rest."""

    links: tuple[str, ...]
    supports: dict[str, tuple[str, ...]] = {}

    def place(self, dx_mm, dy_mm):
        """Translate the whole assembly, including any free-standing riser."""
        for name, prim in self.objects.items():
            arrange(prim, self.config.objects[name], dx_mm=dx_mm, dy_mm=dy_mm)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.device = self.objects[self.config.device]
        for name in self.links:
            link = self.device.GetChild(name)
            if not link:
                raise ValueError(f"Missing link {self.device.GetPath()}/{name}")
            report_contacts(link)

    def _reset(self, simulation):
        self.sim = simulation
        paths = {name: f"/World/{self.config.device}/{name}" for name in self.links}
        self.bodies = {name: simulation.scene.rigid_objects[path] for name, path in paths.items()}
        self._contacts = {}
        for name, path in paths.items():
            supports = [paths[k] for k in self.supports.get(name, ())]
            self._contacts[name] = Contacts(simulation, path, *supports)
        self._base_start = body_pose(self.bodies["Frame"])
        self._release = StableRelease(simulation, self.config.success, *self.bodies.values())
        self._operated = False
        self.failure = None

    def _evaluate(self):
        limits = self.config.success
        frame = body_pose(self.bodies["Frame"])
        delta = np.linalg.solve(self._base_start, frame)
        shift = float(np.linalg.norm(delta[:3, 3])*1000)
        rotation = float(np.degrees(Rotation.from_matrix(delta[:3, :3]).magnitude()))
        if shift > limits.base_motion_mm or rotation > limits.base_rotation_deg:
            self.failure = self.failure or "instrument_moved"
        contacts = {name: view.read(limits.contact_n) for name, view in self._contacts.items()}
        relative = {name: np.linalg.solve(frame, body_pose(body))
                    for name, body in self.bodies.items() if name != "Frame"}
        operated, ready, metrics = self.readout(relative, contacts)
        self._operated |= bool(operated)
        released = all(c.released for c in contacts.values())
        # Bearings support captive parts. A loose part needs separate support evidence in readout().
        placed = bool(ready and self._operated and released and self.failure is None)
        stable = self._release.update(placed=placed, contact=True)
        metrics.update(operated=self._operated, released=released, stable_seconds=stable,
                       base_motion_mm=shift, base_rotation_deg=rotation)
        return Outcome(stable >= limits.stable_s, metrics, self.failure)

    @abstractmethod
    def readout(self, relative, contacts):
        """Return (operated by a gripper on this step, desired reading, diagnostics)."""
