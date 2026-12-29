"""Look over the back of a sideboard and trace the fan cord to the recessed power shelf."""

from collections import deque
from math import ceil

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform
from tasks.core.base_task import (BaseTask, Config, Outcome, StableRelease, body_pose, local_frame,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

SIDES = ("Left", "Right")
DEPTHS = (-10, -8, -5, -3, 3, 5, 8, 10)
OFFSETS = (-21, -7, 7, 21)
PLUG_SIZE = (60, 36, 71)
# Rear and front extents, width and height in local mm. The sofa's origin
# is at the back and the cabinet's is on the centreline of the near socket.
BOUNDS = {"Hub": (-82, 82, 88, 37), "Fan": (-56, 71, 222, 273), "Radio": (-72, 71, 222, 149),
          "Console": (-292, 177, 1840, 825), "Sofa": (0, 822, 1840, 900)}


def layout(seed):
    return (sample_choice(seed, "fan.side", SIDES), sample_choice(seed, "fan.plug", SIDES),
            sample_choice(seed, "fan.offset", DEPTHS), sample_choice(seed, "fan.width", OFFSETS))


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
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        self.side, near, dx, dy = layout(seed)
        station = self.objects["Station"]
        arrange(station, self.config.objects["Station"], dx_mm=dx, dy_mm=dy)
        # Move the sofa independently while retaining the rear service gap.
        shift = sample_uniform(seed, "fan.sofa", -35, 35)
        gap = sample_uniform(seed, "fan.gap", 20, 64)
        sofa = station.GetChild("Sofa")
        UsdGeom.XformCommonAPI(sofa).SetTranslate(Gf.Vec3d(.177+.001*gap, .001*shift, -.59))
        select_variant(station, "FanSide", self.side)
        select_variant(station, "NearLead", near)
        self.plug = self.side + "Plug"
        self.other = next(s for s in SIDES if s != self.side) + "Plug"
        self.socket = local_frame(station.GetChild("Hub"), "Socket"+str(int(self.side != near)))
        self.grip = local_frame(station.GetChild(self.plug), "GripCentre")
        self.tip = local_frame(station.GetChild(self.plug), "Tip")
        self._pins = np.stack([local_frame(station.GetChild(self.plug), f"Tip{i}") for i in range(2)])
        self._shelf = local_frame(station.GetChild("Console"), "Shelf")
        for name in (self.plug, self.other):
            report_contacts(station.GetChild(name))

    def _reset(self, simulation):
        path = "/World/Station/"
        bodies = simulation.scene.rigid_objects
        self._bodies = {name: bodies[path+name] for name in (*BOUNDS, self.plug, self.other)}
        self._start = {name: body_pose(body) for name, body in self._bodies.items()}
        self._footprints = {}
        for name, (lo, hi, width, height) in BOUNDS.items():
            centre = np.eye(4)
            centre[0, 3] = (lo+hi)/2000
            self._footprints[name] = (centre, self._start[name] @ centre, (hi-lo, width, height))
        self._target = Contacts(simulation, path+self.plug, path+"Console")
        self._radio = Contacts(simulation, path+self.other)
        self._out = False
        self._rest = StableRelease(simulation, self.config.success, *(self._bodies[k] for k in BOUNDS))
        dt = simulation.settings.dt * simulation.settings.decimation
        self._window = deque(maxlen=ceil(self.config.success.stable_s / dt) + 1)
        self._failure = None

    def play_once(self, p):
        """Identify the fan and trace just its lead over the back of the cabinet."""
        p.look("left appliance")
        if self.side == "Left":
            p.look("left cord")
            p.look("left sockets")
        else:
            p.look("right appliance")
            p.look("right cord")
            p.look("sockets")
        hand, sign = ("L", 1) if self.side == "Left" else ("R", -1)
        centre = p.fixture("Station/"+self.plug, self.grip)[:3, 3]
        # Reach around the nearer connector when grasping the far one.
        near = self.socket[0, 3] < 0
        yaw, tilt = (32, 10) if near else (48, 30)
        rot = p.vertical(-yaw*sign) @ p.rotation("y", -tilt)
        high = centre + (0, 0, 86)
        p.look("watch "+self.side.lower()+" hand")
        p.move(hand, high, rot=rot, gap=54, t=2.56, tag="over fan plug")
        p.move(hand, centre, rot=rot, linear=True, t=1.16, tag="align grip")
        p.grip(hand, 28, tag="grasp fan plug")
        p.move(hand, centre+(0, 0, 55), rot=rot, linear=True, t=1.2, tag="unplug fan")
        # Lower the exposed pins onto the shelf, clear of both sockets.
        # Let the loop around the far left lead open before lowering it.
        far_left = not near and hand == "L"
        # The near lead has less slack for a sideways move.
        lateral = 80 if near else 87
        beside = centre + ((18, 89, 55) if far_left else (8, lateral*sign, 55))
        carry = beside + (-5, 18, 0) if far_left else beside
        p.move(hand, carry, rot=rot, linear=True, t=1.64, tag="carry plug")
        # Tip the lead toward the shelf as the pins touch down. A plug
        # balanced upright on its two pins can roll onto the slack cord.
        # The two leads run around opposite sides of the strip. Leave
        # enough slack in each bend while lowering the plug by its cap.
        lean = (20 if hand == "L" else 16) if near else 32
        down = p.rotation("x", -lean*sign) @ rot
        p.move(hand, beside - (0, 0, 79 if near else 83), rot=down, linear=True, t=2.16, tag="set plug down")
        if far_left:
            # The far connector can roll as the slack lead settles. Move the
            # opening hand slightly with it to clear the lip on the pull cap.
            p.move(hand, beside + (3.75, 3.2, -81), rot=down, linear=True, gap=66, t=.56, wait=.44,
                   tag="release plug")
        else:
            p.grip(hand, 66, t=.56, wait=.44, tag="release plug")
        # Back away along the tilted grip. A straight lift can catch the
        # leaning cap with the inner finger after it has been released.
        clear = beside + (0, 36*sign, 0) if near else beside
        p.move(hand, clear, rot=rot, linear=True, t=1.12, tag="show empty socket")
        p.home(hand, t=2.56)

    def _evaluate(self):
        limits = self.config.success
        poses = {name: body_pose(body) for name, body in self._bodies.items()}
        plug = poses[self.plug]
        station = max(corner_motion_mm(poses[k] @ centre, start, size)
                      for k, (centre, start, size) in self._footprints.items())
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
        tips = np.linalg.inv(poses["Hub"]) @ plug @ self._pins
        height = float(tips[:, 2, 3].min()-self.socket[2, 3])*1000
        if target.pinched and height >= limits.clearance_mm:
            self._out = True
        # A loose connector on the cabinet top or on the sofa is not on the shelf.
        x, y = hub_from_tip[:2, 3]*1000
        clear = bool(abs(x) > 82+12 or abs(y) > 44+12)
        shelf = np.linalg.solve(poses["Console"] @ self._shelf, plug @ self.tip)
        u, v, z = shelf[:3, 3]*1000
        on_shelf = bool(-78 <= u <= 167 and abs(v) <= 907 and -1 <= z <= 44)
        # Cable impulses make instantaneous angular velocity noisy. Measure all
        # eight corners over the last dwell interval, including intermediate poses.
        placed = self._out and clear and on_shelf and target.released and radio.released
        elapsed = self._rest.update(placed=placed, contact=target.support[0, 2] >= limits.support_n)
        if elapsed == 0:
            self._window.clear()
        self._window.append(plug @ self.tip)
        drift = corner_motion_mm(np.asarray(self._window), self._window[0], PLUG_SIZE)
        stable = min(elapsed, limits.stable_s) if drift <= limits.plug_motion_mm else 0.
        metrics = dict(station_motion_mm=station, radio_plug_mm=other, lifted_clear=self._out, plug_drift_mm=drift,
                       tip_clear=clear, on_shelf=on_shelf, supported=self._rest.supported, stable_seconds=stable)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
