"""Aim a passive swivel spotlight at a framed print on a miniature exhibition stand."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import body_pose, local_frame, select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits
from tasks.core.transfer_task import corner_motion_mm


def layout(seed):
    return (sample_choice(seed, "spotlight.hanging", range(6)),
            sample_choice(seed, "spotlight.pan", (-12.5, 12.5)))


class SpotlightLimits(Limits):
    display_motion_mm: PositiveFloat
    center_error_mm: PositiveFloat


class SpotlightConfig(InstrumentConfig):
    device = "Gallery"
    success: SpotlightLimits


class AimSpotlight(InstrumentTask):
    Config = SpotlightConfig
    links = ("Frame", "Head", "Display")

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        order, angle = layout(seed)
        display, head = self.device.GetChild("Display"), self.device.GetChild("Head")
        select_variant(display, "Hanging", order)
        UsdGeom.XformCommonAPI(head).SetRotate(Gf.Vec3f(0, 0, angle))
        self._picture = local_frame(display, "Sailboat")
        self._lamp = local_frame(head, "Emitter")

    def _reset(self, simulation):
        super()._reset(simulation)
        self._display_start = body_pose(self.bodies["Display"])

    def play_once(self, p):
        """Locate the sailboat, attend to the low swivel handle, then check the illuminated print."""
        p.look("find sailboat")
        target = p.fixture("Gallery/Display", self._picture)[:3, 3]
        p.look("yellow handle")
        head = p.pose("Gallery/Head")
        centre = head[:3, 3] + head[:3, :3] @ [0, 0, 100]
        x, y, _ = target - centre
        bearing = np.degrees(np.arctan2(y, x))
        grasp = p.rotation("y", -40) @ p.vertical(0)
        start = head[:3, :3] @ grasp
        finish = p.rotation("z", bearing) @ grasp
        p.move("L", centre - 48 * start[:, 2], rot=start, gap=42, t=2.68, tag="reach lamp")
        p.move("L", centre, rot=start, linear=True, t=.8, tag="straddle handle")
        p.grip("L", 21.4, tag="grasp handle")
        p.move("L", centre, rot=finish, linear=True, t=1.28, wait=.28, tag="pan light")
        p.grip("L", 44, tag="release handle")
        p.move("L", centre - 48 * finish[:, 2], rot=finish, linear=True, t=.76, tag="clear light")
        p.home("L", t=2.6)
        p.look("check spotlight")

    def readout(self, relative, contacts):
        limits = self.config.success
        motion = corner_motion_mm(body_pose(self.bodies["Display"]), self._display_start, (166, 516, 638))
        if motion > limits.display_motion_mm:
            self.failure = self.failure or "display_moved"
        # Trace the emitter's -Z axis in the actual sailboat print's frame.
        # Its printed face is x=0, with positive x pointing into the backing.
        emitter = np.linalg.solve(relative["Display"] @ self._picture, relative["Head"] @ self._lamp)
        origin, ray = emitter[:3, 3], -emitter[:3, 2]
        error = None
        if origin[0] < 0 and ray[0] > 1e-6:
            hit = origin - ray * (origin[0] / ray[0])
            error = float(np.linalg.norm(hit[1:]) * 1000)
        aligned = error is not None and error <= limits.center_error_mm
        return contacts["Head"].touched, aligned, dict(center_error_mm=error, display_motion_mm=motion)
