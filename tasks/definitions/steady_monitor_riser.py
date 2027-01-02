"""Stabilise a loaded four-legged shelf with one loose furniture wedge."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import (
    BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant,
)
from tasks.core.contact_sensors import Contacts
from tasks.core.settling import settle_bodies
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


FEET = ("FrontLeft", "FrontRight", "BackLeft", "BackRight")


def layout(seed):
    end = sample_choice(seed, "shelf.end", (-1, 1))
    side = sample_choice(seed, "shelf.side", (-1, 1))
    height = sample_choice(seed, "shelf.gap", (5, 8))
    load = sample_choice(seed, "shelf.load", (0, 1))
    foot = ("Front" if end < 0 else "Back") + ("Left" if side > 0 else "Right")
    return foot+str(height), 14*load-7


def placement(seed):
    dx, dy = sample_xy(seed, "shelf.position", 12, 12)
    wx, wy = sample_xy(seed, "wedge.position", 9, 22)
    return dx, dy, wx, wy, sample_uniform(seed, "wedge.yaw", -4, 4)


class ShelfLimits(Config):
    contact_n: PositiveFloat
    play_mm: PositiveFloat
    tilt_deg: PositiveFloat
    ball_mm: PositiveFloat
    rest_drift_mm: PositiveFloat
    riser_shift_mm: PositiveFloat
    load_shift_mm: PositiveFloat
    stable_s: PositiveFloat


class ShelfConfig(WorkstationConfig):
    assets = {"Riser": "monitor_riser/adjustable", "Monitor": "desktop_monitor/portable", "Wedge": "furniture_wedge",
              "Ball": "level_ball"}
    success: ShelfLimits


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


class SteadyMonitorRiser(BaseTask):
    Config = ShelfConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        variant, load = layout(seed)
        shelf = self.objects["Riser"]
        select_variant(shelf, "Feet", variant)
        self._level = 1000 * local_frame(shelf, "LevelCentre")[:3, 3]
        dx, dy, wx, wy, yaw = placement(seed)
        for name in ("Riser", "Monitor", "Ball"):
            offset = load if name == "Monitor" else 0.
            arrange(self.objects[name], self.config.objects[name], dx_mm=dx, dy_mm=dy+offset)
        arrange(self.objects["Wedge"], self.config.objects["Wedge"], dx_mm=wx, dy_mm=wy, yaw_deg=yaw)
        self._centres = 1000 * np.array([
            (local_frame(shelf, name) @ local_frame(shelf, name+"Axis"))[:3, 3] for name in FEET
        ])
        # The flat rubber soles have a 10 mm radius. Sample the circular rim as
        # well as the interior for pads that overlap only part of the wedge.
        angle = 2*np.pi*np.arange(64)/64
        rim = np.stack([np.cos(angle), np.sin(angle), np.zeros_like(angle)], axis=1)
        self._soles = self._centres[:, None] + np.vstack([np.zeros(3), 5*rim, 10*rim])
        for obj in self.objects.values():
            report_contacts(obj)

    def settle(self, simulation, steps):
        # Let the suspended foot tip the loaded shelf and the bead roll
        # to its initial reading before either hand comes near the stand.
        settle_bodies(simulation, steps, {
            "/World/Riser": 255., "/World/Monitor": 270., "/World/Ball": 0., "/World/Wedge": 105.,
        })

    def _reset(self, simulation):
        self._bodies = {name: simulation.scene.rigid_objects["/World/"+name] for name in self.objects}
        self._start = body_pose(self._bodies["Riser"])
        self._load = np.linalg.solve(self._start, body_pose(self._bodies["Monitor"]))
        self._shelf = Contacts(simulation, "/World/Riser", "/World/Table/tabletop")
        self._monitor = Contacts(simulation, "/World/Monitor", "/World/Riser")
        self._shim = Contacts(simulation, "/World/Wedge", "/World/Table/tabletop", "/World/Riser")
        self._ball = Contacts(simulation, "/World/Ball", "/World/Riser")
        self._rest = StableRelease(simulation, self.config.success)
        self._rest_poses = None
        self._supported = self._used = self._seated = False
        self._failure = None

    def _pads(self, shelf):
        return self._soles @ shelf[:3, :3].T + shelf[:3, 3]

    def play_once(self, p):
        """Rock the loose diagonal and check which support also brings the level to centre."""
        p.look("front feet")
        shelf = p.pose("Riser")
        raised = int(self._pads(shelf)[:2, :, 2].min(axis=1).argmax())
        hand = ("L", "R")[raised]
        p.look("watch " + hand)
        x, y, _ = self._centres[raised]
        shelf = p.pose("Riser")
        # Use the two closed fingertips together, approaching from outside
        # the shelf so the wrist clears the face of the monitor.
        toward = 1 if hand == "L" else -1
        press = p.rotation("x", -40*toward) @ p.vertical(-90*toward)
        corner = shelf[:3, :3] @ (x-2, y+10*toward, 114) + shelf[:3, 3]
        above = corner + [0, 0, 26]
        p.move(hand, above, rot=press, gap=0, t=2.6, tag="above shelf")
        p.look("level " + hand)

        def reading():
            ball = np.linalg.solve(p.pose("Riser"), p.pose("Ball"))[:3, 3]
            return np.linalg.norm(ball[:2] - self._level[:2])

        before = reading()
        gap = self._pads(p.pose("Riser"))[raised, :, 2].min()
        # A few millimetres of the commanded stroke go into wrist compliance.
        # Even with a 5 mm gap, let the bead roll clear of the green ring.
        down = np.array([*corner[:2], min(125., corner[2] + 12. - max(7., gap))])
        p.move(hand, down, rot=press, t=1.04, linear=True, wait=.84, tag="rock")
        # Pressing the high corner closes a visible gap in either case.
        # If the bead rolls inwards, keep holding while the other hand
        # shims the opposite rear foot. Otherwise let this corner rise.
        rear = reading() < before
        index = 3-raised if rear else raised
        side = ("L", "R")[index % 2]
        sign = 1 if side == "L" else -1
        if rear:
            # Compensate for a compliant loaded wrist before gauging the gap.
            settle = self._pads(p.pose("Riser"))[raised, :, 2].min()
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
        shelf = p.pose("Riser")
        foot = shelf[:3, :3] @ self._centres[index] + shelf[:3, 3]
        axis = goal[:3, 0]
        goal[:3, 3] = foot - 129*axis
        goal[2, 3] = 20.
        # Follow the wedge around the edge before the shelf hides its tip.
        p.look("insert " + side)
        p.guide(side, "Wedge", goal, (0, 0, 0), 2.6 if rear else 1.8, "line up")
        goal[2, 3] = .08
        p.guide(side, "Wedge", goal, (0, 0, 0), .84, "on desk")
        p.hold(.44, "check gap")
        # The first point on the sole that meets the 1:5 taper determines
        # the insertion depth. Account for the extra settling under the
        # display when the rear foot is released.
        rim = self._pads(p.pose("Riser"))[index]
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
        shelf, monitor, wedge = (body_pose(self._bodies[name]) for name in ("Riser", "Monitor", "Wedge"))
        load = np.linalg.solve(shelf, monitor)
        bead = np.linalg.solve(shelf, body_pose(self._bodies["Ball"]))[:3, 3]*1000
        ball_mm = float(np.linalg.norm(bead - self._level))
        tilt = tilt_deg(shelf)
        shelf_shift = corner_motion_mm(shelf, self._start, (186, 396, 114))
        load_shift = corner_motion_mm(load, self._load, (108, 318, 208))
        if load[2, 3] < .085 or tilt_deg(load) > 30:
            self._failure = "monitor_fell"

        shelf_contact = self._shelf.read(limit.contact_n)
        display = self._monitor.read(limit.contact_n)
        shim = self._shim.read(limit.contact_n)
        self._used |= shim.touched
        self._supported = bool(self._supported or display.support[0, 2] > .5) and load_shift < limit.load_shift_mm

        pads = self._pads(desk_pose(shelf))
        gap, taper = foot_clearance(pads, desk_pose(wedge))
        play = float(np.max(abs(gap)))
        under_pad = bool(np.any(abs(taper) <= limit.play_mm))
        # Remember support across PhysX sleep only while the wedge remains
        # seated. Contact on the bottom of a loose wedge alone is insufficient.
        self._seated = bool(under_pad and (self._seated or shim.support[1, 2] < -limit.contact_n))
        released = display.released and shim.released and shelf_contact.released and self._ball.read(limit.contact_n).released
        placed = (released and self._used and self._supported and self._seated
                  and abs(desk_pose(wedge)[2, 3]) < limit.play_mm and tilt_deg(wedge) < 1.
                  and shelf_shift < limit.riser_shift_mm and tilt < limit.tilt_deg
                  and ball_mm < limit.ball_mm
                  and play <= limit.play_mm)
        # The loaded foot can receive brief contact impulses without moving.
        # Measure actual corner travel from the start of the entire dwell,
        # including the outer ends of the shelf and the display. The spherical
        # level indicator only needs to stop travelling across the dish.
        # The grip starts at x=-12 mm and the toe ends at x=101 mm.
        centre = wedge.copy()
        centre[:3, 3] += .0445*wedge[:3, 0]
        if self._rest_poses is None:
            self._rest_poses = shelf, monitor, centre, bead
        shelf0, monitor0, centre0, bead0 = self._rest_poses
        drift = corner_motion_mm(centre, centre0, (113, 28, 24))
        movement = max(drift, corner_motion_mm(shelf, shelf0, (186, 396, 114)),
                       corner_motion_mm(monitor, monitor0, (108, 318, 208)),
                       float(np.linalg.norm(bead - bead0)))
        placed = placed and movement <= limit.rest_drift_mm
        stable = self._rest.update(placed=placed, contact=shim.support[0, 2] > limit.contact_n)
        if not self._rest.supported:
            self._rest_poses = None
        return Outcome(stable >= limit.stable_s, dict(
            play_mm=play, wedge_under_foot=under_pad, monitor_supported=self._supported,
            shelf_shift_mm=shelf_shift, monitor_shift_mm=load_shift, shelf_tilt_deg=tilt,
            ball_mm=ball_mm, wedge_loaded=self._seated, wedge_drift_mm=drift,
            rest_drift_mm=movement, released=released, stable_seconds=stable,
        ), self._failure)
