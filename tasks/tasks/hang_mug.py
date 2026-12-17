"""Thread the peg through the mug handle and let the cup swing to rest."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.base import Config, local_frame, select_variant
from tasks.handling import TransferTask, WorkstationConfig, arrange


class HangLimits(Config):
    contact_n: PositiveFloat
    lift_mm: PositiveFloat
    support_n: PositiveFloat
    station_motion_mm: PositiveFloat
    skew_deg: float = Field(gt=0., lt=45.)
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class MugConfig(WorkstationConfig):
    assets = {"Shelf": "mug_shelf", "Mug": "espresso_mug"}
    success: HangLimits


def layout(seed):
    peg = sample_choice(seed, "mug.peg", ("left", "middle", "right"))
    handle = sample_choice(seed, "mug.handle", (-90, 90))
    return peg, handle


def threaded(peg, mug, limits):
    # Intersect the shaft centreline with the mug's handle midplane, in mug coordinates.
    transform = np.linalg.solve(mug, peg)
    start = 1000 * transform[:3, 3]
    axis = -transform[:3, 1]
    skew = float(np.degrees(np.arccos(np.clip(abs(axis[1]), 0., 1.))))
    if skew > limits.skew_deg:
        return False, dict(skew_deg=skew)
    depth = -start[1] / axis[1]
    x, _, z = start + axis * depth
    # The rectangular shaft spans 3..64 mm from the rail. Its 18 mm narrow side
    # sets a 9 mm minimum centre clearance on a straight section of the handle.
    inside = (8 <= depth <= 59 and 38.4 <= x <= 46.1 and abs(z-32.) <= 7.2)
    return bool(inside), dict(skew_deg=skew, depth_mm=float(depth), eye_x_mm=float(x), eye_z_mm=float(z))


class Task(TransferTask):
    Config = MugConfig
    station, item = "Shelf", "Mug"
    station_mm = (260, 156, 200)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        peg, handle = layout(seed)
        shelf = self.objects["Shelf"]
        select_variant(shelf, "Hook", peg)
        self._peg = local_frame(shelf, "Peg")
        arrange(self.objects["Mug"], self.config.objects["Mug"], yaw_deg=handle)

    def placement(self, relative):
        return threaded(self._peg, relative, self.config.success)
