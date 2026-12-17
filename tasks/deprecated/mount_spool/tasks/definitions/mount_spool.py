"""Match a winding direction and seat the selected ribbon reel on the spindle."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice
from tasks.core.base_task import local_frame, select_variant
from tasks.core.transfer_task import SelectionLimits, TransferTask, WorkstationConfig, tilt_deg

REELS = ("ReelA", "ReelB")
DIRECTIONS = ("clockwise", "counterclockwise")


def layout(seed):
    first = sample_choice(seed, "reel.first_winding", DIRECTIONS)
    wanted = sample_choice(seed, "reel.feed", DIRECTIONS)
    return (first, next(value for value in DIRECTIONS if value != first)), wanted


class SpoolLimits(SelectionLimits):
    radial_mm: float = Field(gt=0, le=3.)


class SpoolConfig(WorkstationConfig):
    assets = {"Stand": "ribbon_stand", **dict.fromkeys(REELS, "ribbon_reel")}
    success: SpoolLimits


class MountSpool(TransferTask):
    Config = SpoolConfig
    station = "Stand"
    station_mm = (122, 118, 40)
    item_mm = (64, 64, 50)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        order, self.feed = layout(seed)
        self.item = REELS[order.index(self.feed)]
        for name, direction in zip(REELS, order):
            select_variant(self.objects[name], "Winding", direction)
        select_variant(self.objects[self.station], "Feed", self.feed)
        self._seat = local_frame(self.objects[self.station], "Seat")

    def play_once(self, p):
        """Compare winding marks, then guide the matching reel down the spindle by its hub."""
        p.look("read hubs")
        # Pinch the raised white hub above both flanges. The bore stays open.
        p.transfer(
            self.item,
            "Stand",
            self._seat,
            height=46.8,
            opening=46.0,
            pinch=31.0,
            high=118.0,
            tilt=-12,
            drop=2.2,
            spindle=True,
        )

    def placement(self, relative):
        limits = self.config.success
        pose = np.linalg.solve(self._seat, relative)
        # Check both ends of the 26 mm straight pin section against the 20 mm through bore.
        axis = pose[:3, 2]
        base = 1000 * pose[:3, 3]
        tip = base + 26. * axis
        radial = float(max(np.linalg.norm(base[:2]), np.linalg.norm(tip[:2])))
        height, tilt = float(base[2]), tilt_deg(pose)
        seated = radial <= limits.radial_mm and abs(height) <= limits.height_mm and tilt <= limits.tilt_deg
        return seated, dict(feed=self.feed, radial_mm=radial, height_mm=height, tilt_deg=tilt)
