"""Learn a shuffleboard's running speed with a practice shot before aiming for the dot."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg

PUCK_RADIUS_MM = 20.


class GameLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    dot_clearance_mm: float = Field(gt=0, le=13)
    board_motion_mm: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: float = Field(gt=0, lt=45)
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class GameConfig(WorkstationConfig):
    assets = {"Board": "lane_shuffleboard", "Blue": "shuffle_puck/blue", "Red": "shuffle_puck/red"}
    success: GameLimits


def surface(seed):
    return f"Powder{sample_choice(seed, 'puck.surface', range(6))}"


def yaw(pose):
    return np.degrees(np.arctan2(pose[1, 0], pose[0, 0]))


class SlideShufflePuck(BaseTask):
    Config = GameConfig

    @staticmethod
    def layout_key(seed):
        # Require a distinct board position even when only the invisible powder changes.
        return LayoutKey("board", surface(seed), (sample_xy(seed, "puck.board", 11., 9.),))

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        board = self.objects["Board"]
        key = self.layout_key(seed)
        select_variant(board, "RunningSurface", key.variant)
        self._line = local_frame(board, "Line")
        self._button = local_frame(board, "Button")
        pivot = np.array(self.config.objects["Board"].position[:2])*1000.
        angle = sample_uniform(seed, "puck.direction", -2.8, 2.8)
        shift, = key.offsets_mm
        c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        for key, prim in self.objects.items():
            spec = self.config.objects[key]
            xy = np.array(spec.position[:2])*1000.-pivot
            x, y = np.array([[c, -s], [s, c]]) @ xy - xy + shift
            arrange(prim, spec, dx_mm=x, dy_mm=y, yaw_deg=angle)
            report_contacts(prim)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._board = bodies["/World/Board"]
        self._red = bodies["/World/Red"]
        self._blue = bodies["/World/Blue"]
        self._home = body_pose(self._board)
        self._contact = Contacts(simulation, "/World/Red", "/World/Board", "/World/Blue")
        self._other = Contacts(simulation, "/World/Blue")
        self._hands = Contacts(simulation, "/World/Board")
        self._release = StableRelease(simulation, self.config.success, self._red, self._board, self._blue)
        self._launched = self._crossed = self._foul = False
        self._board_shift = 0.

    def _evaluate(self):
        limits = self.config.success
        board = body_pose(self._board)
        puck = np.linalg.solve(board, body_pose(self._red))
        distance = float(1000.*np.linalg.norm(puck[:2, 3]-self._button[:2, 3]))
        gap = 1000.*float(puck[2, 3]-self._button[2, 3])
        tilt = tilt_deg(puck)
        self._board_shift = max(self._board_shift, corner_motion_mm(board, self._home, (524., 250., 34.)))
        contact = self._contact.read(limits.contact_n)
        # The front edge must cross the line under its own momentum. Picking up
        # the puck, pushing past the line or banking it off blue forfeits the shot.
        behind = 1000.*float(self._line[0, 3]-puck[0, 3]) > PUCK_RADIUS_MM
        self._launched |= bool(behind and contact.touched)
        self._crossed |= not behind
        self._foul |= bool(abs(gap) > limits.height_mm or tilt > limits.tilt_deg
                           or self._board_shift > limits.board_motion_mm
                           or (self._crossed and not contact.released)
                           or np.linalg.norm(contact.support[1]) >= limits.contact_n)
        released = (contact.released and self._other.read(limits.contact_n).released
                    and self._hands.read(limits.contact_n).released)
        placed = (self._launched and self._crossed and not self._foul and released
                  and distance <= limits.dot_clearance_mm)
        supported = contact.support[0] @ board[:3, 2] >= limits.support_n
        stable = self._release.update(placed=placed, contact=supported)
        metrics = dict(error_mm=distance, height_mm=gap, tilt_deg=tilt, board_motion_mm=self._board_shift,
                       launched=self._launched, crossed=self._crossed, foul=self._foul, released=released,
                       supported=self._release.supported, stable_seconds=stable)
        return Outcome(stable >= limits.stable_s, metrics)

    @staticmethod
    def _slide(p, side, name, axis, rot, speed):
        """Accelerate from rest, then hold speed over the final two control periods."""
        start = p.pose(name)[:3, 3]
        rot = rot @ p.vertical(-90. if side == "L" else 90.)
        tail = start - axis*27.8 + (0., 0., 17.5)
        p.move(side, tail+(0., 0., 74.), rot=rot, t=2.52, tag="reach "+name)
        p.move(side, tail, rot=rot, t=.96, linear=True, tag="line up "+name)
        stride = speed*p.dt
        ramp = 100. - 2.*stride
        n = max(2, round(2.*ramp/stride))
        approach = ramp*np.square(np.arange(1, n+1)/n)
        for mm in [*approach, 100.-stride, 100.]:
            q = p.chains[side].solve(tail + axis*mm, seed=p.current(side)[:6], rot=rot, continuous=True)
            p.step(**{side: np.r_[q, 0.]})
        p.mark("release "+name)
        released = p.pose(name)[:3, 3]
        for _ in range(17):
            previous = p.pose(name)[:3, 3]
            p.hold(.12)
            if np.linalg.norm(p.pose(name)[:3, 3]-previous) < .1:
                break
        p.hold(.28, "watch "+name)
        return released, p.pose(name)[:3, 3]

    def play_once(self, p):
        p.look("practice")
        board = p.pose("Board")
        axis = board[:3, 0]
        rot = p.rotation("z", yaw(board)) @ p.rotation("y", -30.)
        practice = 450.
        start, stop = self._slide(p, "L", "Blue", axis, rot, practice)
        run = (stop-start) @ axis
        p.look("score")
        p.home("L", t=2.24)
        goal = p.fixture("Board", self._button)[:3, 3]
        distance = (goal-p.pose("Red")[:3, 3]) @ axis - 100.
        # For equal runners and dry friction, glide distance scales with speed squared.
        speed = np.clip(practice*np.sqrt(distance/max(run, 1.)), 340., 890.)
        # The two wrists follow slightly different speed profiles under load.
        # A small continuous correction trims the overshoot of faster strokes.
        speed *= 1. - .000105*(speed-570.)
        # A faster push also sends the weight slightly across the lane.
        # Counter some of the lateral drift seen on blue. The two hands
        # start on opposite sides of the table, so a full correction oversteers.
        fast = float(np.clip((speed-700.)/60., 0., 1.))
        drift = np.degrees(np.arctan2((stop-start) @ board[:3, 1], run))
        aim = p.rotation("z", -.45*fast*drift)
        speed *= 1. - .012*fast
        self._slide(p, "R", "Red", aim @ axis, aim @ rot, speed)
        p.look("button")
        p.home("R", t=2.7)
        p.hold(.48, "check shot")
