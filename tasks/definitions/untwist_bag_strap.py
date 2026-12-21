"""Straighten a flat shoulder strap and fasten its keyhole tab on the backpack."""

import numpy as np
from pydantic import Field, PositiveFloat
from scipy.spatial.transform import Rotation

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame
from tasks.core.base_task import report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm


class StrapLimits(Config):
    lift_mm: PositiveFloat
    contact_n: PositiveFloat
    support_n: PositiveFloat
    pack_motion_mm: PositiveFloat
    tab_motion_mm: PositiveFloat
    entry_mm: PositiveFloat
    slot_mm: PositiveFloat
    depth_mm: PositiveFloat
    angle_deg: float = Field(gt=0., lt=45.)
    local_twist_deg: float = Field(gt=0., lt=90.)
    total_twist_deg: float = Field(gt=0., lt=180.)
    net_twist_deg: float = Field(gt=0., lt=90.)
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class StrapConfig(WorkstationConfig):
    assets = {"Bag": "commuter_pack"}
    success: StrapLimits


def layout(seed):
    return (sample_choice(seed, "pack.turn", ("Left", "Right")),
            sample_choice(seed, "pack.path", ("Same", "Opposed")),
            sample_choice(seed, "pack.rest", ("Inside", "Outside")))


def placement(seed):
    """Place the tongue within the working hand's comfortable arc."""
    return (sample_choice(seed, "pack.depth", range(-18, 19, 6)),
            sample_choice(seed, "pack.yaw", range(-4, 5)))


def turn_direction(pack, first, second):
    """Read the height of the cream edge relative to the opposite edge at each fold."""
    up = pack[:3, 2]
    near_pad, near_tab = first[:3, 1] @ up, second[:3, 1] @ up
    # Two half turns in the same direction put the stripe high at one bend and low at the other.
    return (1 if near_pad > 0. else -1), bool(near_pad * near_tab < 0.)


def webbing(frames, limits):
    """Extract the twist about each seam's local X axis, ignoring pure bending."""
    relative = frames[:-1].transpose(0, 2, 1) @ frames[1:]
    angles = np.degrees(np.arctan2(relative[:, 2, 1] - relative[:, 1, 2],
                                   relative[:, 1, 1] + relative[:, 2, 2]))
    total, peak, net = float(abs(angles).sum()), float(abs(angles).max()), float(angles.sum())
    # Require the webbing to run continuously away from the shoulder, without folding back.
    forward = float((frames[1:-1, :, 0] @ frames[0, :, 0]).min())
    flat = (abs(net) <= limits.net_twist_deg and total <= limits.total_twist_deg and
            peak <= limits.local_twist_deg and forward > .3)
    return dict(flat=flat, total_twist_deg=total, net_twist_deg=net, local_twist_deg=peak, forward=forward)


def engagement(stud, tab, catch, limits):
    """The wide eye clears the cap. Only the narrow slot captures its underside."""
    relative = np.linalg.solve(tab, stud)
    x, y = relative[:2, 3] * 1000
    z = (tab[:3, 3] - stud[:3, 3]) @ stud[:3, 2] * 1000
    # The sheet metal is symmetric through its thickness. Either face can fit over
    # the stud, so measure the actual ribbon independently to catch a reversed tab.
    axis = min(relative[0, 0], abs(relative[2, 2]))
    angle = np.degrees(np.arccos(np.clip(axis, -1., 1.)))
    along = x - catch[0, 3] * 1000
    level = -.4 <= z <= limits.depth_mm and angle <= limits.angle_deg
    aperture = level and max(abs(x), abs(y)) <= limits.entry_mm
    seated = level and max(abs(along), abs(y)) <= limits.slot_mm
    return dict(aperture=bool(aperture), seated=bool(seated), along_mm=float(along),
                side_mm=float(y), height_mm=float(z), angle_deg=float(angle))


class UntwistBagStrap(BaseTask):
    Config = StrapConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.turn, self.pair, self.rest = layout(seed)
        bag = self.objects["Bag"]
        travel, yaw = placement(seed)
        # Slide along the strap and rotate the entire load around the shoulder.
        # Independent rectangular offsets would make the wrist hit its stop
        # during the half-turn or the approach to the stud.
        spec = self.config.objects["Bag"]
        reach = 1000*np.array(spec.position[:2]) - (-450., 300.)
        turn = Rotation.from_euler("z", yaw, degrees=True).as_matrix()[:2, :2]
        along = Rotation.from_euler("z", spec.yaw, degrees=True).as_matrix()[:2, 0]
        dx, dy = turn @ (reach + travel*along) - reach
        arrange(bag, spec, dx_mm=dx, dy_mm=dy, yaw_deg=yaw)
        select_variant(bag, "initial", self.turn + self.pair + self.rest)
        pack, tab = bag.GetChild("Pack"), bag.GetChild("Tab")
        self._stud = local_frame(pack, "Stud")
        self._pack_base = local_frame(pack, "Bounds")
        self._tab_base = local_frame(tab, "Bounds")
        self._grip = local_frame(tab, "Grip")
        self._catch = local_frame(tab, "Catch")
        report_contacts(tab)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._pack = bodies["/World/Bag/Pack"]
        self._tab = bodies["/World/Bag/Tab"]
        self._links = simulation.context.physics_sim_view.create_rigid_body_view("/World/Bag/Web*")
        # Tensor order is not guaranteed to follow the sewn path from shoulder to tab.
        paths = self._links.prim_paths
        self._order = np.argsort(paths)
        fold = len(paths) // 5
        self._folds = paths[self._order[fold]], paths[self._order[-1-fold]]
        self._start = body_pose(self._pack) @ self._pack_base
        self._start_z = (body_pose(self._tab) @ self._grip)[2, 3]
        self._failure = self._rest_pose = None
        self._lifted = self._threaded = False
        self._cap_load = 0.
        self._contacts = Contacts(simulation, "/World/Bag/Tab", "/World/Bag/Pack")
        self._release = StableRelease(simulation, self.config.success, self._pack)

    def _pinch(self, p, palm, prefix):
        """Approach the overhanging tongue along a radius from the working arm."""
        tongue = p.fixture("Bag/Tab", self._grip)
        pull = tongue[:3, 3]
        radial = pull - p.chains["L"].fixed[0, :3, 3]
        heading = p.rotation("z", np.degrees(np.arctan2(radial[1], radial[0])))
        approach = heading @ palm
        if prefix:
            # The tab tilts slightly as the first grip is released. Close normal
            # to the leather, keeping the radial approach tangent to it.
            normal = tongue[:3, 2]
            if normal @ approach[:, 1] < 0:
                normal = -normal
            along = np.cross(normal, approach[:, 2])
            along /= np.linalg.norm(along)
            approach = np.column_stack((along, normal, np.cross(along, normal)))
        grip = pull - 5.*approach[:, 2]
        p.move("L", grip - 28.*approach[:, 2], rot=approach, gap=22., t=2.64 if prefix else 2.08,
               tag=prefix+"beside tongue")
        p.move("L", grip, rot=approach, linear=True, t=.72, tag=prefix+"straddle tongue")
        p.grip("L", 7.8, t=.48, wait=.2, tag=prefix+"hold tongue")
        return heading

    def play_once(self, p):
        """Follow one edge, let opposing turns relax, or undo a full turn in two grips."""
        tab = "Bag/Tab"
        p.look("trace edge")
        pack = p.pose("Bag/Pack")
        sign, full_turn = turn_direction(pack, *(p.pose(path) for path in self._folds))
        facing = pack[:3, :3]
        palm = p.rotation("y", 90.)
        pinch = p.rotation("x", 90.*sign) @ palm
        flipped = p.rotation("x", -90.*sign) @ palm
        goal = p.fixture("Bag/Pack", self._stud)
        rest = p.pose(tab)
        high = goal[:3, 3] + facing @ (-63., 0., 87.)
        p.look("follow tongue")
        for index in range(2 if full_turn else 1):
            prefix = "again " if index else ""
            heading = self._pinch(p, pinch, prefix)
            if not full_turn:
                p.look("check webbing")
            p.move("L", high, rot=facing @ pinch, linear=True, t=1.6, wait=.48, tag=prefix+"raise strap")
            if not full_turn:
                p.hold(1.2, "relax")
                p.look("check stud")
                break
            p.move("L", high, rot=facing @ palm, linear=True, t=1.44, tag=prefix+"turn strap")
            if index:
                p.look("check stud")
            p.move("L", high, rot=facing @ flipped, linear=True, t=1.44, tag=prefix+"straighten")
            if not index:
                # Leave the plate on the pack while turning the wrist back for the second grip.
                p.look("check webbing")
                rest[:3, :3] = heading @ p.rotation("x", 180.)
                p.guide("L", tab, rest, (0., 0., -25.), 1.28, "clear stud")
                p.guide("L", tab, rest, (0., 0., 0.), .72, "rest tongue")
                p.grip("L", 22., t=.44, wait=.32, tag="release to turn")
                tcp = p.chains["L"].fk(p.current("L")[:6])
                p.move("L", tcp[:3, 3]-31.*heading[:, 0], rot=heading @ flipped, t=.68,
                       linear=True, tag="clear tongue")
        goal = p.fixture("Bag/Pack", self._stud)
        slide = -1000.*self._catch[0, 3]
        p.guide("L", tab, goal, (0., 0., 18.), 1.64, "align eye")
        p.guide("L", tab, goal, (0., 0., 1.2), .92, "pass cap")
        p.guide("L", tab, goal, (slide, 0., 1.2), 1.04, "engage stud")
        # A small upward tug loads the underside of the cap before letting go.
        p.guide("L", tab, goal, (slide+.8, 0., 3.5), .56, "test catch")
        p.guide("L", tab, goal, (slide+.8, 0., -.16), .48, "lay flat")
        p.grip("L", 22., t=.56, wait=.44, tag="release tongue")
        p.move("L", goal[:3, 3] - facing @ (102., 0., 0.), rot=facing @ (flipped if full_turn else pinch),
               linear=True, t=.92, tag="withdraw")

    def _evaluate(self):
        limits = self.config.success
        pack, tab = body_pose(self._pack), body_pose(self._tab)
        motion = corner_motion_mm(pack @ self._pack_base, self._start, (491, 340, 218))
        if motion > limits.pack_motion_mm:
            self._failure = "bag_moved"
        transforms = self._links.get_transforms().detach().cpu().numpy()
        links = Rotation.from_quat(transforms[self._order, 3:]).as_matrix()
        frames = np.concatenate((pack[None, :3, :3], links, tab[None, :3, :3]))
        metrics = webbing(frames, limits)
        metrics.update(engagement(pack @ self._stud, tab, self._catch, limits))
        contact = self._contacts.read(limits.contact_n)
        lift = ((tab @ self._grip)[2, 3] - self._start_z) * 1000
        if contact.pinched and lift >= limits.lift_mm:
            self._lifted = True
        if self._lifted and metrics["aperture"]:
            self._threaded = True
        if self._threaded and metrics["seated"] and contact.pinched:
            self._cap_load = max(self._cap_load, -float(contact.support[0] @ pack[:3, 2]))
        placed = self._threaded and metrics["flat"] and metrics["seated"] and contact.released
        # Bound drift from one reference, including when sleeping contacts stop reporting forces.
        base = tab @ self._tab_base
        if not placed:
            self._rest_pose = None
        elif self._rest_pose is None:
            self._rest_pose = base
        drift = 0. if self._rest_pose is None else corner_motion_mm(base, self._rest_pose, (114, 40, 10))
        if drift > limits.tab_motion_mm:
            placed = False
            self._rest_pose = None
        support = float(np.linalg.norm(contact.support[0]))
        elapsed = self._release.update(placed=placed, contact=support >= limits.support_n)
        metrics.update(turn=self.turn, pair=self.pair, rest=self.rest, pack_motion_mm=motion, lifted=self._lifted,
                       threaded=self._threaded, released=contact.released, supported=self._release.supported,
                       tab_drift_mm=drift, support_n=support, peak_cap_load_n=self._cap_load,
                       stable_seconds=elapsed)
        return Outcome(self._failure is None and elapsed >= limits.stable_s, metrics, self._failure)
