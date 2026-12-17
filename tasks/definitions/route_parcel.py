"""Route an upright parcel using its top address label and permuted sorting bins."""

from itertools import permutations

import numpy as np

from env.seed import sample_choice
from tasks.core.base_task import local_frame, select_variant
from tasks.core.transfer_task import TransferLimits, TransferTask, WorkstationConfig, tilt_deg

LETTERS = "ABC"
ORDERS = tuple("".join(order) for order in permutations(LETTERS))


def layout(seed):
    return (sample_choice(seed, "parcel.label", LETTERS),
            sample_choice(seed, "parcel.bin_order", ORDERS))


class ParcelConfig(WorkstationConfig):
    assets = {"Sorter": "parcel_sorter", "Parcel": "addressed_parcel"}
    success: TransferLimits


class RouteParcel(TransferTask):
    Config = ParcelConfig
    station, item = "Sorter", "Parcel"
    station_mm = (144, 294, 47)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.address, self.order = layout(seed)
        select_variant(self.objects[self.item], "Address", self.address)
        select_variant(self.objects[self.station], "Order", self.order)
        self._bin = local_frame(self.objects[self.station], "Bin" + str(self.order.index(self.address)))

    def play_once(self, p):
        """Read the address and bin labels, then lower the parcel into the matching bin."""
        p.look("address slots")
        p.look("route package")
        p.transfer(self.item, "Sorter", self._bin, height=35.0, opening=65.0, pinch=48.5,
                   high=110.0, drop=3.2, tilt=-24)

    def placement(self, relative):
        limits = self.config.success
        pose = np.linalg.solve(self._bin, relative)
        # The parcel frame is on the base. Include both upper and lower corners.
        centre = 1000 * pose[:3, 3] + pose[:3, 2] * 26
        span = np.abs(pose[:2, :3]) @ [70., 52., 52.]
        inside = np.all(2 * np.abs(centre[:2]) + span <= [100., 92.])
        height, tilt = float(pose[2, 3] * 1000), tilt_deg(pose)
        seated = bool(inside and abs(height) <= limits.height_mm and tilt <= limits.tilt_deg)
        return seated, dict(address=self.address, bin_order=self.order, inside=bool(inside),
                            height_mm=height, tilt_deg=tilt)
