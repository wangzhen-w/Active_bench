"""Trace one of two loose power cords back from the far side of a curved workstation."""

from collections import deque
from math import ceil

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import (BaseTask, Config, Outcome, StableRelease, body_pose, local_frame,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

SIDES = ("Left", "Right")
PLUG_SIZE = (60, 36, 71)
SIZES = {"Hub": (164, 88, 37), "Fan": (112, 222, 273), "Radio": (143, 222, 149)}


def layout(seed):
    return (sample_choice(seed, "fan.side", SIDES), sample_choice(seed, "fan.plug", SIDES),
            sample_choice(seed, "fan.offset", (-3, 12)))


class CordLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    clearance_mm: PositiveFloat
    radio_plug_mm: PositiveFloat
    plug_motion_mm: PositiveFloat
    station_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class SupplyConfig(WorkstationConfig):
    assets = {"Station": "twin_supply"}
    success: CordLimits


class UnplugFan(BaseTask):
    Config = SupplyConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.side, near, dx = layout(seed)
        station = self.objects["Station"]
        arrange(station, self.config.objects["Station"], dx_mm=dx)
        select_variant(station, "FanSide", self.side)
        select_variant(station, "NearLead", near)
        self.plug = self.side + "Plug"
        self.other = next(s for s in SIDES if s != self.side) + "Plug"
        self.socket = local_frame(station.GetChild("Hub"), "Socket"+str(int(self.side != near)))
        self.grip = local_frame(station.GetChild(self.plug), "GripCentre")
        self.tip = local_frame(station.GetChild(self.plug), "Tip")
        for name in (self.plug, self.other):
            report_contacts(station.GetChild(name))

    def _reset(self, simulation):
        path = "/World/Station/"
        bodies = simulation.scene.rigid_objects
        self._bodies = {name: bodies[path+name] for name in (*SIZES, self.plug, self.other)}
        self._start = {name: body_pose(body) for name, body in self._bodies.items()}
        self._target = Contacts(simulation, path+self.plug, "/World/Table/tabletop")
        self._radio = Contacts(simulation, path+self.other)
        self._out = False
        self._rest = StableRelease(simulation, self.config.success, *(self._bodies[k] for k in SIZES))
        dt = simulation.settings.dt * simulation.settings.decimation
        self._window = deque(maxlen=ceil(self.config.success.stable_s / dt) + 1)
        self._failure = None

    def play_once(self, p):
        """Check the appliances and follow the leads back to their two round plugs."""
        p.look("left appliance")
        p.look("left cord")
        p.look("right appliance")
        p.look("right cord")
        hand, sign = ("L", 1) if self.side == "Left" else ("R", -1)
        centre = p.fixture("Station/"+self.plug, self.grip)[:3, 3]
        # Reach around the nearer connector when grasping the far one.
        near = self.socket[0, 3] < 0
        yaw, tilt = (38, 46) if near else (58, 48)
        rot = p.vertical(-yaw*sign) @ p.rotation("y", -tilt)
        high = np.array([centre[0], centre[1], 156.])
        p.move(hand, high, rot=rot, gap=54, t=2.56, tag="over fan plug")
        p.move(hand, centre, rot=rot, linear=True, t=1.16, tag="align grip")
        p.grip(hand, 28, tag="grasp fan plug")
        p.move(hand, centre+(0, 0, 55), rot=rot, linear=True, t=1.2, tag="unplug fan")
        # Set the plug down between the bends of the free lead.
        beside = centre + (26 if near else -26, 107*sign, 55)
        p.move(hand, beside, rot=rot, linear=True, t=1.64, tag="carry plug")
        p.move(hand, (beside[0], beside[1], 59), rot=rot, linear=True, t=1.32, tag="set plug down")
        p.grip(hand, 55, wait=.36, tag="release plug")
        p.move(hand, beside, rot=rot, linear=True, t=1.12, tag="show empty socket")
        p.home(hand, t=2.56)

    def _evaluate(self):
        limits = self.config.success
        poses = {name: body_pose(body) for name, body in self._bodies.items()}
        plug = poses[self.plug]
        station = max(corner_motion_mm(poses[k], self._start[k], size) for k, size in SIZES.items())
        # A moving hub can pull the socket off the untouched radio plug.
        initial = self._start[self.other] @ self.tip
        radio_tip = poses[self.other] @ self.tip
        seated = poses["Hub"] @ np.linalg.solve(self._start["Hub"], initial)
        other = max(corner_motion_mm(radio_tip, reference, PLUG_SIZE) for reference in (initial, seated))
        if station > limits.station_motion_mm:
            self._failure = "station_moved"
        elif other > limits.radio_plug_mm:
            self._failure = "radio_disconnected"

        target = self._target.read(limits.contact_n)
        radio = self._radio.read(limits.contact_n)
        hub_from_tip = np.linalg.solve(poses["Hub"], plug @ self.tip)
        height = float(hub_from_tip[2, 3]-self.socket[2, 3])*1000
        if target.pinched and height >= limits.clearance_mm:
            self._out = True
        # The unplugged connector must be on the counter, outside the hub footprint.
        x, y = hub_from_tip[:2, 3]*1000
        clear = bool(abs(x) > 82+9 or abs(y) > 44+9)
        # Cable impulses make instantaneous angular velocity noisy. Measure all
        # eight corners over the last dwell interval, including intermediate poses.
        placed = self._out and clear and target.released and radio.released
        elapsed = self._rest.update(placed=placed, contact=target.support[0, 2] >= limits.support_n)
        if elapsed == 0:
            self._window.clear()
        self._window.append(plug @ self.tip)
        drift = corner_motion_mm(np.asarray(self._window), self._window[0], PLUG_SIZE)
        stable = min(elapsed, limits.stable_s) if drift <= limits.plug_motion_mm else 0.
        metrics = dict(station_motion_mm=station, radio_plug_mm=other, lifted_clear=self._out, plug_drift_mm=drift,
                       tip_clear=clear, supported=self._rest.supported, stable_seconds=stable)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
