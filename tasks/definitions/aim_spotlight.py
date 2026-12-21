"""Aim a passive swivel spotlight at one of three freestanding prints."""

from itertools import permutations
from math import cos, radians, sin

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import body_pose, local_frame
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits
from tasks.core.transfer_task import corner_motion_mm


PRINTS = ("Sailboat", "Mountain", "Balloon")
ORDERS = tuple(permutations(PRINTS))


def layout(seed):
    return (sample_choice(seed, "spotlight.hanging", range(len(ORDERS))),
            sample_choice(seed, "spotlight.pan", (-12.5, 12.5)))


def stands(seed):
    """Each holder has its own base, facing the lamp at the foot of its beam."""
    # A fixed-elevation lamp can only centre the beam within a narrow range
    # of radii. The 166 mm frames need at least 23 degrees of separation.
    middle = sample_uniform(seed, "spotlight.middle", -3., 3.)
    angles = (middle + sample_uniform(seed, "spotlight.left_gap", 24., 28.),
              middle, middle - sample_uniform(seed, "spotlight.right_gap", 24., 28.))
    for index, angle in enumerate(angles):
        radius = sample_uniform(seed, f"spotlight.radius{index}", 415., 425.)
        yield radius*cos(radians(angle)), radius*sin(radians(angle)), angle


class SpotlightLimits(Limits):
    display_motion_mm: PositiveFloat
    center_error_mm: PositiveFloat


class SpotlightConfig(InstrumentConfig):
    device = "Gallery"
    success: SpotlightLimits


class AimSpotlight(InstrumentTask):
    Config = SpotlightConfig
    links = ("Frame", "Head", *PRINTS)

    def camera_offsets(self, seed):
        x, y = sample_xy(seed, "spotlight.base", 18, 25)
        # Centre both wide shots on the stands as a group, regardless of
        # which one has the boat or where the lamp currently points.
        y += .5 * sum(s[1] for s in tuple(stands(seed))[::2])
        return {tag: (x, y, 0.) for tag in ("find sailboat", "check spotlight")}

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        order, angle = layout(seed)
        self.place(*sample_xy(seed, "spotlight.base", 18, 25))
        for name, (x, y, yaw) in zip(ORDERS[order], stands(seed), strict=True):
            stand = UsdGeom.XformCommonAPI(self.device.GetChild(name))
            stand.SetTranslate(Gf.Vec3d(.001*x, .001*y, 0.))
            stand.SetRotate(Gf.Vec3f(0, 0, yaw))
        head = self.device.GetChild("Head")
        angle += sample_uniform(seed, "spotlight.start", -1.5, 1.5)
        UsdGeom.XformCommonAPI(head).SetRotate(Gf.Vec3f(0, 0, angle))
        self._picture = local_frame(self.device.GetChild("Sailboat"), "Print")
        self._lamp = local_frame(head, "Emitter")

    def _reset(self, simulation):
        super()._reset(simulation)
        self._display_start = {key: body_pose(self.bodies[key]) for key in PRINTS}

    def play_once(self, p):
        """Locate the sailboat, attend to the low swivel handle, then check the illuminated print."""
        p.look("find sailboat")
        target = p.fixture("Gallery/Sailboat", self._picture)[:3, 3]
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
        motion = max(corner_motion_mm(body_pose(self.bodies[key]), start, (146, 166, 638))
                     for key, start in self._display_start.items())
        if motion > limits.display_motion_mm:
            self.failure = self.failure or "display_moved"
        # Trace the emitter's -Z axis in the actual sailboat print's frame.
        # Its printed face is x=0, with positive x pointing into the backing.
        emitter = np.linalg.solve(relative["Sailboat"] @ self._picture, relative["Head"] @ self._lamp)
        origin, ray = emitter[:3, 3], -emitter[:3, 2]
        error = None
        if origin[0] < 0 and ray[0] > 1e-6:
            hit = origin - ray * (origin[0] / ray[0])
            error = float(np.linalg.norm(hit[1:]) * 1000)
        aligned = error is not None and error <= limits.center_error_mm
        return contacts["Head"].touched, aligned, dict(center_error_mm=error, display_motion_mm=motion)
