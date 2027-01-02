"""Dry-fit a replacement peg to the same height as its neighbour."""

from itertools import permutations

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, in_rack, tilt_deg

PINS = ("Short", "Medium", "Long")
FIXTURES = {"Rail": (78, 162, 115), "Caddy": (58, 204, 23)}


def layout(seed):
    return LayoutKey(
        sample_choice(seed, "rack.spares", permutations(range(3))),
        int(sample_choice(seed, "Rail.instance", ("25", "45", "65"))),
        (sample_xy(seed, "rack.block", 9, 8), sample_xy(seed, "rack.caddy", 15, 9),
         sample_xy(seed, "rack.stand", 16, 16)),
    )


class Limits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    lift_mm: PositiveFloat
    seat_gap_mm: PositiveFloat
    level_mm: PositiveFloat
    tilt_deg: PositiveFloat
    station_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class RackConfig(WorkstationConfig):
    assets = {"Rail": "peg_rail", "Caddy": "pin_caddy", "Rule": "depth_rule", "Stand": "rule_foot",
              "Short": "beech_pin/65", "Medium": "beech_pin/85", "Long": "beech_pin/105"}
    success: Limits


def socket_fit(bottom, length_mm, bore_mm, reveal_mm, limits):
    """Measure both ends. A long pin cannot pass by jamming part-way down."""
    foot = bottom[:3, 3]*1000
    top = foot+length_mm*bottom[:3, 2]
    side = max(np.linalg.norm(foot[:2]), np.linalg.norm((foot+bore_mm*bottom[:3, 2])[:2]))
    gap, level, tilt = abs(foot[2]), abs(top[2]-bore_mm-reveal_mm), tilt_deg(bottom)
    ok = side < 1.45 and gap <= limits.seat_gap_mm and level <= limits.level_mm and tilt < limits.tilt_deg
    return bool(ok), dict(seat_gap_mm=float(gap), top_error_mm=float(level), axis_mm=float(side), tilt_deg=tilt)


class MatchRackPeg(BaseTask):
    Config = RackConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        key = layout(seed)
        rail, stock, stand = key.offsets_mm

        def offset(name, xy, slot=0):
            arrange(self.objects[name], self.config.objects[name], dx_mm=xy[0], dy_mm=xy[1]+68*slot)

        offset("Rail", rail)
        offset("Caddy", stock)
        for i, name in enumerate(PINS):
            offset(name, stock, key.setting[i]-i)
        for name in ("Stand", "Rule"):
            offset(name, stand)
        for prim in self.objects.values():
            report_contacts(prim)
        self.mouth, self.floor, reference = (local_frame(self.objects["Rail"], f)
                                              for f in ("Mouth", "Floor", "Reference"))
        self.reveal = 1000*(reference[2, 3]-self.mouth[2, 3])
        self.depth = 1000*(self.mouth[2, 3]-self.floor[2, 3])
        self.lengths = {k: 1000*local_frame(self.objects[k], "Top")[2, 3] for k in PINS}
        self.item = self._match(self.depth)
        self.slot = local_frame(self.objects["Stand"], "Slot")
        self._seats = np.stack([local_frame(self.objects["Caddy"], f"Seat{i}") for i in range(len(PINS))])

    def _match(self, reading):
        return min(PINS, key=lambda k: abs(self.lengths[k]-self.reveal-reading))

    def _upright(self, name, relative):
        # Measure the two ends of the cylinder axis. A peg can spin freely in a round socket.
        foot = relative[:3, 3] * 1000.
        tip = foot + self.lengths[name] * (relative[:3, 2] - (0., 0., 1.))
        return max(np.linalg.norm(foot), np.linalg.norm(tip)) < self.config.success.station_motion_mm

    def _reset(self, simulation):
        self._parts = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        self._start = {k: body_pose(b) for k, b in self._parts.items()}
        self._contacts = {k: Contacts(simulation, "/World/"+k, "/World/Rail", "/World/Caddy")
                          for k in (*PINS, "Rule")}
        self._release = StableRelease(simulation, self.config.success, *self._parts.values())
        self._lifted = False
        self._measured = False
        self._failure = None

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(v) for k, v in self._parts.items()}
        fixture = max(corner_motion_mm(poses[k], self._start[k], dims) for k, dims in FIXTURES.items())
        if fixture > limits.station_motion_mm:
            self._failure = "rack_or_caddy_displaced"
        contacts = {k: view.read(limits.contact_n) for k, view in self._contacts.items()}
        up = poses["Rail"][:3, 2]
        count = contacts[self.item]
        if count.pinched and 1000*(poses[self.item][2, 3]-self._start[self.item][2, 3]) > limits.lift_mm:
            self._lifted = True
        base = np.linalg.inv(poses["Rail"] @ self.floor)
        seated, metrics = socket_fit(base @ poses[self.item], self.lengths[self.item],
                                     self.depth, self.reveal, limits)
        rule_end = (base @ poses["Rule"])[:3, 3]
        if np.linalg.norm(rule_end) < .005 and contacts["Rule"].support[0] @ up > limits.contact_n:
            self._measured = True
        spares = {k: poses[k] for k in PINS if k != self.item}
        stored = in_rack(poses["Caddy"], self._seats, spares, self._upright)
        released = all(c.released for c in contacts.values())
        stable = self._release.update(placed=self._lifted and seated and released and stored,
                                      contact=count.support[0] @ up > limits.support_n)
        metrics.update(rule_reached_bottom=self._measured, socket_mm=self.depth, length_mm=self.lengths[self.item],
                       lifted=self._lifted, seated=seated, spares_stored=stored, released=released,
                       supported=self._release.supported, stable_seconds=stable, fixture_motion_mm=fixture)
        return Outcome(not self._failure and stable >= limits.stable_s, metrics, self._failure)

    def _measure(self, p):
        """Follow the actual graduations down to the rim. Stop when the blade stops descending."""
        rot = p.rotation("y", -22) @ p.vertical(0)
        p.look("rack and rule")
        p.pick("R", "Rule", (0, 0, 103), rot, 43, 20.8, 211, lift_view="read the edge")
        mouth = p.fixture("Rail", self.mouth)
        # Go around the existing peg, keeping the blade clear of its crown.
        p.guide("R", "Rule", mouth, [-51, 0, 18], 1.84, "pass the old peg")
        p.guide("R", "Rule", mouth, [0, 0, 14], .8, "above socket")
        p.guide("R", "Rule", mouth, [0, 0, -13], .84, "enter socket")
        start = p.chains["R"].fk(p.current("R")[:6])
        z = p.pose("Rule")[2, 3]
        for i in range(60):
            point = start[:3, 3]-[0., 0., (i+1)*1.05]
            now = p.current("R")
            q = p.chains["R"].solve(point, seed=now[:6], rot=start[:3, :3], continuous=True)
            p.step(R=np.r_[q, now[6]])
            new_z = p.pose("Rule")[2, 3]
            if z-new_z < .26 and i > 3:
                break
            z = new_z
        p.hold(.6, "measure depth")
        reading = np.linalg.solve(p.pose("Rule"), p.fixture("Rail", self.mouth))[2, 3]
        p.guide("R", "Rule", mouth, [0, 0, 13], 1.12, "withdraw rule")
        p.guide("R", "Rule", mouth, [-51, 0, 18], .84, "clear old peg")
        p.look("compare pins")
        slot = p.fixture("Stand", self.slot)
        p.guide("R", "Rule", slot, [0, 0, 108], 1.88, "over stand")
        p.guide("R", "Rule", slot, [0, 0, 29], 1., "align rule")
        p.guide("R", "Rule", slot, [0, 0, 1], .72, "return rule")
        p.grip("R", 42, tag="leave rule")
        p.move("R", [*slot[:2, 3], 192], rot=rot, linear=True, t=.92)
        p.home("R", t=2.28)
        return reading

    def play_once(self, p):
        name = self._match(self._measure(p))
        rot = p.rotation("y", -22) @ p.vertical(0)
        p.pick("L", name, [0, 0, self.lengths[name]-18], rot, 39, 18., 205,
               lift_view="match the tops")
        mouth = p.fixture("Rail", self.mouth)
        # Move off the row before crossing the taller spares.
        lane = p.pose(name)
        lane[:3, :3] = mouth[:3, :3]
        lane[0, 3] = mouth[0, 3]-34
        lane[2, 3] = 102
        p.guide("L", name, lane, [0, 0, 0], .88, "clear row")
        p.guide("L", name, mouth, [-34, 0, 21], 1.56, "pass caddy")
        p.guide("L", name, mouth, [0, 0, 13], .72, "line up dowel")
        p.guide("L", name, mouth, [0, 0, -10], .72, "start dowel")
        sink = self.lengths[name]-self.reveal
        p.guide("L", name, mouth, [0, 0, 1.-sink], 1., "seat dowel")
        p.grip("L", 42, tag="let go")
        p.move("L", [*mouth[:2, 3], 195], rot=rot, linear=True, t=1.04, tag="clear peg")
        p.home("L", t=2.4)
        p.hold(.5, "level pair")
