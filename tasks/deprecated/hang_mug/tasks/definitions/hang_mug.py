"""Thread the peg through the mug handle and let the cup swing to rest."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import Config, local_frame, select_variant
from tasks.core.transfer_task import TransferTask, WorkstationConfig, arrange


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


class HangMug(TransferTask):
    Config = MugConfig
    station, item = "Shelf", "Mug"
    station_mm = (260, 156, 258)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        peg, handle = layout(seed)
        shelf = self.objects["Shelf"]
        # Mirror the workstation with the visible handle side. The loop
        # faces the shelf and every peg occurs with each handed layout.
        side = 1 if handle < 0 else -1
        arrange(shelf, self.config.objects["Shelf"], dy_mm=-110 * side)
        select_variant(shelf, "Hook", peg)
        self._peg = local_frame(shelf, "Peg")
        arrange(self.objects["Mug"], self.config.objects["Mug"], dy_mm=18 * side, yaw_deg=handle)

    def play_once(self, p):
        """Thread the front-facing peg through the mug handle and lower the cup."""
        peg = p.fixture("Shelf", self._peg)
        mug = p.pose("Mug")
        # Leave the loop free. Approach the cylindrical wall a little below
        # the waist so the wrist camera passes beneath the wooden shelf.
        side = "R" if mug[1, 0] > 0 else "L"
        p.look("right shelf" if side == "L" else "left shelf")
        sign = 1 if side == "L" else -1
        # Fan the wrist a few degrees as the peg moves along the rail.
        along = (peg[1, 3] - p.pose("Shelf")[1, 3]) * sign
        rot = p.vertical((-49.75 + 3.25 * along / 76) * sign) @ p.rotation("y", -74)
        grip = mug[:3, 3] + (0, 0, 26) - 9 * rot[:, 2]
        p.move(side, grip + (0, 0, 66), gap=80, rot=rot, t=2.76, tag="approach mug")
        p.move(side, grip, rot=rot, linear=True, t=1.04, tag="cup")
        p.grip(side, 55, t=0.52, tag="pinch cup")
        p.move(side, grip + (0, 0, 66), rot=rot, linear=True, t=1.24, tag="lift")

        # Keep the original handle side. A small correction cancels both sag
        # and twist in the pads, without needing to rotate the cup by half a turn.
        cup = p.pose("Mug")
        hand = p.chains[side].fk(p.current(side)[:6])
        goal = mug.copy()
        goal[:3, 3] = peg[:3, 3] - mug[:3, :3] @ [42.25, 0, 32] + (0, 0, 1)
        target = goal @ np.linalg.solve(cup, hand)
        rot = target[:3, :3]
        x, y, z = target[:3, 3]
        p.move(side, (x - 131, y, z), rot=rot, t=2.04, linear=True, tag="eye level")
        p.move(side, (x - 55, y, z), rot=rot, t=1.56, linear=True, tag="thread peg")
        p.move(side, (x - 55, y, z - 3), rot=rot, t=0.4, linear=True, tag="lower mug")
        p.grip(side, 78, t=0.56, wait=0.32, tag="drop handle")
        escape = np.array([x - 55, y, z - 3]) - 74 * rot[:, 2]
        escape[2] = z - 10
        if along > 0:
            rot = p.rotation("z", 5.2 * sign) @ rot
        p.move(side, escape, rot=rot, t=1.4, linear=True, tag="back away")
        p.move(side, grip + (0, 0, 68), rot=target[:3, :3], t=1.68, linear=True, tag="clear shelf")
        p.home(side, t=2.68)

    def placement(self, relative):
        return threaded(self._peg, relative, self.config.success)
