"""Clear the freely turning spray arm beneath an upper dishwasher rack."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange

TOOLS = ("Short", "Medium", "Long")
BOWLS = ("BowlA", "BowlB")
RACK = "/World/Washer/Rack"
SPRAY = "/World/Washer/Spray"
BLADE_RADIUS_MM = 15.


class Limits(Config):
    clearance_mm: float = Field(gt=0, lt=8)
    closed_mm: float = Field(gt=0, lt=8)
    lift_mm: PositiveFloat
    other_motion_mm: PositiveFloat
    contact_n: PositiveFloat
    support_n: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class WasherConfig(WorkstationConfig):
    assets = {"Washer": "compact_dishwasher", **{key: "silicone_spatula/"+key.lower() for key in TOOLS},
              **dict.fromkeys(BOWLS, "bowl/glazed")}
    success: Limits


def layout(seed):
    """Adjacent seeds exchange hidden blades. Everything above the insert stays in place."""
    pair, swap = divmod(seed, 2)
    inner = sample_choice(pair, "wash.utensil", (-1, 1))
    return (-inner if swap else inner,
            sample_choice(pair, "wash.free", (-1, 1)),
            sample_choice(pair, "wash.blade", ("Medium", "Long")),
            sample_choice(pair, "wash.angle", (-8, 8)),
            sample_choice(pair, "wash.opening", (206, 212, 218, 224)))


def sweep_clearance(axis, depths, radius, half_height):
    """Gap in mm to the full sweep, independent of the current rotor angle.

    Enclose each paddle and stem in a cylinder below its stop. Find its
    closest approach to the spindle within the vertical band of the rotor,
    allowing for the vertical component of a tilted cylinder's radius.
    """
    tilt = BLADE_RADIUS_MM * np.linalg.norm(axis[:, :2, 2], axis=1)
    base, up = axis[:, :3, 3]*1000., axis[:, :3, 2]
    vertical = base[:, 2] - up[:, 2]*depths - tilt - half_height
    w = np.maximum(.1, up[:, 2])
    lo = np.clip((base[:, 2] - half_height - tilt)/w, 0, depths)
    hi = np.clip((base[:, 2] + half_height + tilt)/w, 0, depths)
    delta = np.sum(base[:, :2]*up[:, :2], axis=1)
    along = delta / np.maximum(1e-12, np.sum(up[:, :2]**2, axis=1))
    point = base[:, :2] - up[:, :2] * np.clip(along, lo, hi)[:, None]
    radial = np.linalg.norm(point, axis=1) - BLADE_RADIUS_MM - radius
    return np.maximum(vertical, radial)


class ClearSprayArm(BaseTask):
    Config = WasherConfig

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        inside, outside, target, angle, opening = layout(seed)
        self._outside = outside
        self._target = TOOLS.index(target)
        washer = self.objects["Washer"]
        rack, spray = (washer.GetChild(n) for n in ("Rack", "Spray"))
        self._rack_home = local_frame(washer, "Rack")
        # The spray bearing rides on the underside of the sliding rack.
        for body in (rack, spray):
            start = local_frame(washer, body.GetName())[:3, 3] - (.001*opening, 0, 0)
            UsdGeom.XformCommonAPI(body).SetTranslate(Gf.Vec3d(*start))
        UsdGeom.XformCommonAPI(spray).SetRotate(Gf.Vec3f(0, 0, angle))
        self._radius = -1000*local_frame(spray, "Tip")[0, 3]
        self._half_height = 1000*local_frame(spray, "Top")[2, 3]
        self._depths = np.array([-1000*local_frame(self.objects[n], "Tip")[2, 3] for n in TOOLS])
        self._clasp = local_frame(self.objects[target], "Clasp")
        self._cells = np.stack([local_frame(rack, f"Cell{i}") for i in range(4)])
        self._pull = local_frame(rack, "Handle1" if outside > 0 else "Handle0")
        free = 3 if outside > 0 else 0
        self._free = self._cells[free]
        inner = 2 if inside > 0 else 1
        slots = [3-inner, 3-free, 3-free]
        slots[self._target] = inner
        # The handle's position and angle belong to the slot, not the blade.
        pair = seed // 2
        for key, slot in zip(TOOLS, slots):
            dx, dy = sample_xy(pair, f"wash.cell{slot}", 1.5, 2.)
            yaw = sample_uniform(pair, f"wash.cell{slot}.yaw", -3., 3.)
            arrange(self.objects[key], self.config.objects[key], dx_mm=dx-opening,
                    dy_mm=1000*self._cells[slot, 1, 3]+dy, yaw_deg=yaw)
        for key in BOWLS:
            dx, dy = sample_xy(pair, "wash."+key, 5.5, 13.)
            arrange(self.objects[key], self.config.objects[key], dx_mm=dx-opening, dy_mm=dy)
        for prim in (rack, spray, *(self.objects[n] for n in TOOLS+BOWLS)):
            report_contacts(prim)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._base = bodies["/World/Washer/Case"]
        self._rack, self._spray = bodies[RACK], bodies[SPRAY]
        self._items = [bodies["/World/"+n] for n in TOOLS+BOWLS]
        self._start = np.linalg.inv(body_pose(self._rack)) @ np.stack([body_pose(b) for b in self._items])
        self._contacts = [Contacts(simulation, "/World/"+n, RACK) for n in TOOLS+BOWLS]
        self._touch = Contacts(simulation, SPRAY, *("/World/"+n for n in TOOLS))
        self._drawer = Contacts(simulation, RACK)
        self._release = StableRelease(simulation, self.config.success, self._rack, *self._items)
        self._supported = np.zeros(len(self._items), dtype=bool)
        self._lifted = self._bumped = False
        self._turn = self._free_turn = 0.
        self._last = body_pose(self._spray)[:2, 0]
        self._failure = None

    def play_once(self, p):
        # The same inspection precedes either choice. The privileged pilot
        # gets measured poses here, not a blade identifier from the layout.
        p.look("under basket")
        positions = np.stack([p.pose(name) for name in TOOLS])
        blades = np.linalg.inv(p.pose("Washer/Spray")) @ positions
        blades[:, :3, 3] *= .001
        gaps = sweep_clearance(blades, self._depths, self._radius, self._half_height)
        target = TOOLS[np.argmin(gaps)]
        p.look("match handle")
        side = "L" if self._outside > 0 else "R"
        self._transfer(p, side, target)
        self._push_in(p, side)
        p.home(side, t=2.4)
        p.look("check clearance")
        self._check_spin(p)
        p.home("R", t=2.)
        p.hold(2.44, tag="watch a full turn")

    def _check_spin(self, p):
        """Nudge the free vane by its near end while the underside is visible."""
        pose = p.pose("Washer/Spray")
        # Approach the open space below the front rail nearly horizontally.
        # Coming in obliquely leaves room for the wrist beside the forearm.
        rot = p.rotation("z", 31) @ p.rotation("y", -85) @ p.vertical(87)
        xyz = pose[:3, 3] - 154*pose[:3, 0] - (0, 0, 2)
        start = xyz - [0, 38, 0]
        p.move("R", start + [-89, 0, -6], rot=rot, gap=1., t=2.4, tag="reach under rack")
        p.move("R", start, rot=rot, linear=True, t=.88, tag="beside bar")
        p.move("R", xyz - [0, 20, 0], rot=rot, linear=True, t=.4, wait=0., tag="touch vane")
        p.move("R", xyz + [0, 52, 0], rot=rot, linear=True, t=.40, wait=.04, tag="spin")
        p.move("R", start + [-89, 0, -8], rot=rot, linear=True, t=.72, tag="clear rotor")

    def _push_in(self, p, side):
        start = p.fixture("Washer/Rack", self._pull)[:3, 3]
        stop = p.fixture("Washer/Case", self._rack_home @ self._pull)[:3, 3]
        rot = p.rotation("y", -52) @ p.vertical(-90*self._outside)
        p.move(side, start + (-29, 0, 80), rot=rot, gap=6., t=2., tag="above pull")
        p.move(side, start + (-26, 0, 6), rot=rot, t=1., linear=True, tag="line up push")
        p.look("follow basket in")
        p.move(side, stop + (-20, 0, 6), rot=rot, t=2.68, wait=.24, linear=True, tag="rack in")
        p.move(side, stop + (-96, 0, 55), rot=rot, t=1., linear=True, tag="release rack")

    def _transfer(self, p, side, target):
        # Approach the two flats along the actual orientation of the handle.
        clasp = p.fixture(target, self._clasp)
        crossing = self._outside*clasp[1, 3] < 0
        grip = p.rotation("y", -60 if crossing else -48) @ p.vertical(0)
        setback = 8.
        rot = clasp[:3, :3] @ grip
        above = clasp[:3, 3] - setback*rot[:, 2] + [0, 0, 90]
        p.move(side, above, gap=44., rot=rot, t=2.32, tag="reach for spatula")
        clasp = p.fixture(target, self._clasp)
        rot = clasp[:3, :3] @ grip
        xyz = clasp[:3, 3] - setback*rot[:, 2]
        p.move(side, xyz, rot=rot, t=1., linear=True, tag="lower to handle")
        p.grip(side, 21.5, t=.48, tag="grasp handle")
        seat = p.fixture("Washer/Rack", self._free)
        p.move(side, xyz + [0, 0, 126], rot=rot, t=1.36, linear=True, tag="lift clear")
        if crossing:
            # Carry across the open strip just in front of the shorter spatula.
            p.move(side, xyz + [-32, 0, 126], rot=rot, t=.56, linear=True, tag="clear neighbour")
            p.guide(side, target, seat, (-32, 0, 126), 2.16, "pass in front")
        p.guide(side, target, seat, (0, 0, 126), .56 if crossing else 1.36, "carry to corner")
        p.guide(side, target, seat, (0, 0, 9), 1.44, "lower into corner")
        p.guide(side, target, seat, (0, 0, 0), .64, "seat shoulder")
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
        self._bumped |= bool(np.linalg.norm(touched.support, axis=1).max() > limits.contact_n)
        clearances = sweep_clearance(np.linalg.inv(rotor) @ items[:3], self._depths,
                                     self._radius, self._half_height)
        closed = bool(abs(opening) <= limits.closed_mm)
        clear = bool(clearances.min() >= limits.clearance_mm)
        now = rotor[:2, 0]
        delta = np.arctan2(self._last[0]*now[1] - self._last[1]*now[0], self._last @ now)
        self._last = now
        self._turn = self._turn + delta if clear and closed else 0.
        self._free_turn = max(self._free_turn, abs(self._turn))
        contacts = [c.read(limits.contact_n) for c in self._contacts]
        moved = 1000 * (relative[:, :3, 3] - self._start[:, :3, 3])
        self._lifted |= contacts[self._target].pinched and bool(moved[self._target, 2] >= limits.lift_mm)
        # Compare both ends of each blade, so tipping a neighbour while
        # leaving its shoulder in place also counts as disturbing it.
        tips = moved[:3] - (relative[:3, :3, 2] - self._start[:3, :3, 2])*self._depths[:, None]
        displacement = np.linalg.norm(moved, axis=1)
        displacement[:3] = np.maximum(displacement[:3], np.linalg.norm(tips, axis=1))
        other_motion = np.delete(displacement, self._target).max()
        if other_motion > limits.other_motion_mm:
            self._failure = "other_item_moved"
        at_end = 1000 * (relative[self._target, :3, 3] - self._free[:3, 3])
        seated = (np.abs(moved[:, 2]) < 1.) & (relative[:, 2, 2] > .996)
        in_end_slot = bool(seated[self._target] and np.all(np.abs(at_end[:2]) <= (5, 6)))
        hands_off = np.array([c.released for c in contacts])
        released = drawer.released and touched.released and bool(hands_off.all())
        support = np.array([c.support[0] @ tray[:3, 2] > limits.support_n for c in contacts])
        # A regrasp invalidates that item's support while the other dishes may sleep.
        self._supported = seated & hands_off & (self._supported | support)
        stable = self._release.update(
            placed=self._lifted and in_end_slot and released and clear and closed and bool(seated.all())
            and not self._failure,
            contact=self._supported.all(),
        )
        metrics = dict(opening_mm=opening, lifted=self._lifted, bumped=self._bumped, free=clear,
                       clearance_mm=clearances.min(), free_turn_deg=np.degrees(self._free_turn),
                       other_motion_mm=other_motion, stored=bool(seated.all()), in_end_slot=in_end_slot,
                       supported=bool(self._supported.all()),
                       released=released, stable_seconds=stable)
        return Outcome(stable >= limits.stable_s, metrics, self._failure)
