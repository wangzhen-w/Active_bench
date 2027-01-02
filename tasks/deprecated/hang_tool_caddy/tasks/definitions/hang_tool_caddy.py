"""Balance a tool caddy with a spare battery and hang it by its pivoting loop."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg

ENDS = ("Left", "Right")
BASKET = "Caddy/Basket"
HANDLE = "Caddy/Grip"


class CaddyLimits(Config):
    contact_n: PositiveFloat
    pack_support_n: PositiveFloat
    peg_support_n: PositiveFloat
    lift_mm: PositiveFloat
    edge_tolerance_mm: PositiveFloat
    peg_mm: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: float = Field(gt=0, lt=45)
    stand_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class CaddyConfig(WorkstationConfig):
    assets = {"Caddy": "swing_tool_caddy", "Stand": "bench_peg_stand", "Pack": "cordless_tool_pack"}
    success: CaddyLimits


def packed_end(seed):
    return sample_choice(seed, "caddy.packed", ENDS)


def yaw(pose):
    return np.degrees(np.arctan2(pose[1, 0], pose[0, 0]))


class HangToolCaddy(BaseTask):
    Config = CaddyConfig

    @staticmethod
    def layout_key(seed):
        offsets = tuple(sample_xy(seed, "caddy.position."+name, 4. if name == "Pack" else 5., 5.)
                        for name in CaddyConfig.assets)
        return LayoutKey(setting=None, variant=packed_end(seed), offsets_mm=offsets)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        self.packed = layout.variant
        for key, (dx, dy) in zip(CaddyConfig.assets, layout.offsets_mm, strict=True):
            prim = self.objects[key]
            angle = sample_uniform(seed, "caddy.heading."+key, -2., 2.)
            arrange(prim, self.config.objects[key], dx_mm=dx, dy_mm=dy, yaw_deg=angle)
            if key != "Caddy":
                report_contacts(prim)
        basket = self.objects["Caddy"].GetChild("Basket")
        loop = self.objects["Caddy"].GetChild("Grip")
        select_variant(basket, "PackedAt", self.packed)
        report_contacts(basket)
        report_contacts(loop)
        self._pockets = {end: local_frame(basket, end) for end in ENDS}
        self._hold = local_frame(loop, "Hold")
        self._face = local_frame(loop, "HangingFace")
        self._peg = local_frame(self.objects["Stand"], "Peg")

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._bodies = {k: bodies["/World/"+k] for k in (BASKET, HANDLE, "Pack", "Stand")}
        self._home = {k: body_pose(b) for k, b in self._bodies.items()}
        self._handle = Contacts(simulation, "/World/"+HANDLE, "/World/Stand")
        self._battery = Contacts(simulation, "/World/Pack", "/World/"+BASKET)
        self._others = [Contacts(simulation, "/World/"+k) for k in (BASKET, "Stand")]
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values(), speed_window_s=.08)
        self._lifted = self._picked = False
        self._motion = 0.

    def _evaluate(self):
        limits = self.config.success
        tray, handle, pack, stand = (body_pose(self._bodies[k]) for k in (BASKET, HANDLE, "Pack", "Stand"))
        hook = self._handle.read(limits.contact_n)
        battery = self._battery.read(limits.contact_n)
        self._motion = max(self._motion, corner_motion_mm(stand, self._home["Stand"], (150., 154., 203.)))
        self._lifted |= bool(hook.pinched and 1000.*(handle[2, 3]-self._home[HANDLE][2, 3]) >= limits.lift_mm)
        self._picked |= bool(battery.pinched and 1000.*(pack[2, 3]-self._home["Pack"][2, 3]) >= limits.lift_mm)
        pocket = next(end for end in ENDS if end != self.packed)
        local = np.linalg.solve(tray @ self._pockets[pocket], pack)
        offset = float(1000.*np.linalg.norm(local[:2, 3]))
        # The 50 x 32 mm pack can slide further along the axle than across the
        # 78 x 47.5 mm pocket. Test its rotated footprint against the actual walls.
        reach = np.abs(local[:2, 3]) * 1000. + np.abs(local[:2, :2]) @ (25., 16.)
        inside = bool(np.all(reach <= np.array([39., 23.75]) + limits.edge_tolerance_mm))
        seated = (inside and abs(1000.*float(local[2, 3])) <= limits.height_mm
                  and tilt_deg(local) <= limits.tilt_deg)
        peg = np.linalg.solve(stand @ self._peg, handle @ self._face)
        error = float(1000.*np.linalg.norm(peg[:2, 3]))
        height = float(1000.*peg[2, 3])
        tilt = tilt_deg(tray)
        hung = error <= limits.peg_mm and abs(height) <= limits.height_mm and tilt <= limits.tilt_deg
        released = (hook.released and battery.released
                    and all(item.read(limits.contact_n).released for item in self._others))
        placed = self._lifted and self._picked and seated and hung and released and self._motion <= limits.stand_motion_mm
        # Both interfaces must be bearing weight after the gripper lets go.
        support = (battery.support[0] @ tray[:3, 2] >= limits.pack_support_n
                   and hook.support[0] @ stand[:3, 2] >= limits.peg_support_n)
        stable = self._release.update(placed=placed, contact=support)
        metrics = dict(pocket=pocket, picked=self._picked, lifted=self._lifted, released=released,
                       supported=self._release.supported, seated=seated, hung=hung, tilt_deg=tilt,
                       offset_mm=offset, peg_error_mm=error, peg_height_mm=height,
                       stand_motion_mm=self._motion, stable_seconds=stable)
        return Outcome(stable >= limits.stable_s, metrics)

    def _hoist(self, p, height):
        point = p.fixture(HANDLE, self._hold)[:3, 3]
        rot = p.rotation("z", yaw(p.pose(HANDLE))) @ p.rotation("y", -40.) @ p.vertical(0.)
        p.pick("L", HANDLE, point-p.pose(HANDLE)[:3, 3], rot, 66., 50.6, height)
        return point, rot

    def play_once(self, p):
        p.look("weigh")
        point, rot = self._hoist(p, 212.)
        p.hold(.64, "weigh caddy")
        # The underside is closed. Compare the two rim heights while suspended.
        heights = {end: p.fixture(BASKET, pocket)[2, 3] for end, pocket in self._pockets.items()}
        light = max(heights, key=heights.get)
        p.move("L", point, rot=rot, linear=True, t=1.32, wait=.32, tag="set down")
        p.grip("L", 66., t=.44, wait=.36, tag="free loop")
        p.move("L", point+(0., 0., 64.), rot=rot, linear=True, t=.84, tag="clear loop")
        p.home("L", t=2.4)
        p.look("pockets")

        # Approach the chosen pocket from the front to clear the central loop.
        # Cross the centre line so the wrist camera faces out of the tray.
        side, sign = ("R", 1.) if light == "Left" else ("L", -1.)
        angle = 90.*sign
        rot = p.vertical(yaw(p.pose("Pack"))+angle)
        pack = p.pose("Pack")[:3, 3]
        # Enter via the front instead of sweeping the jaws over the handle.
        front = (pack[0], 0., 126.)
        above = (*pack[:2], 95.)
        p.move(side, front, rot=rot, gap=56., t=2.52, tag="reach spare")
        p.move(side, above, rot=rot, linear=True, t=.88, tag="approach pack")
        p.move(side, pack+(0., 0., 23.), rot=rot, linear=True, t=.96, tag="descend to pack")
        p.grip(side, 48.5, t=.4, tag="grasp pack")
        p.move(side, above, rot=rot, linear=True, t=1., tag="lift pack")
        pocket = p.fixture(BASKET, self._pockets[light])
        pocket[:3, 3] += 4.5*sign*pocket[:3, 1]
        # Follow the tray's own front-to-back axis so the inner finger
        # stays clear of the loop when the caddy sits at an angle.
        across = pocket[:3, 3] + pocket[:3, 0]*(p.pose("Pack")[0, 3]-pocket[0, 3])/pocket[0, 0]
        across[2] = 97.
        p.move(side, across, yaw=yaw(pocket)+angle, linear=True, t=1.28, tag="choose pocket")
        p.guide(side, "Pack", pocket, (0., 0., 42.), 1.24, "carry pack")
        p.guide(side, "Pack", pocket, (0., 0., 2.), .92, "seat pack")
        p.grip(side, 58., t=.4, wait=.28, tag="release pack")
        p.move(side, (*pocket[:2, 3], 95.), yaw=yaw(pocket)+angle, linear=True, t=.92, tag="leave pocket")
        p.move(side, across, yaw=yaw(pocket)+angle, linear=True, t=1., tag="retreat")
        p.move(side, front, rot=rot, linear=True, t=.92, tag="clear caddy")
        p.home(side, t=2.4)

        p.look("hang")
        self._hoist(p, 194.)
        p.hold(.4, "check balance")
        seat = p.fixture("Stand", self._peg)
        seat[:3, 3] -= seat[:3, :3] @ (1000.*self._face[:3, 3])
        p.guide("L", HANDLE, seat, (-64., 0., 19.), 1.12, "approach peg")
        p.guide("L", HANDLE, seat, (0., 0., 19.), 1.04, "thread loop")
        p.guide("L", HANDLE, seat, (0., 0., 1.), .88, "lower onto peg")
        # The loaded wrist has sagged a few millimetres. Bring the command
        # down to the measured grasp so the peg takes the weight before opening.
        unloaded = seat @ np.linalg.solve(p.pose(HANDLE), p.tcp("L"))
        p.move("L", unloaded[:3, 3], rot=unloaded[:3, :3], linear=True, t=.96, wait=.24,
               tag="transfer weight")
        p.grip("L", 68., t=.48, wait=.36, tag="release loop")
        tcp = p.chains["L"].fk(p.current("L")[:6])
        p.move("L", tcp[:3, 3]+(-12., 0., 30.), rot=tcp[:3, :3], linear=True, t=.84, tag="clear peg")
        p.home("L", t=2.48)
        p.look("level")
