"""Flag a rubbed patch in the specular finish of a sample on a quality-control tray."""

import numpy as np

from env.seed import sample_choice
from tasks.core.base_task import local_frame, select_variant
from tasks.core.transfer_task import SelectionLimits, TransferTask, WorkstationConfig, arrange, tilt_deg


def layout(seed):
    return (sample_choice(seed, "inspection.tile", range(3)),
            sample_choice(seed, "inspection.marker", [-1, 1]))


class InspectionConfig(WorkstationConfig):
    assets = {"Tray": "inspection_tray", "Marker": "rework_marker", "Lamp": "inspection_lamp"}
    success: SelectionLimits


class MarkSurfaceDefect(TransferTask):
    Config = InspectionConfig
    station, item = "Tray", "Marker"
    station_mm = (168, 246, 29)
    item_mm = (188, 198, 320)  # Bounding envelope of the lamp about its weighted base.

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self._damaged, side = layout(seed)
        tray = self.objects[self.station]
        select_variant(tray, "Scuff", self._damaged)
        self._well = local_frame(tray, f"Well{self._damaged}")
        arrange(self.objects[self.item], self.config.objects[self.item], dy_mm=side*196)

    def play_once(self, p):
        """Sweep the reflection over all three samples before placing the marker."""
        p.look("raking light")
        p.look("inspect middle")
        p.look("inspect right")
        p.look("mark sample")
        side = "L" if p.pose("Marker")[1, 3] > 0 else "R"
        p.transfer(self.item, "Tray", self._well, height=24.0, opening=46.0, pinch=30.3,
                   high=86.0, drop=2.0, side=side, tilt=-32)

    def placement(self, relative):
        limits = self.config.success
        pose = np.linalg.solve(self._well, relative)
        # Keep the entire marker inside the selected rim even if it rotated during grasp.
        centre = pose[:3, 3]*1000 + pose[:3, 2]*16
        half_span = np.abs(pose[:2, :3]) @ [17., 17., 16.]
        inside = bool(np.all(np.abs(centre[:2]) + half_span <= 23.))
        height, tilt = float(pose[2, 3]*1000), tilt_deg(pose)
        seated = inside and abs(height) <= limits.height_mm and tilt <= limits.tilt_deg
        return seated, dict(sample=str(self._damaged+1), inside=inside, height_mm=height, tilt_deg=tilt)
