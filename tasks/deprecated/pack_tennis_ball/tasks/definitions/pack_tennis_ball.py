"""Save the lively practice ball for the next game."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

BALLS = ("BallA", "BallB")
TUBE = "Tube"
RADIUS = 33.
# At floor level the tube has four vents. Each inner rib runs from 30 to
# 45 degrees, reflected around the diagonals and the two coordinate axes.
_ANGLES = np.deg2rad([30., 45.])
_RIB_START, _RIB_END = 38.3 * np.column_stack((np.cos(_ANGLES), np.sin(_ANGLES)))
_EDGE = _RIB_END - _RIB_START


def clears_ribs(x, y):
    """Fold the centre into one octant and find the nearest point on the rib."""
    centre = sorted((abs(x), abs(y)), reverse=True)
    delta = centre - _RIB_START
    t = np.clip(delta @ _EDGE / (_EDGE @ _EDGE), 0., 1.)
    return centre[0] < 38.3 and np.linalg.norm(delta - t * _EDGE) >= RADIUS - .05


class TennisLimits(Config):
    contact_n: PositiveFloat
    lift_mm: PositiveFloat
    support_n: PositiveFloat
    station_motion_mm: PositiveFloat
    height_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class TennisConfig(WorkstationConfig):
    assets = dict.fromkeys(BALLS, "tennis_ball") | {TUBE: "tennis_tube"}
    success: TennisLimits


class PackTennisBall(BaseTask):
    Config = TennisConfig

    @staticmethod
    def layout_key(seed):
        offsets = tuple(sample_xy(seed, "tennis."+name, 10, 9) for name in (*BALLS, TUBE))
        return LayoutKey(setting=None, variant=sample_choice(seed, "tennis.fresh", BALLS), offsets_mm=offsets)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        self._good = layout.variant
        self._dead, = (name for name in BALLS if name != self._good)
        for name, (x, y) in zip((*BALLS, TUBE), layout.offsets_mm, strict=True):
            turn = 180. if name in BALLS else 10.
            arrange(self.objects[name], self.config.objects[name], dx_mm=x, dy_mm=y,
                    yaw_deg=sample_uniform(seed, "tennis.yaw."+name, -turn, turn))
            report_contacts(self.objects[name])
        # Identical felt, size, inertia and grip. Only rebound differs.
        for name, lo, hi in ((self._good, .735, .765), (self._dead, .27, .39)):
            felt = self.objects[name].GetChild("Looks").GetChild("Felt")
            felt.GetAttribute("physics:restitution").Set(sample_uniform(seed, "tennis.spring."+name, lo, hi))
        self._seat = local_frame(self.objects[TUBE], "FloorCentre")
        self._mouth = local_frame(self.objects[TUBE], "Mouth")

    def _reset(self, simulation):
        self._bodies = {name: simulation.scene.rigid_objects["/World/"+name] for name in (*BALLS, TUBE)}
        self._contacts = {k: Contacts(simulation, "/World/"+k, "/World/Tube", "/World/Table/tabletop")
                          for k in BALLS}
        self._contacts[TUBE] = Contacts(simulation, "/World/Tube", "/World/Table/tabletop")
        self._start = {k: body_pose(body) for k, body in self._bodies.items()}
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._lifted = self._table = self._base = False
        self._failure = None

    def _evaluate(self):
        limits = self.config.success
        good, dead, tube = (body_pose(self._bodies[k]) for k in (self._good, self._dead, TUBE))
        contacts = {k: view.read(limits.contact_n) for k, view in self._contacts.items()}
        released = all(view.released for view in contacts.values())
        drift = corner_motion_mm(tube, self._start[TUBE], (84., 84., 147.))
        if drift > limits.station_motion_mm:
            self._failure = "tube_moved"
        if min(good[2, 3], dead[2, 3]) < self._start[TUBE][2, 3]-.01:
            self._failure = "ball_lost"
        lift = 1000*(good[2, 3]-self._start[self._good][2, 3])
        if contacts[self._good].pinched and lift >= limits.lift_mm:
            self._lifted = True
        x, y, z = 1000*np.linalg.solve(tube @ self._seat, good)[:3, 3]
        radius = float(np.hypot(x, y))
        inside = bool(abs(z-RADIUS) <= limits.height_mm and clears_ribs(x, y))
        other_z = 1000*(dead[2, 3]-self._start[self._dead][2, 3])
        c = contacts[self._dead]
        self._table = bool(c.released and abs(other_z) < limits.height_mm
                           and (self._table or c.support[1, 2] > limits.support_n))
        self._base = bool(abs(1000*(tube[2, 3]-self._start[TUBE][2, 3])) < limits.height_mm
                          and (self._base or contacts[TUBE].support[0, 2] > limits.support_n))
        support = float(contacts[self._good].support[0] @ tube[:3, 2])
        ready = self._lifted and inside and released and self._table and self._base
        rest = self._rest.update(placed=ready, contact=support > limits.support_n)
        return Outcome(self._failure is None and rest >= limits.stable_s,
                       dict(lifted=self._lifted, packed=inside, radial_mm=radius, height_mm=float(z),
                            supported=self._rest.supported, other_on_table=self._table, tube_supported=self._base,
                            released=released, tube_motion_mm=drift, stable_seconds=rest), self._failure)

    def play_once(self, p):
        """Lift, release and watch the first rise after landing. Reacquire the ball where it stopped."""
        p.look("watch bounce")
        wrist = p.rotation("y", -22.) @ p.vertical(0.)

        def pick(name, label, prepare):
            x, y, z = p.pose(name)[:3, 3]
            p.move("R", (x, y, 110.), gap=84., rot=wrist, t=prepare, tag="above "+label)
            p.move("R", (x, y, z), rot=wrist, t=.88, linear=True, wait=.2, tag="reach "+label)
            p.grip("R", 62., t=.36, wait=.2, tag="pick "+label)
            p.move("R", (x, y, 202.), rot=wrist, t=1.24, linear=True, wait=.32, tag="lift "+label)

        for i, name in enumerate(BALLS):
            settled = p.pose(name)[2, 3]
            pick(name, f"trial {i}", 2.52 if not i else 1.2)
            height = p.pose(name)[2, 3]
            p.grip("R", 76., t=.20, wait=0., tag=f"drop {i}")
            previous, rebound = p.pose(name)[2, 3], 0.
            for step in range(32):
                p.step()
                z = p.pose(name)[2, 3]
                if z > previous:
                    rebound = max(rebound, z-settled)
                previous = z
                if step == 4:
                    p.mark(f"rebound {i}")
            p.mark(f"read bounce {i}")
            if rebound > .3*(height-settled):
                break
        else:
            raise RuntimeError("Neither practice ball rebounded cleanly")

        p.look("find tube")
        pick(name, "keeper", .92)
        mouth = p.fixture(TUBE, self._mouth)[:3, 3]
        p.move("R", (*mouth[:2], 202.), rot=wrist, t=1.88, linear=True, wait=.32, tag="over tube")
        correction = mouth+(0, 0, 39.)-p.pose(name)[:3, 3]
        target = p.chains["R"].fk(p.current("R")[:6])[:3, 3]+correction
        p.move("R", target, rot=wrist, t=.56, wait=.28, linear=True, tag="at mouth")
        p.grip("R", 84., t=.28, wait=1.4, tag="pack ball")
        p.move("R", (*mouth[:2], 218.), rot=wrist, t=.56, linear=True, tag="clear tube")
        p.home("R", t=2.32)
