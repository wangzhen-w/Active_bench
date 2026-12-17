"""Retrieve a particular tea from a pull-out drawer and leave the chest closed."""

from itertools import permutations, product

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.base import BaseTask, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.contacts import Contacts
from tasks.handling import TransferLimits, WorkstationConfig, arrange, corner_motion_mm, tilt_deg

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


class Task(BaseTask):
    Config = TeaConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        order, dx = layout(seed)
        self._item = TINS[order.index("MINT")]
        arrange(self.objects["Saucer"], self.config.objects["Saucer"], dx_mm=dx)
        self._centre = local_frame(self.objects["Saucer"], "Centre")
        drawer = self.objects["Chest"].GetChild("Drawer")
        report_contacts(drawer)
        self._bays = {}
        for i, (key, label) in enumerate(zip(TINS, order)):
            select_variant(self.objects[key], "Tea", label)
            report_contacts(self.objects[key])
            self._bays[key] = local_frame(drawer, f"Bay{i}")

    def reset(self, simulation):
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

    def evaluate(self):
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
