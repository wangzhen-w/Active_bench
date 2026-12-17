"""Insert a handled tray through the open end of the one vacant shelf."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice
from tasks.base import local_frame, select_variant
from tasks.handling import TransferLimits, TransferTask, WorkstationConfig, arrange, tilt_deg


def layout(seed):
    return (sample_choice(seed, "rack.empty_level", (0, 1, 2)),
            sample_choice(seed, "rack.tray_offset_mm", (-22, 0, 22)))


class ShelfLimits(TransferLimits):
    yaw_deg: float = Field(gt=0, lt=45)
    depth_mm: float = Field(gt=0, le=5.)


class ShelfConfig(WorkstationConfig):
    assets = {"Rack": "tray_rack", "Tray": "handled_tray"}
    success: ShelfLimits


class Task(TransferTask):
    Config = ShelfConfig
    station, item = "Rack", "Tray"
    station_mm = (104, 104, 151)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.level, self.offset_mm = layout(seed)
        rack = self.objects[self.station]
        select_variant(rack, "Vacancy", self.level)
        self._bay = local_frame(rack, "Bay" + str(self.level))
        arrange(self.objects[self.item], self.config.objects[self.item], dx_mm=self.offset_mm)

    def reset(self, simulation):
        super().reset(simulation)
        self._entered = False

    def placement(self, relative):
        limits = self.config.success
        pose = np.linalg.solve(self._bay, relative)
        x, y, z = (pose[:3, 3] * 1000).tolist()
        tilt = tilt_deg(pose)
        yaw = float(abs(np.degrees(np.arctan2(pose[1, 0], pose[0, 0]))))
        span = np.abs(pose[:2, :3]) @ [80., 78., 21.]
        centred = abs(y + 10.5 * pose[1, 2]) + span[1]/2 <= 48.
        # Observe the leading section inside the opening before accepting a seated tray.
        if self._lifted and 50. <= x <= 80. and centred and -1 <= z <= 23 and tilt <= 9 and yaw <= 12:
            self._entered = True
        behind_lip = abs(x - 5 + 10.5 * pose[0, 2]) + span[0]/2 <= 50.
        seated = bool(self._entered and centred and behind_lip and abs(x) <= limits.depth_mm
                      and abs(z) <= limits.height_mm and yaw <= limits.yaw_deg and tilt <= limits.tilt_deg)
        return seated, dict(level=self.level, offset_mm=self.offset_mm, entered=self._entered,
                            depth_error_mm=x, lateral_mm=y, height_mm=z, tilt_deg=tilt, yaw_deg=yaw)
