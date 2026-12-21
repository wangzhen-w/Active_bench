"""Flag a rubbed patch in the specular finish of a sample on a quality-control tray."""

import numpy as np

from env.seed import sample_choice, sample_xy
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

    def camera_offsets(self, seed):
        x, y = sample_xy(seed, "inspection.tray", 25, 30)
        lx, ly = sample_xy(seed, "inspection.lamp", 18, 16)
        # The specular viewing direction moves opposite the light about the normal.
        return {view: (x-.89*lx, y-.89*ly, 0.) for view in ("raking light", "inspect middle", "inspect right")}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self._damaged, side = layout(seed)
        tray = self.objects[self.station]
        select_variant(tray, "Scuff", self._damaged)
        self._well = local_frame(tray, f"Well{self._damaged}")
        x, y = sample_xy(seed, "inspection.tray", 25, 30)
        lx, ly = sample_xy(seed, "inspection.lamp", 18, 16)
        mx, my = sample_xy(seed, "inspection.marker_start", 30, 20)
        arrange(tray, self.config.objects["Tray"], dx_mm=x, dy_mm=y)
        arrange(self.objects["Lamp"], self.config.objects["Lamp"], dx_mm=x+lx, dy_mm=y+ly)
        arrange(self.objects[self.item], self.config.objects[self.item], dx_mm=mx, dy_mm=side*196+my)

    def play_once(self, p):
        """Sweep the reflection over all three samples before placing the marker."""
        p.look("raking light")
        p.look("inspect middle")
        p.look("inspect right")
        p.look("mark sample")
        side = "L" if p.pose("Marker")[1, 3] > 0 else "R"
        rot = p.rotation("y", -32) @ p.vertical(0)
        p.pick(side, self.item, (0, 0, 24), rot, 46., 32.5, 86.)
        well = p.fixture(self.station, self._well)
        above = [*well[:2, 3], 86.]
        p.move(side, above, rot=rot, t=1.52, linear=True, wait=.2, tag="carry Marker")
        # Re-measure the grip inside the rim. The marker stays in the fingers
        # until its flat base reaches the bottom of the recess.
        p.guide(side, self.item, well, (0, 0, 4), 1.12, "enter rim")
        p.guide(side, self.item, well, (0, 0, .08), .52, "seat Marker")
        p.grip(side, 46., t=.36, wait=.24, tag="release Marker")
        p.move(side, above, rot=rot, t=.96, linear=True, tag="clear Marker")
        p.home(side, t=2.44)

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
