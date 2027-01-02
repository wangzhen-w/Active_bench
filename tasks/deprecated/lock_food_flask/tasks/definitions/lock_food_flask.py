"""Seat the tabs of a lunch flask lid and turn them under the hidden lip."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


class Limits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    flask_mm: PositiveFloat
    stable_s: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat


class FlaskConfig(WorkstationConfig):
    assets = {"Flask": "lunch_flask", "Lid": "flask_lid"}
    success: Limits


def layout(seed):
    return LayoutKey("rim", sample_choice(seed, "collar.index", (16, 29, 47, 58, 74)),
                     (sample_xy(seed, "flask", 10., 14.),))


def engagement(relative, index):
    # The four arms are interchangeable. Each lug spans 8 degrees and the
    # entrance spans 28. At 18 degrees past entry the full lug is behind the lip.
    angle = np.degrees(np.arctan2(relative[1, 0], relative[0, 0]))
    turn = float((index - angle + 45.) % 90. - 45.)
    x, y, z = 1000.*relative[:3, 3]
    seated = bool(abs(z) < .8 and np.hypot(x, y) < 2. and tilt_deg(relative) < 1.8)
    return seated, float(z), turn


class LockFoodFlask(BaseTask):
    Config = FlaskConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        key = layout(seed)
        self._index = key.variant
        select_variant(self.objects["Flask"], "Index", self._index)
        self._rim = local_frame(self.objects["Flask"], "Rim")
        (x, y), = key.offsets_mm
        for name, prim in self.objects.items():
            arrange(prim, self.config.objects[name], dx_mm=x, dy_mm=y)
            report_contacts(prim)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._flask = bodies["/World/Flask"]
        self._lid = bodies["/World/Lid"]
        self._start = body_pose(self._flask)
        self._contacts = Contacts(simulation, "/World/Lid", "/World/Flask")
        self._grip = Contacts(simulation, "/World/Flask")
        self._release = StableRelease(simulation, self.config.success, self._lid, self._flask)
        self._entered = False
        self._failure = None

    def _evaluate(self):
        limits = self.config.success
        flask = body_pose(self._flask)
        relative = np.linalg.solve(flask @ self._rim, body_pose(self._lid))
        seated, gap, turn = engagement(relative, self._index)
        if corner_motion_mm(flask, self._start, (122., 122., 116.)) > limits.flask_mm:
            self._failure = "flask_displaced"
        if gap > 7.:
            self._entered = False
        elif seated and abs(turn) < 10.5:
            self._entered = True
        locked = self._entered and seated and 21. < turn < 30.
        contacts = self._contacts.read(limits.contact_n)
        released = contacts.released and self._grip.read(limits.contact_n).released
        stable = self._release.update(placed=locked and released,
                                      contact=contacts.support[0] @ flask[:3, 2] > limits.support_n)
        metrics = dict(gap_mm=gap, seated=seated, turn_deg=turn, locked=locked, released=released,
                       supported=self._release.supported, stable_seconds=stable)
        return Outcome(not self._failure and stable >= limits.stable_s, metrics, self._failure)

    def play_once(self, p):
        """Try small reverse turns, open the fingers, and look for a drop before tightening."""
        rot = p.rotation("z", -18.) @ p.rotation("y", -34.) @ p.vertical(0)
        centre = p.pose("Lid")[:3, 3]
        p.look("top of flask")
        p.move("R", centre+[0., 0., 76.], rot=rot, gap=62., t=2.52, tag="reach lid")
        p.look("watch rim")
        p.move("R", centre+[0., 0., 38.], rot=rot, t=.96, linear=True, tag="over knob")
        for i in range(1, 6):
            p.grip("R", 38.8, t=.36, wait=.12, tag="grip knob")
            orientation = p.rotation("z", i*15.) @ rot
            p.move("R", centre+[0., 0., 38.5], rot=orientation, linear=True, t=.68, tag="ease back")
            p.grip("R", 61., t=.28, wait=.36, tag=f"try lid {i}")
            if centre[2] - p.pose("Lid")[2, 3] > 9.:
                break
        else:
            raise RuntimeError("Lid did not settle into the neck")
        p.hold(.44, "lid dropped")
        p.look("turn to lock")
        knob = p.pose("Lid")[:3, 3] + [0., 0., 38.]
        p.move("R", knob, rot=orientation, t=.52, linear=True, tag="follow lid")
        p.grip("R", 41.5, tag="hold knob")
        # The lid can turn a little under its own weight while it falls.
        # Line the stripe up relative to the last test angle, compensating
        # for that drift and centring the lid over the rim.
        stop = p.fixture("Flask", self._rim)
        stop[:3, :3] = stop[:3, :3] @ p.rotation("z", 15.*i - 25.)
        p.guide("R", "Lid", stop, [0., 0., .25], 1.32, "close")
        end = p.chains["R"].fk(p.current("R")[:6])[:3, :3]
        p.grip("R", 62., wait=.32, tag="release lid")
        p.move("R", knob+[0., 0., 55.], rot=end, t=1.16, linear=True, tag="clear lid")
        p.home("R", t=2.76)
        p.hold(.52, "locked")
