"""Assemble three loose wooden building blocks to match a glossy sample card."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice
from tasks.base import BaseTask, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.contacts import Contacts
from tasks.handling import TransferLimits, WorkstationConfig, arrange, corner_motion_mm, tilt_deg

WALLS = ("Blue", "Gold")
SUPPORTS = {"Blue": ("Board",), "Gold": ("Board",), "Roof": WALLS}


class HouseLimits(TransferLimits):
    offset_mm: float = Field(gt=0, lt=5)
    yaw_deg: float = Field(gt=0, lt=45)


class HouseConfig(WorkstationConfig):
    assets = {"Board": "house_board", "Blue": "house_blue_wall",
              "Gold": "house_gold_wall", "Roof": "house_roof"}
    success: HouseLimits


def layout(seed):
    return (sample_choice(seed, "house.left", WALLS),
            sample_choice(seed, "house.chimney", ("Left", "Right")),
            sample_choice(seed, "house.supply", WALLS),
            sample_choice(seed, "house.roof", (-1, 1)))


class Task(BaseTask):
    Config = HouseConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        left, chimney, supply, side = layout(seed)
        board = self.objects["Board"]
        select_variant(board, "Design", left + chimney)
        self._targets = {k: local_frame(board, "Left" if k == left else "Right") for k in WALLS}
        self._targets["Roof"] = local_frame(board, "Gable")
        if chimney == "Right":
            self._targets["Roof"][:3, :2] *= -1

        # The supply layout is independent of the card, including which side
        # the roof starts on. All pieces start upright with the same rotation.
        for k in SUPPORTS:
            prim, spec = self.objects[k], self.config.objects[k]
            if (k in WALLS and supply != "Blue") or (k == "Roof" and side < 0):
                arrange(prim, spec, dy_mm=-2000*spec.position[1])
            report_contacts(prim)

    def reset(self, simulation):
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        self._start = {k: body_pose(b) for k, b in self._bodies.items()}
        self._contacts = {k: Contacts(simulation, "/World/"+k, *("/World/"+s for s in supports))
                          for k, supports in SUPPORTS.items()}
        self._lifted = set()
        self._bearing = set()
        self._failure = None
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values())

    def evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(b) for k, b in self._bodies.items()}
        board = poses["Board"]
        shift = corner_motion_mm(board, self._start["Board"], (204, 188, 75))
        if shift > limits.station_motion_mm:
            self._failure = "board_moved"

        metrics, seated, released, loaded = {}, set(), set(), set()
        for k, sensor in self._contacts.items():
            contact = sensor.read(limits.contact_n)
            if contact.pinched and 1000*(poses[k][2, 3]-self._start[k][2, 3]) >= limits.lift_mm:
                self._lifted.add(k)
            if contact.released:
                released.add(k)
            # A single wall cannot carry the roof. Require both positive loads
            # in the same physics step, even if the centre of the roof is correct.
            bearing = contact.support @ board[:3, 2] >= limits.support_n
            if bearing.all():
                loaded.add(k)
            elif bearing.any():
                # A live, one-sided load overrides an earlier two-sided one.
                self._bearing.discard(k)

            delta = np.linalg.solve(board @ self._targets[k], poses[k])
            x, y, z = delta[:3, 3]*1000
            offset = float(np.hypot(x, y))
            yaw = abs(float(np.degrees(np.arctan2(delta[1, 0], delta[0, 0]))))
            if k in WALLS:
                yaw = min(yaw, 180-yaw)  # Painted on both faces, unlike the chimney.
            if (offset <= limits.offset_mm and abs(z) <= limits.height_mm and
                    tilt_deg(delta) <= limits.tilt_deg and yaw <= limits.yaw_deg):
                seated.add(k)
            metrics[k.lower()+"_offset_mm"] = offset
            metrics[k.lower()+"_yaw_deg"] = yaw

        # PhysX can put each wall to sleep before the next piece is placed.
        # Retain only real bearing on the same released, aligned support stack.
        self._bearing = (self._bearing | loaded) & seated & released
        if not self._bearing.issuperset(WALLS):
            self._bearing.discard("Roof")
        ready = len(self._lifted) == len(self._bearing) == len(SUPPORTS)
        seconds = self._release.update(placed=ready, contact=ready)
        metrics.update(seated=len(seated), lifted=len(self._lifted), supported=len(self._bearing),
                       roof_on_both_walls="Roof" in self._bearing, released=len(released) == len(SUPPORTS),
                       board_motion_mm=shift, stable_seconds=seconds)
        return Outcome(not self._failure and seconds >= limits.stable_s, metrics, self._failure)
