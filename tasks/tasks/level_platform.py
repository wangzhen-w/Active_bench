"""Prop a hinged worktop with a load-bearing spacer of the right thickness."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.base import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.contacts import Contacts
from tasks.handling import WorkstationConfig, arrange, corner_motion_mm, tilt_deg
from tasks.instruments import pitch_deg

THICKNESS = {"Short": 16, "Medium": 26, "Tall": 36}


class Limits(Config):
    contact_n: PositiveFloat
    lift_mm: PositiveFloat
    load_n: PositiveFloat
    level_deg: float = Field(gt=0, lt=2.)
    height_mm: PositiveFloat
    station_motion_mm: PositiveFloat
    other_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class PlatformConfig(WorkstationConfig):
    assets = {"Bench": "tilting_bench", **{k: f"spacer_{h}" for k, h in THICKNESS.items()}}
    success: Limits


def layout(seed):
    clearance = sample_choice(seed, "platform.clearance", tuple(THICKNESS.values()))
    phase = sample_choice(seed, "platform.arrange", (0, 1, 2))
    return clearance, phase


def on_seat(relative, limits):
    offset = relative[:3, 3] * 1000
    span = np.abs(relative[:2, :2]) @ [38., 42.]
    inside = np.all(2*np.abs(offset[:2]) + span <= [56., 64.])
    return bool(inside and abs(offset[2]) <= limits.height_mm and tilt_deg(relative) <= 3.)


class Task(BaseTask):
    Config = PlatformConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        bench = self.objects["Bench"]
        clearance, phase = layout(seed)
        select_variant(bench, "Clearance", clearance)
        self._seat = local_frame(bench.GetChild("Frame"), "SeatCentre")
        report_contacts(bench.GetChild("Leaf"))
        for i, (key, height) in enumerate(THICKNESS.items()):
            target = tuple(THICKNESS)[(i+phase) % 3]
            arrange(self.objects[key], self.config.objects[target])
            report_contacts(self.objects[key])
            if height == clearance:
                self.item = key

    def reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._frame = bodies["/World/Bench/Frame"]
        self._start = body_pose(self._frame)
        self._top = bodies["/World/Bench/Leaf"]
        self._block = bodies["/World/" + self.item]
        self._z0 = body_pose(self._block)[2, 3]
        self._others = []
        for k, h in THICKNESS.items():
            if k != self.item:
                b = bodies["/World/" + k]
                self._others.append((b, body_pose(b), (38, 42, h)))
        self._hinge = Contacts(simulation, "/World/Bench/Leaf")
        self._pad = Contacts(simulation, "/World/" + self.item, "/World/Bench/Frame", "/World/Bench/Leaf")
        self._raised = self._picked = False
        self._release = StableRelease(simulation, self.config.success, self._frame, self._top, self._block)
        self._failure = None

    def evaluate(self):
        limits = self.config.success
        base, top, block = map(body_pose, (self._frame, self._top, self._block))
        shift = corner_motion_mm(base, self._start, (240, 126, 68))
        other = max(corner_motion_mm(body_pose(b), pose, size) for b, pose, size in self._others)
        if shift > limits.station_motion_mm:
            self._failure = "bench_moved"
        elif other > limits.other_motion_mm:
            self._failure = "other_spacer_moved"

        angle = pitch_deg(np.linalg.solve(base, top))
        tab = self._hinge.read(limits.contact_n)
        pad = self._pad.read(limits.contact_n)
        if tab.touched and angle < -1.:
            self._raised = True
        if pad.pinched and 1000*(block[2, 3]-self._z0) >= limits.lift_mm:
            self._picked = True
        seated = on_seat(np.linalg.solve(base @ self._seat, block), limits)
        released = tab.released and pad.released
        level = tilt_deg(top) <= limits.level_deg
        # The block must actually transfer weight between the leaf above and the pedestal below.
        load = min(float(pad.support[0, 2]), -float(pad.support[1, 2]))
        ready = self._picked and self._raised and released and level and seated
        stable = self._release.update(placed=ready, contact=load >= limits.load_n)
        metrics = dict(spacer=self.item, pitch_deg=angle, station_motion_mm=shift, other_motion_mm=other,
                       seated=seated, level=level, raised=self._raised, picked=self._picked, released=released,
                       supported=self._release.supported, stable_seconds=stable)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
