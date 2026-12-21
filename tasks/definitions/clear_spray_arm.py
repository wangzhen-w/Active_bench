"""Give a real rotating spray arm clearance while keeping the cutlery in the rack."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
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
    """Vary the load, parked vane and how far the basket has been pulled out."""
    return (sample_choice(seed, "wash.utensil", (-1, 1)),
            sample_choice(seed, "wash.free", (-1, 1)),
            sample_choice(seed, "wash.angle", (-9, -3, 3, 9)),
            sample_choice(seed, "wash.opening", (72, 76, 80, 84)))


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
        inside, outside, angle, opening = layout(seed)
        self._inside, self._outside = inside, outside
        washer = self.objects["Washer"]
        rack, spray = (washer.GetChild(n) for n in ("Rack", "Spray"))
        self._rack_home = local_frame(washer, "Rack")
        start = self._rack_home[:3, 3] - (.001*opening, 0, 0)
        UsdGeom.XformCommonAPI(rack).SetTranslate(Gf.Vec3d(*start))
        self._cells = np.stack([local_frame(rack, f"Cell{i}") for i in range(4)])
        free = 3 if outside > 0 else 0
        self._free = self._cells[free]
        self._pull = local_frame(rack, "Handle1" if outside > 0 else "Handle0")
        self._radius = -1000*local_frame(spray, "Tip")[0, 3]
        self._half_height = -1000*local_frame(spray, "Bottom")[2, 3]
        self._heights = np.array([1000*local_frame(self.objects[n], "Top")[2, 3] for n in TOOLS])
        self._clasp = local_frame(self.objects["Spatula"], "Clasp")
        UsdGeom.XformCommonAPI(spray).SetRotate(Gf.Vec3f(0, 0, angle))
        inner = 2 if inside > 0 else 1
        for key, slot in zip(TOOLS, (inner, 3-inner, 3-free)):
            dx, dy = sample_xy(seed, "wash."+key, 1.5, 2.)
            yaw = sample_uniform(seed, "wash."+key+".yaw", -3., 3.)
            arrange(self.objects[key], self.config.objects[key], dx_mm=dx-opening,
                    dy_mm=1000*self._cells[slot, 1, 3]+dy, yaw_deg=yaw)
        for key in BOWLS:
            dx, dy = sample_xy(seed, "wash."+key, 5.5, 13.)
            arrange(self.objects[key], self.config.objects[key], dx_mm=dx-opening, dy_mm=dy)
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
        suffix = "" if self._inside < 0 else " left"
        # Compare both tools to the underside of the spray bar before moving the load.
        p.look("compare handles" + suffix)
        p.look("spray height" + suffix)
        p.hold(2.6, tag="inspect clearance")
        p.look("find cutlery basket" + suffix)
        side = "L" if self._outside > 0 else "R"
        self._pull_out(p, side, "follow basket out" + suffix)
        self._transfer(p, side)
        self._push_in(p, side, "follow basket in" + suffix)
        p.look("watch spray arm" + suffix)
        p.home(side, t=2.6)
        probe = "L" if self._inside < 0 else "R"
        self._check_spin(p, probe)
        p.home(probe, t=2.28)
        p.hold(2.4, tag="watch a full turn")

    def _check_spin(self, p, side):
        """Only touch the rotor for the final check with the basket back inside."""
        pose = p.pose("Washer/Spray")
        # Follow the parked blade with a slight lead so the pad meets
        # its flat side before reaching the rounded tip.
        jaws = p.vertical(87*self._inside)
        frame = pose[:3, :3] @ p.rotation("z", 10*self._inside)
        # The left wrist passes close to the forearm when pointing forward.
        # Back out 3 mm and use a shallower pitch in that part of the reach.
        shallow = side == "L" and frame[0, 0] > np.cos(np.radians(15))
        pitch, radius = (64, 157) if shallow else (67, 154)
        rot = frame @ p.rotation("y", -pitch) @ jaws
        approach = frame @ p.rotation("y", 4-pitch) @ jaws
        xyz = pose[:3, 3] - radius*pose[:3, 0]
        d = self._inside*np.array([0, 1., 0])
        start = xyz - 38*d
        p.move(side, start + [-94, 0, -14], rot=approach, gap=1., t=2.4, tag="reach in")
        p.move(side, start, rot=rot, linear=True, t=.88, tag="beside bar")
        p.move(side, xyz - 20*d, rot=rot, linear=True, t=.4, wait=0., tag="touch vane")
        p.move(side, xyz + 44*d, rot=rot, linear=True, t=.48, wait=.04, tag="spin")
        p.move(side, start + [-106, 0, -20], rot=approach, linear=True, t=.72, tag="clear rotor")

    def _pull_out(self, p, side, view):
        # The inner finger drops through the open loop. Both pads close on
        # the narrow dimension, normal to the direction of rack travel.
        rot = p.vertical(-90*self._outside)
        # Grip the outer half to give the wrist room beside the tall utensil.
        offset = np.array([0., 14*self._outside, 4])
        start = p.fixture("Washer/Rack", self._pull)[:3, 3] + offset
        stop = p.fixture("Washer/Case", self._rack_home @ self._pull)[:3, 3] + offset - (222, 0, 0)
        approach = p.rotation("y", -18) @ rot
        p.move(side, start + (-31, 0, 71), rot=approach, gap=32., t=2.84, tag="reach for pull")
        p.move(side, start, rot=rot, t=1.24, linear=True, tag="through handle")
        p.grip(side, 14., t=.44, tag="grasp pull")
        p.look(view)
        p.move(side, stop, rot=rot, t=2.48, wait=.20, linear=True, tag="rack out")
        p.grip(side, 32., t=.36, tag="release pull")
        p.move(side, stop + (0, 0, 58), rot=rot, t=.84, linear=True, tag="clear pull")
        p.move(side, stop + (-20, 0, 200), rot=approach, t=1.32, linear=True, tag="above rack")

    def _push_in(self, p, side, view):
        # Press the front of the bar to seat the basket under the cabinet.
        start = p.fixture("Washer/Rack", self._pull)[:3, 3]
        stop = p.fixture("Washer/Case", self._rack_home @ self._pull)[:3, 3]
        rot = p.rotation("y", -31) @ p.vertical(-90*self._outside)
        p.move(side, start + (-29, 0, 129), rot=rot, gap=6., t=1.96, tag="above pull")
        p.move(side, start + (-26, 0, 6), rot=rot, t=1.4, linear=True, tag="line up push")
        p.look(view)
        p.move(side, stop + (-18, 0, 6), rot=rot, t=2.68, wait=.24, linear=True, tag="rack in")
        p.move(side, stop + (-96, 0, 55), rot=rot, t=1., linear=True, tag="release rack")

    def _transfer(self, p, side):
        # Approach the two flats along the actual orientation of the handle in the rack.
        clasp = p.fixture("Spatula", self._clasp)
        # Keep the wrist clear of the forearm when lowering into the outer pocket.
        grip = p.rotation("y", -54) @ p.vertical(0)
        # Keep the load near the fingertips as the parallel faces close.
        setback = 8.0
        rot = clasp[:3, :3] @ grip
        above = clasp[:3, 3] - setback*rot[:, 2] + [0, 0, 90]
        p.move(side, above, gap=44., rot=rot, t=1.56, tag="reach for spatula")
        clasp = p.fixture("Spatula", self._clasp)
        rot = clasp[:3, :3] @ grip
        xyz = clasp[:3, 3] - setback*rot[:, 2]
        p.move(side, xyz, rot=rot, t=1., linear=True, tag="lower to handle")
        p.grip(side, 21.5, t=.48, tag="grasp handle")
        seat = p.fixture("Washer/Rack", self._free)
        p.move(side, xyz + [0, 0, 184], rot=rot, t=1.76, linear=True, tag="lift clear")
        p.guide(side, "Spatula", seat, (0, 0, 184), 1.84, "carry to corner")
        # Recheck the loaded grasp at the bottom of the pocket. Seat the
        # silicone edge slowly before opening the fingers.
        p.guide(side, "Spatula", seat, (0, 0, 9), 1.64, "lower into corner")
        p.guide(side, "Spatula", seat, (0, 0, 0), .64, "seat blade")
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
        hands_off = np.array([c.released for c in contacts])
        released = drawer.released and touched.released and bool(hands_off.all())
        support = np.array([c.support[0] @ tray[:3, 2] > limits.support_n for c in contacts])
        # A regrasp invalidates that item's support while the other dishes may sleep.
        self._supported = placed & hands_off & (self._supported | support)
        stable = self._release.update(placed=released and clear and closed and placed.all(),
                                      contact=self._supported.all())
        metrics = dict(opening_mm=opening, opened=self._opened, bumped=self._bumped, free=clear,
                       clearance_mm=clearances.min(), free_turn_deg=np.degrees(self._free_turn),
                       stored=bool(placed.all()), supported=bool(self._supported.all()),
                       released=released, stable_seconds=stable)
        return Outcome(stable >= limits.stable_s, metrics)
