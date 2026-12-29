"""Insert a handled tray through the open end of the one vacant shelf."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import local_frame, select_variant
from tasks.core.transfer_task import TransferLimits, TransferTask, WorkstationConfig, arrange, tilt_deg


def layout(seed):
    return (sample_choice(seed, "rack.empty_level", (0, 1, 2)),
            sample_choice(seed, "rack.tray_offset_mm", (-22, 0, 22)))


class ShelfLimits(TransferLimits):
    yaw_deg: float = Field(gt=0, lt=45)
    depth_mm: float = Field(gt=0, le=5.)


class ShelfConfig(WorkstationConfig):
    assets = {"Rack": "tray_rack", "Tray": "handled_tray"}
    success: ShelfLimits


class ShelveTray(TransferTask):
    Config = ShelfConfig
    station, item = "Rack", "Tray"
    station_mm = (104, 104, 221)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.level, self.offset_mm = layout(seed)
        rack = self.objects[self.station]
        select_variant(rack, "Vacancy", self.level)
        self._bay = local_frame(rack, "Bay" + str(self.level))
        x, y = sample_xy(seed, "rack.cabinet", 31, 38)
        arrange(rack, self.config.objects[self.station], dx_mm=x, dy_mm=y)
        tx, ty = sample_xy(seed, "rack.pickup", 35, 10)
        arrange(self.objects[self.item], self.config.objects[self.item], dx_mm=tx, dy_mm=self.offset_mm+ty)

    def _reset(self, simulation):
        super()._reset(simulation)
        self._entered = False

    def play_once(self, p):
        """Find the open bay and guide the tray in by its exposed handle."""
        p.look("vacant shelf")
        p.look("tray and shelf")
        # The handle points toward -X. Keep the jaws on its two silicone pads,
        # outside the rack even at full depth.
        side, item = "R", "Tray"
        handle = 83.0
        height = 23.0
        rot = p.rotation("y", -52) @ p.vertical(0)
        p.pick(side, item, (-handle, 0, height), rot, 42.0, 25.2, 139.0, lift_view="guide tray")
        bay = p.fixture("Rack", self._bay)
        p.guide(side, item, bay, (114, 0, 11), 1.12, "align Tray")
        p.guide(side, item, bay, (65, 0, 11), 0.84, "enter shelf")
        p.guide(side, item, bay, (0, 0, 9), 1.12, "insert Tray")
        # Ease the full tray onto the shelf before opening the jaws.
        p.guide(side, item, bay, (0, 0, 0), 0.72, "seat Tray")
        p.grip(side, 42.0, t=0.4, wait=0.24, tag="release Tray")
        # Withdraw along the cabinet opening, clear of both uprights.
        axes = bay[:3, :3]
        rot = axes @ p.rotation("z", 180) @ rot
        point = bay[:3, 3] + axes @ (handle, 0, height + 21)
        p.move(side, point, rot=rot, t=0.68, linear=True, tag="clear Tray")
        p.move(side, point + 92 * axes[:, 0], rot=rot, t=1.2, linear=True, tag="withdraw")
        p.home(side, t=2.44)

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
