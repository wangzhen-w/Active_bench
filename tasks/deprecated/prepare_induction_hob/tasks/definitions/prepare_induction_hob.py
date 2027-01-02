"""Choose a pot for a single-zone induction hob from two drying on tilted stands."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


POTS = ("Left", "Right")
STANDS = ("LeftStand", "RightStand")
FIXTURES = {"Hob": (220, 184, 56), **dict.fromkeys(STANDS, (232, 126, 125))}
TABLE = "Table/tabletop"
PAN_SIZE = (136, 243, 62)
SIZES = {**FIXTURES, **dict.fromkeys(POTS, PAN_SIZE), "Magnet": (62, 32, 36)}
HALF_TURN = np.diag([-1., -1., 1., 1.])
# Equal area samples of the 116 mm steel footprint for the hob's pan detector.
_A = np.arange(16)*np.pi/8
_R = .058*np.sqrt((np.arange(4)+.5)/4)
_FOOT = np.stack([np.outer(_R, f(_A)).ravel() for f in (np.cos, np.sin)])


class Limits(Config):
    contact_n: PositiveFloat
    pot_load_n: PositiveFloat
    magnet_load_n: PositiveFloat
    fixture_load_n: PositiveFloat
    stand_mm: PositiveFloat
    centre_mm: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: PositiveFloat
    fixture_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class CookerConfig(WorkstationConfig):
    assets = {"Hob": "induction_hob", "Magnet": "cheese_magnet", **dict.fromkeys(POTS, "mini_casserole"),
              **dict.fromkeys(STANDS, "pan_drainer")}
    success: Limits


def layout(seed):
    offsets = tuple(sample_xy(seed, name, x, y) for name, x, y in (
        ("drain.left", 6, 3), ("drain.right", 6, 3), ("hob", 6, 4), ("souvenir", 9, 11)))
    return LayoutKey(sample_choice(seed, "magnet.tray", POTS), sample_choice(seed, "pan.cap", POTS), offsets)


def attraction(centre):
    """Estimated pull, in N, towards the closest point on the thin steel disc. Inputs in metres.

    The dipole centre is 1.5 mm inside the ferrite. Soften the close-range falloff and
    taper the negligible tail, keeping a magnet at rest on the tray out of range.
    """
    radius = np.hypot(*centre[:2])
    d = -centre.copy()
    d[:2] *= max(0., 1.-.058/max(radius, .058))
    d[2] += min(.0006, max(0., centre[2]))
    dist = np.linalg.norm(d)
    gap = max(0., dist-.0015)
    strength = 2.1*(1.+gap/.006)**-3 * min(1., max(0., (.026-gap)/.008))
    return strength*d/max(dist, .0001)


def coupling(relative):
    """A low-power coil senses nearby ferromagnetic area, even before the pan settles."""
    if abs(relative[2, 3]) > .07:
        return 0.
    xyz = relative[:3, 3:4] + relative[:3, :2] @ _FOOT
    near = np.clip(1.-abs(xyz[2])/.009, 0., 1.)
    return float(relative[2, 2]**2*np.mean(near*(np.hypot(*xyz[:2]) < .062)))


def on_zone(relative, limits):
    x, y, z = relative[:3, 3]*1000
    r = float(np.hypot(x, y))
    angle = tilt_deg(relative)
    valid = r <= limits.centre_mm and abs(z) <= limits.height_mm and angle <= limits.tilt_deg
    return bool(valid), dict(centre_mm=r, height_mm=float(z), tilt_deg=angle)


def on_tray(relative, vertices):
    """Allow any face of the wedge to rest on the liner, clear of the raised rim."""
    points = vertices @ relative[:3, :3].T + relative[:3, 3]
    return bool(np.all(np.max(abs(points[:, :2]), axis=0) < (.111, .058)) and abs(points[:, 2].min()) < .0012)


class PrepareInductionHob(BaseTask):
    Config = CookerConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        key = layout(seed)
        self._pot = key.variant
        self._other = next(name for name in POTS if name != self._pot)
        self._initial_support = {}
        for pot, (x, y) in zip(POTS, key.offsets_mm[:2], strict=True):
            for name in (pot, pot+"Stand"):
                arrange(self.objects[name], self.config.objects[name], dx_mm=x, dy_mm=y)
            UsdGeom.XformCommonAPI(self.objects[pot]).SetRotate(Gf.Vec3f(0., 40., 0.))
            if pot == key.setting:
                dx, dy = key.offsets_mm[3]
                arrange(self.objects["Magnet"], self.config.objects["Magnet"], dx_mm=x+dx,
                        dy_mm=y+dy+1000.*self.config.objects[pot].position[1])
        x, y = key.offsets_mm[2]
        arrange(self.objects["Hob"], self.config.objects["Hob"], dx_mm=x, dy_mm=y)
        for prim in self.objects.values():
            report_contacts(prim)
        cheese = self.objects["Magnet"]
        self._pole = local_frame(cheese, "Pole")[:3, 3]
        self._dipole = local_frame(cheese, "DiscCentre")[:3, 3]
        vertices = []
        for prim in cheese.GetChild("Collision").GetChildren():
            mesh = UsdGeom.Mesh(prim)
            transform = np.asarray(mesh.GetLocalTransformation())
            vertices.append(np.asarray(mesh.GetPointsAttr().Get()) @ transform[:3, :3] + transform[3, :3])
        self._vertices = np.concatenate(vertices)
        self._seats = {**dict.fromkeys(FIXTURES, TABLE), **{k: k+"Stand" for k in POTS},
                       "Magnet": key.setting+"Stand"}
        self._zone = local_frame(self.objects["Hob"], "Zone")
        self._tray = local_frame(self.objects["LeftStand"], "Tray")
        self._pilot = stage.GetAttributeAtPath("/World/Hob/Looks/Indicator/Surface.inputs:emissiveColor")

    def _bind(self, simulation):
        self._body = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}

    def settle(self, simulation, steps):
        import torch

        self._bind(simulation)
        self._loads = [self._body[k].root_physx_view for k in ("Magnet", self._pot)]
        self._index = torch.zeros(1, dtype=torch.int32, device=self._loads[0].get_transforms().device)
        # Untouched items can already be asleep when the episode opens. Record the
        # actual weight observed on each of their supports before PhysX stops reporting it.
        seats = {k: Contacts(simulation, "/World/"+k, "/World/"+station) for k, station in self._seats.items()}
        for _ in range(steps):
            self.before_step()
            simulation.step()
            for k, sensor in seats.items():
                load = float(sensor.read(self.config.success.contact_n).support[0, 2])
                if load:
                    self._initial_support[k, self._seats[k]] = load

    def before_step(self):
        """Apply equal and opposite pulls. Gravity, contact and friction determine retention."""
        import torch

        pan = body_pose(self._body[self._pot])
        magnet = body_pose(self._body["Magnet"])
        centre = magnet[:3, 3] + magnet[:3, :3] @ self._dipole
        local = (centre-pan[:3, 3]) @ pan[:3, :3]
        if abs(local[2]) > .03:
            return
        force = pan[:3, :3] @ attraction(local)
        if np.any(force):
            load = torch.as_tensor(force[None], dtype=torch.float32, device=self._index.device)
            point = torch.as_tensor(centre[None], dtype=torch.float32, device=self._index.device)
            for view, data in zip(self._loads, (load, -load), strict=True):
                view.apply_forces_and_torques_at_position(force_data=data, torque_data=None, position_data=point,
                                                          indices=self._index, is_global=True)

    def _reset(self, simulation):
        self._bind(simulation)
        self._start = {k: body_pose(b) for k, b in self._body.items()}
        self._filters = {k: (TABLE,) if k in FIXTURES else tuple(n for n in self.objects if n != k)
                         for k in self.objects}
        self._contacts = {k: Contacts(simulation, "/World/"+k, *("/World/"+n for n in names))
                          for k, names in self._filters.items()}
        self._stand_pose = np.linalg.solve(self._start[self._other+"Stand"], self._start[self._other])
        self._release = StableRelease(simulation, self.config.success, *self._body.values())
        self._supported = {pair: self._start[pair[0]] for pair, load in self._initial_support.items()
                           if load >= self._minimum(pair[0])}
        self._lit = False
        self._pilot.Set((0., 0., 0.))

    def _minimum(self, name):
        limits = self.config.success
        if name in FIXTURES:
            return limits.fixture_load_n
        return limits.magnet_load_n if name == "Magnet" else limits.pot_load_n

    def _loaded(self, name, support, aligned, state, poses):
        """Require a measured upward load and reject shared support or a helping hand."""
        pair = name, support
        previous = self._supported.pop(pair, None)
        if not aligned or not state.released:
            return False
        index = self._filters[name].index(support)
        if np.any(np.linalg.norm(np.delete(state.support, index, axis=0), axis=1) > self.config.success.contact_n):
            return False
        if state.support[index, 2] >= self._minimum(name):
            self._supported[pair] = poses[name]
        elif previous is not None and not state.support.any():
            # Keep a sleeping contact only as long as the supported body hasn't moved.
            if corner_motion_mm(poses[name], previous, SIZES[name]) < .1:
                self._supported[pair] = previous
        return pair in self._supported

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(b) for k, b in self._body.items()}
        zone = poses["Hob"] @ self._zone
        relative = np.linalg.solve(zone, poses[self._pot])
        detected = coupling(relative) >= .52
        if detected != self._lit:
            self._pilot.Set((.06, 3.2, 1.1) if detected else (0., 0., 0.))
            self._lit = detected
        centred, metrics = on_zone(relative, limits)
        states = {k: c.read(limits.contact_n) for k, c in self._contacts.items()}
        motion = {k: corner_motion_mm(poses[k], self._start[k], size) for k, size in FIXTURES.items()}

        seated = self._loaded(self._pot, "Hob", centred, states[self._pot], poses)
        stand = self._other+"Stand"
        seat = poses[stand] @ self._stand_pose
        # The two side grips are interchangeable when returning the unused pot.
        travel = min(corner_motion_mm(poses[self._other], ref, PAN_SIZE) for ref in (seat, seat @ HALF_TURN))
        stored = self._loaded(self._other, stand, travel <= limits.stand_mm, states[self._other], poses)
        trays = []
        for s in STANDS:
            aligned = on_tray(np.linalg.solve(poses[s] @ self._tray, poses["Magnet"]), self._vertices)
            trays.append(self._loaded("Magnet", s, aligned, states["Magnet"], poses))
        supports = [self._loaded(k, TABLE, motion[k] < limits.fixture_mm, states[k], poses) for k in FIXTURES]
        released = all(c.released for c in states.values())
        placed = seated and stored and any(trays) and released and all(supports)
        seconds = self._release.update(placed=placed, contact=placed)
        metrics.update(detected=detected, seated=seated, other_stored=stored, magnet_stored=any(trays),
                       fixtures_supported=all(supports), fixture_motion_mm=max(motion.values()), other_motion_mm=travel,
                       released=released, stable_s=seconds)
        return Outcome(seconds >= limits.stable_s, metrics)

    def _magnet_pickup(self, p, straight, gap):
        """Aim for the thick end of the wedge. It can spin as it lands in the tray."""
        magnet = p.pose("Magnet")
        centre = magnet[:3, 3]
        offset = [-21., 0., 21.]
        if 1000*np.max(abs(self._vertices @ magnet[1, :3])) <= gap/2:
            return centre + offset, straight, straight

        # At glass height the open fingers reach 83 mm behind the magnet
        # and 62 mm to either side. Grasp higher if turning would hit the hob.
        back = centre[1] - 83*magnet[1, 0]
        if abs(back-p.pose("Hob")[1, 3]) < FIXTURES["Hob"][1]/2 + 62*abs(magnet[1, 1]):
            return centre + [-24., 0., 28.], straight, straight

        # Keep the wrist clear of the sloped pan and square the wedge on the lift.
        turn = p.rotation("z", np.degrees(np.arctan2(magnet[1, 0], magnet[0, 0])))
        lift = p.rotation("y", -52) @ p.vertical(0)
        return centre + turn @ offset, turn @ lift, lift

    def _find_pot(self, p):
        rest = p.pose("Magnet")
        first, second = sorted(POTS, key=lambda k: abs(p.pose(k)[1, 3]-rest[1, 3]))
        hand = first[0]
        rot = p.rotation("y", -48) @ p.vertical(0)
        p.look("on the drainer")
        gap = 49.
        for i, pot in enumerate((first, second)):
            xyz, reach, lift = self._magnet_pickup(p, rot, gap)
            p.move(hand, xyz+[-38, 0, 62], rot=reach, gap=gap, t=2.52 if not i else .9, tag="approach magnet")
            if not i:
                p.look("near "+first)
            p.move(hand, xyz, rot=reach, t=.96, linear=True, tag="reach magnet")
            p.grip(hand, 27.4, tag="take magnet")
            if i:
                p.look("across to "+second)
            p.move(hand, xyz+[-39., 0., 76.], rot=lift, t=1.08, linear=True, tag="raise magnet")
            target = np.eye(4)
            target[:3, 3] = p.pose(pot)[:3, 3] - (30. if i else 43.)*p.pose(pot)[:3, 0] - self._pole*1000.
            if i:
                target[1, 3] -= np.sign(target[1, 3])*24.
            p.guide(hand, "Magnet", target, [-38, 0, -7], 2.2 if i else .94, "face "+pot)
            p.guide(hand, "Magnet", target, [-.65, 0, 0], .96, "touch "+pot)
            p.grip(hand, 49., t=.36, wait=.2, tag="let go "+pot)
            at = p.chains[hand].fk(p.current(hand)[:6])
            free = at[:3, 3]+[-39., 0., -11.]
            p.move(hand, free, rot=rot, t=.72, linear=True, tag="clear "+pot)
            # Move the empty fingers out of the side view before reading the result.
            if i:
                aside = free + [-13., -np.sign(free[1])*115., 7.]
                p.move(hand, aside, rot=rot, t=1.04, linear=True, tag="show base")
            p.hold(.68, "watch "+pot)
            if p.pose("Magnet")[2, 3] > target[2, 3]-10.:
                if i:
                    p.move(hand, free, rot=rot, t=1.04, linear=True, tag="return fingers")
                pull = p.pose("Magnet")[:3, 3] + [-21., 0., 21.]
                p.move(hand, pull, rot=rot, t=.96, linear=True, tag="reach attached magnet")
                p.grip(hand, 27.4, tag="hold magnet")
                p.move(hand, pull+[-39., 0., -9.], rot=rot, t=.96, linear=True, tag="peel off")
                if i:
                    p.look("back to "+first)
                p.guide(hand, "Magnet", rest, [-4., 0., 61.], 2.2 if i else .84, "over tray")
                p.guide(hand, "Magnet", rest, [0., 0., 1.5], .88, "set on tray")
                p.look("leave "+first)
                p.grip(hand, 50., tag="release magnet")
                p.move(hand, rest[:3, 3]+[-25, 0, 92], rot=rot, linear=True, t=1., tag="clear tray")
                p.home(hand, t=2.18)
                return pot
        raise RuntimeError("Neither base held the fridge magnet")

    def play_once(self, p):
        """The first release decides whether to try the second pot. Turn the chosen pot by both ears."""
        pot = self._find_pot(p)
        hands = {"L": 1, "R": -1}
        centre = p.pose(pot)[:3, 3]+p.pose(pot)[:3, 2]*43
        zone = p.fixture("Hob", self._zone)[:3, 3]

        def grasp(gap, name):
            p.interpolate({k: np.r_[p.current(k)[:6], gap/88] for k in hands}, t=.44, wait=.16, tag=name)

        def goals(location, pitch, opening=None):
            result = {}
            for k, s in hands.items():
                a = p.current(k)
                pos = location + [0., 100.*s, 0.]
                rot = p.rotation("y", pitch) @ p.vertical(-90*s) @ p.rotation("y", -32)
                q = p.chains[k].solve(pos, -90*s, seed=a[:6], rot=rot, continuous=opening is None)
                result[k] = np.r_[q, a[6] if opening is None else opening/88.]
            return result

        def carry(location, pitch, t, tag):
            from env.motion.motion import smoothstep

            nonlocal start, angle
            steps = round(t/p.dt)
            for u in smoothstep(np.arange(1, steps+1)/steps):
                p.step(**goals((1-u)*start+u*location, (1-u)*angle+u*pitch))
            p.hold(.16, tag)
            start, angle = location, pitch

        p.look("take both grips")
        start = centre + [-7., 0., 40.]
        angle = -12.
        p.interpolate(goals(start, angle, 49.), t=2.84, wait=.16, tag="approach handles")
        carry(centre, -5, .96, "reach handles")
        grasp(23.4, "hold handles")
        carry(centre+[-4., 0., 43.], -12, 1.14, "clear stand")
        carry(np.array([-99., centre[1]*.76, 198.]), -22, 1.32, "turn pot")
        carry(zone+[16., 0., 116.], -40, 2.28, "over hob")
        carry(zone+[0., 0., 76.], -45, 1.24, "level pan")
        correction = zone-p.pose(pot)[:3, 3]
        carry(start+correction+[0., 0., 1.8], -45, 1., "lower onto glass")
        grasp(46, "let go pot")
        carry(start+[-30., 0., 32.], -45, .96, "withdraw fingers")
        carry(start+[15., 0., 42.], -32, 1.32, "clear hob")
        p.look("check ring")
        p.interpolate({k: np.r_[p.chains[k].home, 0.] for k in hands}, t=2.64, wait=.5, tag="check the hob")
