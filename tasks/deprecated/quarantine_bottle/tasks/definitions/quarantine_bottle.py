"""Isolate the bottle with a torn tamper band while leaving the intact pair alone."""

import numpy as np

from env.seed import sample_choice
from tasks.core.base_task import local_frame, select_variant
from tasks.core.transfer_task import SelectionLimits, TransferTask, WorkstationConfig, arrange, tilt_deg

BOTTLES = ("BottleA", "BottleB", "BottleC")


def layout(seed):
    return (sample_choice(seed, "bottle.damaged", BOTTLES),
            sample_choice(seed, "bottle.row_x_mm", (-15, 0, 15)))


class BottleConfig(WorkstationConfig):
    assets = {"RejectBin": "reject_bin", **dict.fromkeys(BOTTLES, "inspection_bottle")}
    success: SelectionLimits


class QuarantineBottle(TransferTask):
    Config = BottleConfig
    station = "RejectBin"
    station_mm = (106, 106, 22)
    item_mm = (50, 50, 99)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.item, self.shift_mm = layout(seed)
        for name in BOTTLES:
            arrange(self.objects[name], self.config.objects[name], dx_mm=self.shift_mm)
            select_variant(self.objects[name], "Band", "broken" if name == self.item else "intact")
        self._floor = local_frame(self.objects[self.station], "Floor")

    def play_once(self, p):
        """Inspect the seals, then carry the damaged bottle upright to the reject bin."""
        p.look("check seals")
        # The straight wall ends at 58 mm. Leave the shoulder and tamper band untouched.
        p.transfer(self.item, "RejectBin", self._floor, height=47.0, opening=62.0, pinch=46.0,
                   high=168.0, drop=2.0, tilt=-28, lift_view="watch bin")

    def placement(self, relative):
        limits = self.config.success
        pose = np.linalg.solve(self._floor, relative)
        x, y, z = (pose[:3, 3] * 1000).tolist()
        # 84 mm square pocket with rounded corners. The cylindrical foot is 50 mm across.
        inside = max(abs(x), abs(y)) + 25 <= 42
        tilt = tilt_deg(pose)
        seated = inside and abs(z) <= limits.height_mm and tilt <= limits.tilt_deg
        return seated, dict(row_offset_mm=self.shift_mm, inside=inside, height_mm=z, tilt_deg=tilt)
