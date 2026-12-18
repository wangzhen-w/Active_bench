"""Give a real rotating spray arm clearance while keeping the cutlery in the rack."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange

TOOLS = ("Spatula", "Jar", "Scraper")
BOWLS = ("BowlA", "BowlB")
RACK = "/World/Washer/Rack"
SPRAY = "/World/Washer/Spray"
GRIP_RADIUS_MM = 13.5


class Limits(Config):
    clearance_mm: float = Field(gt=0, lt=8)
    closed_mm: float = Field(gt=0, lt=8)
    contact_n: PositiveFloat
    support_n: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class WasherConfig(WorkstationConfig):
    assets = {"Washer": "compact_dishwasher", "Spatula": "baking_spatula", "Jar": "jar_spatula",
              "Scraper": "silicone_scraper", **dict.fromkeys(BOWLS, "rice_bowl")}
    success: Limits


def layout(seed):
    """Independently swap the inner pair, the outer vacancy and the initial rotor angle."""
    signs = (-1, 1)
    return tuple(sample_choice(seed, "wash."+key, signs) for key in ("utensil", "free", "angle"))


def sweep_clearance(axis, heights, radius, half_height):
    """Conservative clearance in mm against the complete swept volume of the two wings.

    In seated poses the only part of a tool high enough to hit a wing is its grip.
    The 22 x 24 mm moulding with 7 mm corner fillets fits a 13.5 mm radius cylinder.
    Intersect that cylinder's axis with the rotor's vertical band expanded for tilt,
    then find its closest horizontal approach to the spindle.
    """
    tilt = GRIP_RADIUS_MM * np.linalg.norm(axis[:, :2, 2], axis=1)
    base, up = axis[:, :3, 3]*1000., axis[:, :3, 2]
    vertical = -(base[:, 2] + up[:, 2]*heights + tilt) - half_height
    w = np.maximum(.1, up[:, 2])
    lo = np.clip((-half_height - tilt - base[:, 2])/w, 0, heights)
    hi = np.clip((half_height + tilt - base[:, 2])/w, 0, heights)
    delta = -np.sum(base[:, :2]*up[:, :2], axis=1)
    along = delta / np.maximum(1e-12, np.sum(up[:, :2]**2, axis=1))
    point = base[:, :2] + up[:, :2] * np.clip(along, lo, hi)[:, None]
    radial = np.linalg.norm(point, axis=1) - GRIP_RADIUS_MM - radius
    return np.maximum(vertical, radial)


def loaded(utensils, bowls, cells):
    """A tool must be seated in a physical slot. Do not require a particular final order."""
    xyz = utensils[:, :3, 3]*1000
    assignments = np.argmin(np.linalg.norm(xyz[:, None, :2]-cells[None, :, :2], axis=2), axis=1)
    offsets = xyz-cells[assignments]
    seated = (np.all(np.abs(offsets) <= (10, 11, 3), axis=1)
              & (utensils[:, 2, 2] > np.cos(np.radians(10))))
    if len(set(assignments)) != len(assignments):
        seated[:] = False
    bx, by, bz = bowls[:, :3, 3].T*1000
    stored = ((bx >= 112) & (bx <= 214) & (np.abs(by) <= 127)
              & (np.abs(bz + 4) <= 2) & (bowls[:, 2, 2] > .998))
    return np.r_[seated, stored]


class ClearSprayArm(BaseTask):
    Config = WasherConfig

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        inside, outside, angle = layout(seed)
        self._inside, self._outside = inside, outside
        washer = self.objects["Washer"]
        rack, spray = (washer.GetChild(n) for n in ("Rack", "Spray"))
        self._rack_home = local_frame(washer, "Rack")
        self._cells = np.stack([local_frame(rack, f"Cell{i}") for i in range(4)])
        free = 3 if outside > 0 else 0
        self._free = self._cells[free]
        self._pull = local_frame(rack, "Handle1" if outside > 0 else "Handle0")
        self._radius = -1000*local_frame(spray, "Tip")[0, 3]
        self._half_height = -1000*local_frame(spray, "Bottom")[2, 3]
        self._heights = np.array([1000*local_frame(self.objects[n], "Top")[2, 3] for n in TOOLS])
        self._clasp = local_frame(self.objects["Spatula"], "Clasp")
        UsdGeom.XformCommonAPI(spray).SetRotate(Gf.Vec3f(0, 0, 4*angle))
        inner = 2 if inside > 0 else 1
        for key, slot in zip(TOOLS, (inner, 3-inner, 3-free)):
            arrange(self.objects[key], self.config.objects[key], dy_mm=1000*self._cells[slot, 1, 3])
        for prim in (rack, spray, *(self.objects[n] for n in TOOLS+BOWLS)):
            report_contacts(prim)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._base = bodies["/World/Washer/Case"]
        self._rack, self._spray = bodies[RACK], bodies[SPRAY]
        self._items = [bodies["/World/"+n] for n in TOOLS+BOWLS]
        self._contacts = [Contacts(simulation, "/World/"+n, RACK) for n in TOOLS+BOWLS]
        self._touch = Contacts(simulation, SPRAY, *("/World/"+n for n in TOOLS))
        self._drawer = Contacts(simulation, RACK)
        self._release = StableRelease(simulation, self.config.success, self._rack, *self._items)
        self._supported = np.zeros(len(self._items), dtype=bool)
        self._opened = self._bumped = False
        self._turn = self._free_turn = 0.
        self._last = body_pose(self._spray)[:2, 0]

    def play_once(self, p):
        probe = "L" if self._inside < 0 else "R"
        suffix = "" if self._inside < 0 else " left"
        # Compare both handles from the same front view before leaning around the probing hand.
        p.look("compare handles" + suffix)
        p.look("spray height" + suffix)
        self._turn_bar(p, probe, trial=True)
        p.look("find cutlery basket" + suffix)
        p.home(probe, t=2.28)
        side = "L" if self._outside > 0 else "R"
        self._slide(p, side, 222., "follow basket out" + suffix)
        self._transfer(p, side)
        self._slide(p, side, 0., "follow basket in" + suffix)
        p.look("watch spray arm" + suffix)
        p.home(side, t=2.36)
        self._turn_bar(p, probe, trial=False)
        p.home(probe, t=2.28)

    def _turn_bar(self, p, side, trial):
        pose = p.pose("Washer/Spray")
        rot = p.rotation("y", -68) @ p.vertical(0)
        approach = p.rotation("y", -63) @ p.vertical(0)
        xyz = pose[:3, 3] - 157*pose[:3, 0]
        d = self._inside*np.array([0, 1., 0])
        start = xyz if trial else xyz - 38*d
        p.move(side, start + [-94, 0, -14], rot=approach, gap=32. if trial else 1., t=2.4, tag="reach in")
        p.move(side, start, rot=rot, linear=True, t=.88, tag="beside bar")
        if trial:
            # Straddle the tip, test the obstruction and ease the bar back off the utensil.
            center = xyz.copy()
            center[1] = pose[1, 3]
            p.move(side, center + [3, 0, 0] + 64*d, rot=rot, linear=True, t=1.08, wait=.48, tag="nudge")
            p.move(side, center, rot=rot, linear=True, t=1.04, wait=.2, tag="straighten")
            p.grip(side, 45., t=.32)
        else:
            p.move(side, xyz + 19*d, rot=rot, linear=True, t=.28, wait=.04, tag="spin")
        p.move(side, start + [-106, 0, -20], rot=approach, linear=True, t=.72, tag="clear rotor")

    def _slide(self, p, side, opening, view):
        rot = p.rotation("y", -37) @ p.vertical(0)
        start = p.fixture("Washer/Rack", self._pull)[:3, 3]
        stop = p.fixture("Washer/Case", self._rack_home @ self._pull)[:3, 3] - (opening, 0, 0)
        # When the drawer is out, clear the standing utensils before crossing over it.
        far, near = [0, 0, 79], [0, 0, 196]
        high = start + (far if opening else near)
        p.move(side, high, rot=rot, gap=82., t=2.36 if opening else 1.28, tag="reach for pull")
        p.move(side, start, rot=rot, t=1. if opening else 1.6, linear=True, tag="lower to pull")
        p.grip(side, 61.5, t=.44)
        p.look(view)
        p.move(side, stop, rot=rot, t=2.48, wait=.20, linear=True, tag="rack out" if opening else "rack in")
        p.grip(side, 82., t=.36)
        high = stop + (near if opening else far)
        p.move(side, high, rot=rot, t=1.64 if opening else .8, linear=True, tag="release rack")

    def _transfer(self, p, side):
        xyz = p.fixture("Spatula", self._clasp)[:3, 3]
        rot = p.rotation("y", -58) @ p.vertical(0)
        p.move(side, xyz + [0, 0, 90], gap=44., rot=rot, t=1.56, tag="reach for spatula")
        xyz = p.fixture("Spatula", self._clasp)[:3, 3]
        p.move(side, xyz, rot=rot, t=1., linear=True, tag="lower to handle")
        p.grip(side, 21.5, t=.48, tag="grasp handle")
        seat = p.fixture("Washer/Rack", self._free)
        p.move(side, xyz + [0, 0, 184], rot=rot, t=1.76, linear=True, tag="lift clear")
        p.guide(side, "Spatula", seat, (0, 0, 184), 1.84, "carry to corner")
        p.guide(side, "Spatula", seat, (0, 0, 3), 1.72, "lower into corner")
        p.grip(side, 43., t=.4, wait=.28, tag="replaced")
        p.move(side, p.tcp(side)[:3, 3] + (0, 0, 96), rot=rot, t=.92, linear=True, tag="withdraw")

    def _evaluate(self):
        limits = self.config.success
        tray, rotor = body_pose(self._rack), body_pose(self._spray)
        items = np.stack([body_pose(b) for b in self._items])
        relative = np.linalg.inv(tray) @ items
        offsets = np.linalg.solve(body_pose(self._base) @ self._rack_home, tray)
        opening = -1000*offsets[0, 3]
        drawer = self._drawer.read(limits.contact_n)
        touched = self._touch.read(limits.contact_n)
        self._opened |= drawer.touched and opening > 100
        self._bumped |= bool(np.linalg.norm(touched.support, axis=1).max() > limits.contact_n)
        clearances = sweep_clearance(np.linalg.inv(rotor) @ items[:3], self._heights,
                                     self._radius, self._half_height)
        closed = bool(abs(opening) <= limits.closed_mm)
        clear = bool(clearances.min() >= limits.clearance_mm)
        now = rotor[:2, 0]
        delta = np.arctan2(self._last[0]*now[1] - self._last[1]*now[0], self._last @ now)
        self._last = now
        self._turn = self._turn + delta if clear and closed else 0.
        self._free_turn = max(self._free_turn, abs(self._turn))
        placed = loaded(relative[:3], relative[3:], self._cells[:, :3, 3]*1000)
        contacts = [c.read(limits.contact_n) for c in self._contacts]
        released = drawer.released and touched.released and all(c.released for c in contacts)
        support = np.array([c.support[0] @ tray[:3, 2] > limits.support_n and c.released for c in contacts])
        self._supported = placed & (self._supported | support)
        stable = self._release.update(placed=released and clear and closed and placed.all(),
                                      contact=self._supported.all())
        metrics = dict(opening_mm=opening, opened=self._opened, bumped=self._bumped, free=clear,
                       clearance_mm=clearances.min(), free_turn_deg=np.degrees(self._free_turn),
                       stored=bool(placed.all()), supported=bool(self._supported.all()),
                       released=released, stable_seconds=stable)
        return Outcome(stable >= limits.stable_s, metrics)
