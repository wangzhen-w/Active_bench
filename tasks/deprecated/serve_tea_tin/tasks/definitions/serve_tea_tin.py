"""Retrieve a particular tea from a pull-out drawer and leave the chest closed."""

from itertools import permutations, product

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import TransferLimits, WorkstationConfig, arrange, corner_motion_mm, tilt_deg

TINS = ("TinA", "TinB", "TinC")
BLENDS = tuple(permutations(("MINT", "ROSE", "CHAI")))
BOTTOM_MM = np.array(list(product((-29, 29), (-24, 24), (0,), (1000,)))).T


class TeaLimits(TransferLimits):
    opened_mm: float = Field(gt=89, lt=128)
    closed_mm: float = Field(gt=0, lt=8)
    saucer_motion_mm: PositiveFloat


class TeaConfig(WorkstationConfig):
    assets = {"Chest": "tea_chest", "Saucer": "tea_saucer", **dict.fromkeys(TINS, "tea_tin")}
    success: TeaLimits


def layout(seed):
    return sample_choice(seed, "tea.labels", BLENDS), sample_choice(seed, "tea.saucer", (-38, 38))


def on_saucer(rel, limits):
    corners = (rel @ BOTTOM_MM)[:3]
    radius = np.linalg.norm(corners[:2], axis=0).max()
    return bool(radius <= 46. and abs(rel[2, 3]*1000) <= limits.height_mm and tilt_deg(rel) <= limits.tilt_deg)


def in_bay(rel, limits):
    # The dividers are 82 mm apart. Check the whole tin base, not just its centre.
    x, y, _ = (rel @ BOTTOM_MM)[:3]
    return bool(np.abs(x).max() <= 41.5 and y.min() >= -50.5 and y.max() <= 39.5
                and abs(rel[2, 3]*1000) <= limits.height_mm and tilt_deg(rel) <= limits.tilt_deg)


class ServeTeaTin(BaseTask):
    Config = TeaConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        order, dx = layout(seed)
        self._item = TINS[order.index("MINT")]
        x, y = sample_xy(seed, "tea.chest", 24, 22)
        for key in ("Chest", *TINS):
            arrange(self.objects[key], self.config.objects[key], dx_mm=x, dy_mm=y)
        sx, sy = sample_xy(seed, "tea.dish", 20, 20)
        arrange(self.objects["Saucer"], self.config.objects["Saucer"], dx_mm=dx+sx, dy_mm=sy)
        self._centre = local_frame(self.objects["Saucer"], "Centre")
        drawer = self.objects["Chest"].GetChild("Drawer")
        select_variant(drawer, "Order", "_".join(order))
        report_contacts(drawer)
        self._bays = {}
        for i, key in enumerate(TINS):
            report_contacts(self.objects[key])
            self._bays[key] = local_frame(drawer, f"Bay{i}")

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._tray = bodies["/World/Chest/Drawer"]
        self._frame = bodies["/World/Chest/Frame"]
        self._serving = bodies["/World/Saucer"]
        self._start = body_pose(self._frame)
        self._start_plate = body_pose(self._serving)
        self._tins = {key: bodies["/World/"+key] for key in TINS}
        self._pull = Contacts(simulation, "/World/Chest/Drawer")
        self._contacts = {key: Contacts(simulation, "/World/"+key,
                                       "/World/Saucer" if key == self._item else "/World/Chest/Drawer")
                          for key in TINS}
        self._lifted = self._pulled = self._opened = self._supported = False
        self._failure = None
        self._release = StableRelease(simulation, self.config.success, self._tray, self._frame, self._serving,
                                      *self._tins.values())

    def play_once(self, p):
        """Read the fixed bay labels before pulling the drawer out and serving the chosen tin."""
        p.look("read drawer front")
        p.look("follow drawer")
        p.hold(0.52, "clear wrist path")
        self._move_drawer(p, 122.0)
        p.mark("drawer open")
        p.look("tea bays")
        item = self._item
        rot = p.rotation("y", -25) @ p.vertical(0)
        # Clear the other tins without extending the wrist to its stop at the far bay.
        carry_z = 176.
        p.pick("R", item, (-1, 0, 44.0), rot, 69.0, 54.0, carry_z, lift_view="saucer")
        p.mark("tea lifted")
        saucer = p.fixture("Saucer", self._centre)
        above = (*saucer[:2, 3], carry_z)
        p.move("R", above, rot=rot, linear=True, t=2.16, wait=0.2, tag="carry tea")
        # Slow the last few millimetres and keep the tin upright until the
        # saucer supports it.
        p.guide("R", item, saucer, (0, 0, 6), 1.32, "lower tea")
        p.guide("R", item, saucer, (0, 0, 0), .56, "seat tea")
        p.grip("R", 69.0, t=0.4, wait=0.24, tag="serve")
        p.move("R", above, rot=rot, t=1.0, linear=True, tag="clear tea")
        self._move_drawer(p, 0.0)

    @staticmethod
    def _move_drawer(p, opening):
        # Grip the ends of the brass pull. Lean toward the cabinet to clear the cover.
        rot = p.rotation("y", -30) @ p.vertical(0)
        centre = p.pose("Chest/Drawer")[:3, 3] + (-87.5, 0, 69.0)
        stop = p.pose("Chest/Frame")[:3, 3] + (-87.5 - opening, 0, 69.0)
        p.move("R", centre + (0, 0, 73), rot=rot, gap=85.0, t=2.44, tag="approach pull")
        p.move("R", centre, rot=rot, linear=True, t=1.0, wait=0.16, tag="lower to pull")
        p.grip("R", 72.0, tag="grasp pull")
        p.move("R", stop, rot=rot, linear=True, t=2.12, wait=0.2, tag="pull" if opening else "push")
        p.grip("R", 85.0, t=0.32, wait=0.16, tag="release pull")
        p.move("R", stop + (0, 0, 73), rot=rot, t=0.96, linear=True, tag="clear pull")
        if not opening:
            p.home("R", t=2.36)

    def _evaluate(self):
        limits = self.config.success
        tray, frame, plate = map(body_pose, (self._tray, self._frame, self._serving))
        tins = {k: body_pose(v) for k, v in self._tins.items()}
        target = tins[self._item]
        knob = self._pull.read(limits.contact_n)
        contacts = {k: v.read(limits.contact_n) for k, v in self._contacts.items()}
        contact = contacts[self._item]
        shift = corner_motion_mm(frame, self._start, (310, 270, 129))
        plate_shift = corner_motion_mm(plate, self._start_plate, (110, 110, 15))
        if shift > limits.station_motion_mm:
            self._failure = "chest_moved"
        elif plate_shift > limits.saucer_motion_mm:
            self._failure = "saucer_moved"
        opening = -1000*np.linalg.solve(frame, tray)[1, 3]
        if knob.touched and opening > limits.closed_mm:
            self._pulled = True
        if self._pulled and opening >= limits.opened_mm:
            self._opened = True
        height = np.linalg.solve(tray @ self._bays[self._item], target)[2, 3]*1000
        if self._opened and contact.pinched and height >= limits.lift_mm:
            self._lifted = True
        served = on_saucer(np.linalg.solve(plate @ self._centre, target), limits)
        self._supported = bool(served and contact.released and self._lifted and
                               (self._supported or contact.support[0, 2] >= limits.support_n))
        returned = all(in_bay(np.linalg.solve(tray @ self._bays[k], pose), limits)
                       for k, pose in tins.items() if k != self._item)
        released = knob.released and all(c.released for c in contacts.values())
        closed = bool(abs(opening) <= limits.closed_mm)
        stable = self._release.update(placed=closed and returned and released and self._supported,
                                      contact=self._supported)
        metrics = dict(mint=self._item, opened=self._opened, opening_mm=float(opening), lifted=self._lifted,
                       closed=closed, served=served, supported=self._supported, released=released,
                       others_in_place=returned, chest_motion_mm=shift, saucer_motion_mm=plate_shift,
                       stable_seconds=stable)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
