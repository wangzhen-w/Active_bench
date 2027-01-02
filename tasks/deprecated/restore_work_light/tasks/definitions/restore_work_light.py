"""Restore a battery work light using one of three opaque ceramic fuses."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, in_rack

FUSES = ("First", "Second", "Third")
DEVICES = ("Tester", "Lamp")
FIXTURES = {"Tester": (146, 94, 28), "Lamp": (172, 139, 196), "Rack": (85, 194, 43)}


class Limits(Config):
    contact_n: PositiveFloat
    terminal_n: PositiveFloat
    support_n: PositiveFloat
    lift_mm: PositiveFloat
    fixture_mm: PositiveFloat
    stable_s: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat


class ServiceConfig(WorkstationConfig):
    assets = {"Rack": "fuse_tray", "Tester": "fuse_checker", "Lamp": "battery_work_light",
              **dict.fromkeys(FUSES, "ceramic_fuse")}
    success: Limits


def layout(seed):
    offsets = tuple(sample_xy(seed, key, x, y) for key, x, y in (
        ("parts", 15., 10.), ("checker", 12., 7.), ("work_light", 10., 9.)))
    return LayoutKey("continuity", sample_choice(seed, "fuse.link", range(3)), offsets)


def seated(relative):
    """Both end caps have to lie across the two contacts. Axial rotation is free."""
    x, y, z = abs(relative[:3, 3])*1000.
    return bool(x < 2.4 and y < 1.6 and z < 1.35 and abs(relative[0, 0]) > .996)


def closed(pads_mm):
    """Test the two conductive faces separately. Plastic stops cannot carry current."""
    valid = {int(x > 0) for x, y, z in pads_mm if 16.6 < abs(x) < 24.9 and abs(y) < 8 and -9.3 < z < -2.}
    return len(valid) == 2


class RestoreWorkLight(BaseTask):
    Config = ServiceConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        key = layout(seed)
        self._intact = FUSES[key.variant]
        for names, (x, y) in zip((("Rack", *FUSES), ("Tester",), ("Lamp",)), key.offsets_mm, strict=True):
            for name in names:
                arrange(self.objects[name], self.config.objects[name], dx_mm=x, dy_mm=y)
                report_contacts(self.objects[name])
        self._seats = {k: local_frame(self.objects[k], "Seat") for k in DEVICES}
        self._slots = np.stack([local_frame(self.objects["Rack"], f"Seat{i}") for i in range(len(FUSES))])
        self._lights = {k: self.objects[k].GetChild("Light").GetAttribute("inputs:intensity") for k in DEVICES}
        self._ratings = {k: light.Get() for k, light in self._lights.items()}
        for light in self._lights.values():
            light.Set(0.)

    def _reset(self, simulation):
        self._body = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        self._contacts = {k: Contacts(simulation, "/World/"+k, "/World/Lamp", "/World/Rack")
                          for k in FUSES}
        for k in FIXTURES:
            self._contacts[k] = Contacts(simulation, "/World/"+k)
        self._caps = simulation.context.physics_sim_view.create_rigid_contact_view(
            "/World/"+self._intact, filter_patterns=["/World/"+k for k in DEVICES], max_contact_data_count=64)
        self._dt = simulation.settings.dt
        self._start = {k: body_pose(b) for k, b in self._body.items()}
        self._lit = dict.fromkeys(DEVICES, False)
        self._lifted = False
        self._failure = None
        self._release = StableRelease(simulation, self.config.success, *self._body.values())

    def _update_circuits(self, poses, limits):
        force, points, _, _, counts, starts = self._caps.get_contact_data(dt=self._dt)
        for index, key in enumerate(DEVICES):
            frame = poses[key] @ self._seats[key]
            on = False
            if seated(np.linalg.solve(frame, poses[self._intact])):
                # Sleeping bodies can cease to report their small reaction forces.
                # Preserve a verified circuit only while both caps remain seated.
                n, first = int(counts[0, index]), int(starts[0, index])
                sites = [1000.*((points[i].cpu().numpy()-frame[:3, 3]) @ frame[:3, :3])
                         for i in range(first, first+n) if abs(float(force[i, 0])) >= limits.terminal_n]
                on = closed(sites) or (self._lit[key] and not n)
            if self._lit[key] != on:
                self._lights[key].Set(self._ratings[key] if on else 0.)
                self._lit[key] = on

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(v) for k, v in self._body.items()}
        self._update_circuits(poses, limits)
        if any(corner_motion_mm(poses[k], self._start[k], dims) > limits.fixture_mm for k, dims in FIXTURES.items()):
            self._failure = "station_displaced"
        touches = {k: view.read(limits.contact_n) for k, view in self._contacts.items()}
        wire = touches[self._intact]
        if wire.pinched and 1000*(poses[self._intact][2, 3]-self._start[self._intact][2, 3]) > limits.lift_mm:
            self._lifted = True
        remaining = {k: poses[k] for k in FUSES if k != self._intact}
        spares = in_rack(poses["Rack"], self._slots, remaining, lambda _, relative: seated(relative))
        released = all(t.released for t in touches.values())
        powered = self._lit["Lamp"]
        stable = self._release.update(placed=powered and self._lifted and spares and released,
                                      contact=wire.support[0] @ poses["Lamp"][:3, 2] > limits.support_n)
        metrics = dict(lamp_on=powered, pilot_on=self._lit["Tester"], lifted=self._lifted, released=released,
                       spares_stored=spares, supported=self._release.supported, stable_seconds=stable)
        return Outcome(not self._failure and stable >= limits.stable_s, metrics, self._failure)

    def play_once(self, p):
        """Try each fuse on the checker and act on the lamp seen while the fuse rests in the jaws."""
        rot = p.rotation("y", -32.) @ p.vertical(0)
        station = p.fixture("Tester", self._seats["Tester"])
        lamp = p.fixture("Lamp", self._seats["Lamp"])
        p.look("spare fuses")

        def carry(name, frame, t, tag):
            p.guide("L", name, frame, [0., 0., 75.], t, "over "+tag)
            p.guide("L", name, frame, [0., 0., 1.], .9, "place "+tag)
            p.grip("L", 32., t=.32, wait=.24, tag="release "+tag)

        def lift(name, frame):
            p.move("L", frame[:3, 3]+[0., 0., 82.], rot=rot, linear=True, t=.96, tag="clear "+name)

        for i, name in enumerate(FUSES):
            start = p.pose(name)
            if i == 0:
                p.pick("L", name, [0., 0., 0.], rot, 33., 10.6, 123., lift_view="watch pilot")
            else:
                p.move("L", start[:3, 3]+[0., 0., 82.], rot=rot, linear=True, t=.8, tag="next fuse")
                p.move("L", start[:3, 3], rot=rot, linear=True, t=.96, tag="reach "+name)
                p.grip("L", 10.6, tag="pinch "+name)
                lift(name, start)
            carry(name, station, 1.96, "checker")
            # Leave the fuse resting on both terminals and clear the view of the contacts.
            p.move("L", station[:3, 3]+[0., 0., 65.], rot=rot, linear=True, t=.76, tag="clear tester")
            p.hold(.48, "read "+name)
            good = self._lights["Tester"].Get() > 0
            p.move("L", p.pose(name)[:3, 3], rot=rot, linear=True, t=.76, tag="reach tested fuse")
            p.grip("L", 10.6, tag="grasp tested fuse")
            if good:
                p.look("open holder")
            lift("tester", station)
            if good:
                carry(name, lamp, 1.76, "lamp")
                lift("lamp", lamp)
                p.home("L", t=2.72)
                p.look("check beam")
                p.hold(.56, "work light on")
                return
            carry(name, start, 1.96, "rack")
            lift("rack", start)
        raise RuntimeError("None of the three cartridges lit the continuity lamp")
