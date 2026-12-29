"""Stabilise a rocking tabletop billiard game with one loose furniture wedge."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import (
    BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant,
)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


FEET = ("FrontLeft", "FrontRight", "BackLeft", "BackRight")


def layout(seed):
    end = sample_choice(seed, "shelf.end", (-1, 1))
    side = sample_choice(seed, "shelf.side", (-1, 1))
    height = sample_choice(seed, "shelf.gap", (5, 8))
    ball_y = sample_choice(seed, "carom.ball", (-28, 28))
    foot = ("Front" if end < 0 else "Back") + ("Left" if side > 0 else "Right")
    return foot+str(height), ball_y


def placement(seed):
    dx, dy = sample_xy(seed, "shelf.position", 12, 12)
    wx, wy = sample_xy(seed, "wedge.position", 9, 22)
    return dx, dy, wx, wy, sample_uniform(seed, "wedge.yaw", -4, 4)


class BilliardsLimits(Config):
    contact_n: PositiveFloat
    play_mm: PositiveFloat
    tilt_deg: PositiveFloat
    rest_drift_mm: PositiveFloat
    table_shift_mm: PositiveFloat
    stable_s: PositiveFloat


class BilliardsConfig(WorkstationConfig):
    assets = {"Game": "carom_table", "Wedge": "furniture_wedge", "Ball": "carom_ball"}
    success: BilliardsLimits


def foot_clearance(points, wedge):
    """Vertical free play in mm at each sole against the desk and the actual inclined plane.

    A three-point resting pose can be perfectly level. Evaluate both possible rocking
    diagonals by measuring how far every foot could drop before finding support.
    """
    local = (points - wedge[:3, 3]) @ wedge[:3, :3]
    x, y, z = local.transpose(2, 0, 1)
    on_taper = (x >= 10) & (x <= 101) & (abs(y) <= 14)
    taper = np.where(on_taper, z - 1 - (101-x)/5, np.inf).min(axis=1)
    desk = points[:, :, 2].min(axis=1)
    return np.minimum(desk, taper), taper


def desk_pose(pose):
    mm = pose.copy()
    mm[:3, 3] *= 1000
    mm[2, 3] -= 765
    return mm


class LevelPoolTable(BaseTask):
    Config = BilliardsConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        variant, ball_y = layout(seed)
        game = self.objects["Game"]
        select_variant(game, "Feet", variant)
        dx, dy, wx, wy, yaw = placement(seed)
        for name in ("Game", "Ball"):
            offset = ball_y if name == "Ball" else 0.
            arrange(self.objects[name], self.config.objects[name], dx_mm=dx, dy_mm=dy+offset)
        arrange(self.objects["Wedge"], self.config.objects["Wedge"], dx_mm=wx, dy_mm=wy, yaw_deg=yaw)
        self._centres = 1000 * np.array([
            (local_frame(game, name) @ local_frame(game, name+"Axis"))[:3, 3] for name in FEET
        ])
        # The flat rubber soles have a 10 mm radius. Sample the circular rim as
        # well as the interior for pads that overlap only part of the wedge.
        angle = 2*np.pi*np.arange(64)/64
        rim = np.stack([np.cos(angle), np.sin(angle), np.zeros_like(angle)], axis=1)
        self._soles = self._centres[:, None] + np.vstack([np.zeros(3), 5*rim, 10*rim])
        for obj in self.objects.values():
            report_contacts(obj)

    def _reset(self, simulation):
        self._bodies = {name: simulation.scene.rigid_objects["/World/"+name] for name in self.objects}
        self._start = body_pose(self._bodies["Game"])
        self._bed = Contacts(simulation, "/World/Game", "/World/Table/tabletop")
        self._shim = Contacts(simulation, "/World/Wedge", "/World/Table/tabletop", "/World/Game")
        self._ball = Contacts(simulation, "/World/Ball", "/World/Game")
        self._rest = StableRelease(simulation, self.config.success)
        self._rest_poses = None
        self._used = self._seated = self._on_bed = False

    def _pads(self, game):
        return self._soles @ game[:3, :3].T + game[:3, 3]

    def play_once(self, p):
        """Rock the loose diagonal and check the tilt indicated by the rolling ball."""
        p.look("front feet")
        game = p.pose("Game")
        raised = int(self._pads(game)[:2, :, 2].min(axis=1).argmax())
        hand = ("L", "R")[raised]
        # The score rail biases the bed towards the far side. If the
        # ball has rolled to that cushion, it is the far end that is low.
        ball = np.linalg.solve(p.pose("Game"), p.pose("Ball"))[:3, 3]
        rear = bool(ball[0] > 30.)
        index = 3-raised if rear else raised
        side = ("L", "R")[index % 2]
        sign = 1 if side == "L" else -1
        p.look("watch " + hand)
        x, y, _ = self._centres[raised]
        game = p.pose("Game")
        # Use the two closed fingertips together, approaching from outside
        # the rail so the wrist clears the raised cushion.
        toward = 1 if hand == "L" else -1
        press = p.rotation("x", -40*toward) @ p.vertical(-90*toward)
        corner = game[:3, :3] @ (x-2, y+10*toward, 114) + game[:3, 3]
        above = corner + [0, 0, 26]
        p.move(hand, above, rot=press, gap=0, t=2.6, tag="above rail")
        p.look("level " + hand)
        gap = self._pads(p.pose("Game"))[raised, :, 2].min()
        # A few millimetres of the commanded stroke go into wrist compliance.
        # Even with a 5 mm gap, let the ball start rolling.
        down = np.array([*corner[:2], 125.0 if rear else corner[2]+12.-max(7., gap)])
        p.move(hand, down, rot=press, t=1.04, linear=True, wait=.84, tag="rock")
        if rear:
            # Compensate for a compliant loaded wrist before gauging the gap.
            settle = self._pads(p.pose("Game"))[raised, :, 2].min()
            if settle > .05:
                p.move(hand, down-[0, 0, settle+.75], rot=press, t=.52, linear=True, wait=.56, tag="hold level")
        else:
            p.move(hand, above, rot=press, t=.76, linear=True, wait=.64, tag="unload")
            p.home(hand, t=2.24)

        p.look("pick up " + side)
        rot = p.rotation("y", -34) @ p.vertical(0)
        grip = p.pose("Wedge")[:3, :3] @ rot
        p.pick(side, "Wedge", (1.5, 0, 15), grip, 42, 26.1, 48)
        goal = np.eye(4)
        if rear:
            # Keep pressure on the high front corner with the other hand.
            # Bring the wedge around the outside of the stand.
            goal[:3, 3] = (-245, sign*80, 32)
            p.guide(side, "Wedge", goal, (0, 0, 0), .92, "clear post")
            goal[:3, 3] = (-279, sign*124, 32)
            p.guide(side, "Wedge", goal, (0, 0, 0), .84, "clear front")
            goal[:3, 3] = (-279, sign*280, 32)
            p.guide(side, "Wedge", goal, (0, 0, 0), 1.64, "round corner")
            goal[:3, :3] = p.rotation("z", -90*sign)
        game = p.pose("Game")
        foot = game[:3, :3] @ self._centres[index] + game[:3, 3]
        axis = goal[:3, 0]
        goal[:3, 3] = foot - 129*axis
        goal[2, 3] = 20.
        # Follow the wedge around the edge before the rail hides its tip.
        p.look("insert " + side)
        p.guide(side, "Wedge", goal, (0, 0, 0), 2.6 if rear else 1.8, "line up")
        goal[2, 3] = .08
        p.guide(side, "Wedge", goal, (0, 0, 0), .84, "on desk")
        p.hold(.44, "check gap")
        # The first point on the sole that meets the 1:5 taper determines
        # the insertion depth. Account for the extra settling under the
        # far rail when the rear foot is released.
        rim = self._pads(p.pose("Game"))[index]
        stroke = np.min((rim-goal[:3, 3]) @ axis - 101 + 5*(rim[:, 2]-1))
        goal[:3, 3] += (stroke + (-.05 if rear else .3))*axis
        p.guide(side, "Wedge", goal, (0, 0, 0), 2., "seat wedge")
        p.grip(side, 43, t=.48, wait=.32, tag="release wedge")
        finish = p.tcp(side)[:3, 3] - 22*axis + [0, 0, 50]
        p.move(side, finish, rot=goal[:3, :3] @ rot, t=.96, linear=True, tag="clear")
        p.home(side, t=2.44)
        p.look("check " + side)
        if rear:
            p.move(hand, above, rot=press, t=.76, linear=True, wait=.64, tag="unload")
            p.home(hand, t=2.24)
        p.hold(1.12, "verify support")

    def _evaluate(self):
        limit = self.config.success
        game, wedge, ball = (body_pose(self._bodies[name]) for name in ("Game", "Wedge", "Ball"))
        tilt = tilt_deg(game)
        drift = corner_motion_mm(game, self._start, (186, 396, 114))
        gaps, taper = foot_clearance(self._pads(desk_pose(game)), desk_pose(wedge))
        play = float(np.max(abs(gaps)))
        under_pad = bool(np.any(abs(taper) <= limit.play_mm))
        bed = self._bed.read(limit.contact_n)
        shim = self._shim.read(limit.contact_n)
        sphere = self._ball.read(limit.contact_n)
        self._used |= shim.touched
        released = bed.released and shim.released and sphere.released
        # A ball resting against a cushion does not establish that the bed
        # is level. Check the playing surface and all four soles separately.
        x, y, z = np.linalg.solve(game, ball)[:3, 3]*1000
        inside = abs(x) < 63 and abs(y) < 163 and abs(z-108.) < .35
        self._on_bed = bool(inside and sphere.released and (self._on_bed or sphere.support[0, 2] > .015))
        flat = abs(desk_pose(wedge)[2, 3]) < limit.play_mm and tilt_deg(wedge) < 1.
        self._seated = bool(under_pad and flat and released and (
            self._seated or shim.support[1, 2] < -limit.contact_n))
        placed = (self._used and self._on_bed and self._seated and drift < limit.table_shift_mm
                  and tilt < limit.tilt_deg and play <= limit.play_mm)

        centre = wedge.copy()
        centre[:3, 3] += .0445*wedge[:3, 0]
        if self._rest_poses is None:
            self._rest_poses = game, centre
        game0, centre0 = self._rest_poses
        movement = max(corner_motion_mm(centre, centre0, (113, 28, 24)),
                       corner_motion_mm(game, game0, (186, 396, 114)))
        stable = self._rest.update(placed=placed and movement <= limit.rest_drift_mm,
                                   contact=shim.support[0, 2] > limit.contact_n)
        if not self._rest.supported:
            self._rest_poses = None
        return Outcome(stable >= limit.stable_s, dict(
            play_mm=play, wedge_under_foot=under_pad, table_shift_mm=drift,
            bed_tilt_deg=tilt, ball_x_mm=float(x), ball_on_cloth=self._on_bed,
            wedge_loaded=self._seated, rest_drift_mm=movement, released=released, stable_seconds=stable,
        ))
