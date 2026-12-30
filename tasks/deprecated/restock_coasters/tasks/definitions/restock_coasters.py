"""Refill to a physical mark with any subset and ordering of the spare coasters."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Outcome, StableRelease, body_pose, local_frame, place_object, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import TransferLimits, WorkstationConfig, corner_motion_mm, tilt_deg

ORIGINAL = ("BaseA", "BaseB")
SPARES = ("SpareA", "SpareB", "SpareC")
THICKNESS_MM = 10.


class StackLimits(TransferLimits):
    offset_mm: float = Field(gt=0., lt=6.)


class StackConfig(WorkstationConfig):
    assets = {"Holder": "coaster_caddy", **dict.fromkeys(ORIGINAL + SPARES, "cork_round")}
    success: StackLimits


def layout(seed):
    return sample_choice(seed, "coaster.stock", (1, 2)), sample_choice(seed, "coaster.refill", (1, 2, 3))


def layers(relative, limits):
    """Find the continuous, flat portion of the stack in the deck frame, bottom first."""
    result = []
    for key, pose in sorted(relative.items(), key=lambda kv: kv[1][2, 3]):
        x, y, z = pose[:3, 3] * 1000
        if np.hypot(x, y) > limits.offset_mm:
            continue
        if tilt_deg(pose) > limits.tilt_deg or abs(z - len(result)*THICKNESS_MM) > limits.height_mm:
            break
        result.append(key)
    return tuple(result)


class RestockCoasters(BaseTask):
    Config = StackConfig

    def setup(self, stage, *, seed):
        self.seed = seed
        stock, add = layout(seed)
        self._stock = ORIGINAL[:stock]
        self._disks = self._stock + SPARES
        self.objects = {k: place_object(stage, k, self.config.objects[k]) for k in ("Holder", *self._disks)}
        holder = self.objects["Holder"]
        select_variant(holder, "Level", stock+add)
        self._deck = local_frame(holder, "Deck")
        self._target = (local_frame(holder, "Line")[2, 3] - self._deck[2, 3])*1000
        for key in self._disks:
            report_contacts(self.objects[key])

    def _reset(self, simulation):
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        self._start = {k: body_pose(b) for k, b in self._bodies.items()}
        self._supports = {k: [s for s in self.objects if s != k] for k in self._disks}
        self._contacts = {k: Contacts(simulation, "/World/"+k, *("/World/"+s for s in supports))
                          for k, supports in self._supports.items()}
        self._lifted = set()
        self._bearing = {}
        self._failure = None
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values())

    def play_once(self, p):
        """Compare the stack to the green line and add the missing layers one at a time."""
        p.look("level stripe")
        stock = len(self._stock)
        add = round(self._target / 10) - stock
        rx, ry = p.pose("Holder")[:2, 3]
        rot = p.vertical(0) @ p.rotation("y", -7)
        for i, key in enumerate(("SpareB", "SpareC", "SpareA")[:add]):
            x, y = p.pose(key)[:2, 3]
            p.move("R", (x, y, 92), rot=rot, gap=86, t=2.6 if i == 0 else 1.7, tag=f"choose {key}")
            p.move("R", (x, y, 14.6), rot=rot, t=1.12, linear=True, tag="lower hand")
            p.grip("R", 71, t=0.44, tag=f"pinch {key}")
            p.move("R", (x, y, 96), rot=rot, t=1.24, linear=True, tag=f"lift {key}")
            p.move("R", (rx, ry, 94), rot=rot, t=1.9, tag=f"over rack {i}")
            p.move("R", (rx, ry, 30 + 10 * (stock + i)), rot=rot, t=1.12, linear=True, tag="on stack")
            p.grip("R", 85, t=0.48, wait=0.16, tag=f"release {key}")
            p.move("R", (rx, ry, 94), rot=rot, t=1.0, linear=True, tag="let go")
        p.move("R", (-126, -97, 104), t=1.6, tag="clear")
        p.home("R", t=2.4)

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(b) for k, b in self._bodies.items()}
        holder = poses["Holder"]
        shift = corner_motion_mm(holder, self._start["Holder"], (110, 94, 74))
        if shift > limits.station_motion_mm:
            self._failure = "holder_moved"
        deck = np.linalg.inv(holder @ self._deck)
        stack = layers({k: deck @ poses[k] for k in self._disks}, limits)
        contacts = {k: c.read(limits.contact_n) for k, c in self._contacts.items()}
        for k in SPARES:
            if contacts[k].pinched and 1000*(poses[k][2, 3]-self._start[k][2, 3]) >= limits.lift_mm:
                self._lifted.add(k)

        # Track actual support pairs. A sleeping layer may keep its earlier support, but
        # never transfer that evidence to another neighbour or an unseated coaster.
        bearing = {}
        for k, lower in zip(stack, ("Holder", *stack)):
            force = contacts[k].support[self._supports[k].index(lower)]
            if contacts[k].released and (force @ holder[:3, 2] >= limits.support_n or self._bearing.get(k) == lower):
                bearing[k] = lower
        self._bearing = bearing
        unused = set(SPARES) - set(stack)
        flat = all(abs(poses[k][2, 3]-self._start[k][2, 3])*1000 <= limits.height_mm
                   and tilt_deg(poses[k]) <= limits.tilt_deg for k in unused)
        added = set(SPARES) - unused
        height = len(stack) * THICKNESS_MM
        ordered = stack[:len(self._stock)] == self._stock
        released = all(c.released for c in contacts.values())
        ready = ordered and added <= self._lifted and flat and released and abs(height-self._target) < limits.height_mm
        stable = self._release.update(placed=ready, contact=len(bearing) == len(stack))
        metrics = dict(original=len(self._stock), stacked=len(stack), lifted=len(self._lifted),
                       target_mm=self._target, height_mm=height, supported_layers=len(bearing), released=released,
                       original_at_bottom=ordered, unused_flat=flat, holder_motion_mm=shift, stable_seconds=stable)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
