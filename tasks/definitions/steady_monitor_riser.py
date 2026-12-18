"""Stabilise a loaded four-legged shelf with one loose furniture wedge."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice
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
    load = sample_choice(seed, "shelf.load", (0, 1))
    foot = ("Front" if end < 0 else "Back") + ("Left" if side > 0 else "Right")
    return foot+str(height), 14*load-7


class ShelfLimits(Config):
    contact_n: PositiveFloat
    play_mm: PositiveFloat
    tilt_deg: PositiveFloat
    riser_shift_mm: PositiveFloat
    load_shift_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class ShelfConfig(WorkstationConfig):
    assets = {"Riser": "adjustable_shelf", "Monitor": "portable_display", "Wedge": "furniture_wedge"}
    success: ShelfLimits


def foot_clearance(points, wedge):
    """Vertical free play in mm at each sole against the desk and the actual inclined plane.

    A three-point resting pose can be perfectly level. Evaluate both possible rocking
    diagonals by measuring how far every foot could drop before finding support.
    """
    local = (points - wedge[:3, 3]) @ wedge[:3, :3]
    x, y, z = local.transpose(2, 0, 1)
    on_taper = (x >= 10) & (x <= 101) & (abs(y) <= 14)
    taper = np.where(on_taper, z - 1 - (101-x)/7, np.inf).min(axis=1)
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
        arrange(self.objects["Monitor"], self.config.objects["Monitor"], dy_mm=load)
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

    def _reset(self, simulation):
        self._bodies = {name: simulation.scene.rigid_objects["/World/"+name] for name in self.objects}
        self._start = body_pose(self._bodies["Riser"])
        self._load = np.linalg.solve(self._start, body_pose(self._bodies["Monitor"]))
        self._shelf = Contacts(simulation, "/World/Riser", "/World/Table/tabletop")
        self._monitor = Contacts(simulation, "/World/Monitor", "/World/Riser")
        self._shim = Contacts(simulation, "/World/Wedge", "/World/Table/tabletop", "/World/Riser")
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._supported = self._used = False
        self._failure = None

    def _pads(self, shelf):
        return self._soles @ shelf[:3, :3].T + shelf[:3, 3]

    def play_once(self, p):
        """Press a loose corner, let the shelf settle, then measure the actual opening."""
        shelf = p.pose("Riser")
        index = int(self._pads(shelf)[:2, :, 2].min(axis=1).argmax())
        side = ("L", "R")[index]
        x, y, _ = self._centres[index]
        p.look("front feet " + side)
        p.look("watch " + side)
        corner = shelf[:3, :3] @ (x-2, y, 114) + shelf[:3, 3]
        above = corner + [0, 0, 26]
        press = p.vertical(0)
        p.move(side, above, rot=press, t=2.6, tag="above shelf")
        gap = self._pads(p.pose("Riser"))[index, :, 2].min()
        p.move(side, corner+[0, 0, 12.55-max(0., gap-.4)], rot=press, t=1.04, linear=True,
               wait=.4, tag="rock")
        p.move(side, above, rot=press, t=.76, linear=True, wait=.36, tag="unload")
        p.home(side, t=2.24)
        p.look("pick up " + side)
        rot = p.rotation("y", -34) @ p.vertical(0)
        p.pick(side, "Wedge", (1.5, 0, 15), rot, 42, 26.1, 48)
        shelf = p.pose("Riser")
        foot = shelf[:3, :3] @ self._centres[index] + shelf[:3, 3]
        goal = np.eye(4)
        goal[:3, 3] = (foot[0]-129, foot[1], 20)
        p.guide(side, "Wedge", goal, (0, 0, 0), 1.8, "line up")
        goal[2, 3] = .08
        p.guide(side, "Wedge", goal, (0, 0, 0), .84, "on desk")
        p.look("insert " + side)
        # Stop as the top of the taper makes contact with the actual tilted pad.
        rim = self._pads(p.pose("Riser"))[index]
        goal[0, 3] = np.min(rim[:, 0] - 101 + 7*(rim[:, 2]-1))
        p.guide(side, "Wedge", goal, (0, 0, 0), 2.0, "seat wedge")
        p.grip(side, 43, t=.48, wait=.32, tag="release wedge")
        p.move(side, p.tcp(side)[:3, 3]+[-22, 0, 50], rot=rot, t=.96, linear=True, tag="clear")
        p.move(side, (-196, y, 145), t=1.44, tag="above wedge")
        p.look("check " + side)
        shelf = p.pose("Riser")
        corner = shelf[:3, :3] @ (x-2, y, 114) + shelf[:3, 3]
        above = corner + [0, 0, 26]
        p.move(side, above, gap=0, t=1.28, tag="return to corner")
        p.move(side, corner+[0, 0, 11.6], linear=True, t=.8, wait=.32, tag="test support")
        p.move(side, above, linear=True, t=.72, wait=.24, tag="unload again")
        p.home(side, t=2.24)

    def _evaluate(self):
        limit = self.config.success
        shelf, monitor, wedge = (body_pose(self._bodies[name]) for name in ("Riser", "Monitor", "Wedge"))
        load = np.linalg.solve(shelf, monitor)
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
        released = display.released and shim.released and shelf_contact.released
        placed = (released and self._used and self._supported and under_pad
                  and abs(desk_pose(wedge)[2, 3]) < limit.play_mm and tilt_deg(wedge) < 1.
                  and shelf_shift < limit.riser_shift_mm and tilt_deg(shelf) < limit.tilt_deg
                  and play <= limit.play_mm)
        stable = self._rest.update(placed=placed, contact=shim.support[0, 2] > limit.contact_n)
        return Outcome(stable >= limit.stable_s, dict(
            play_mm=play, wedge_under_foot=under_pad, monitor_supported=self._supported,
            shelf_shift_mm=shelf_shift, monitor_shift_mm=load_shift, shelf_tilt_deg=tilt_deg(shelf),
            released=released, stable_seconds=stable,
        ), self._failure)
