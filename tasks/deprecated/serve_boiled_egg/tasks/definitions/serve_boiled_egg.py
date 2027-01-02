"""Identify a mixed-up boiled egg by its motion and stand it in a breakfast cup."""

from collections import deque

import numpy as np
from pydantic import Field, PositiveFloat
from scipy.spatial.transform import Rotation

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

EGGS = ("LeftEgg", "RightEgg")
SPEED_WINDOW_S = .08


class EggLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    lift_mm: PositiveFloat
    offset_mm: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: float = Field(gt=0, lt=45)
    cup_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class EggConfig(WorkstationConfig):
    assets = {**dict.fromkeys(EGGS, "breakfast_egg"), "Cup": "stoneware_egg_cup"}
    success: EggLimits


def boiled_egg(seed):
    return sample_choice(seed, "egg.cooked", EGGS)


def yaw(pose):
    return np.degrees(np.arctan2(pose[1, 0], pose[0, 0]))


def in_cup(relative, axis, seat, limits):
    offset = 1000. * float(np.linalg.norm(relative[:2, 3]))
    height = 1000. * float(relative[2, 3])
    tilt = float(np.degrees(np.arccos(np.clip(abs(relative[2, :3] @ axis), 0., 1.))))
    inside = (offset <= limits.offset_mm and abs(height-seat) <= limits.height_mm
              and tilt <= limits.tilt_deg)
    return inside, dict(offset_mm=offset, height_mm=height, tilt_deg=tilt)


class ServeBoiledEgg(BaseTask):
    Config = EggConfig

    @staticmethod
    def layout_key(seed):
        offsets = tuple(sample_xy(seed, "egg."+name, 11., 10.) for name in EggConfig.assets)
        return LayoutKey(setting=None, variant=boiled_egg(seed), offsets_mm=offsets)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        self.boiled = layout.variant
        self.raw = next(key for key in EGGS if key != self.boiled)
        for name, (dx, dy) in zip(EggConfig.assets, layout.offsets_mm, strict=True):
            prim = self.objects[name]
            heading = sample_uniform(seed, "egg.angle."+name, -7., 7.)
            arrange(prim, self.config.objects[name], dx_mm=dx, dy_mm=dy, yaw_deg=heading)
            if name in EGGS:
                select_variant(prim, "Contents", "Solid" if name == self.boiled else "Liquid")
                prim = prim.GetChild("Shell")
            report_contacts(prim)
        tip = local_frame(self.objects[EGGS[0]].GetChild("Shell"), "Tip")[:3, 3]
        self._axis = tip / np.linalg.norm(tip)
        self._seat = 1000. * float(local_frame(self.objects["Cup"], "Seat")[2, 3])

    def _reset(self, simulation):
        rigid = simulation.scene.rigid_objects
        self._bodies = {name: rigid[f"/World/{name}/Shell"] for name in EGGS}
        self._cup = rigid["/World/Cup"]
        self._home = body_pose(self._cup)
        self._start = body_pose(self._bodies[self.boiled])
        self._contacts = {name: Contacts(simulation, f"/World/{name}/Shell", "/World/Cup",
                                          "/World/Table/tabletop") for name in EGGS}
        self._hands = Contacts(simulation, "/World/Cup")
        self._release = StableRelease(simulation, self.config.success, self._cup, self._bodies[self.raw],
                                      speed_window_s=SPEED_WINDOW_S)
        self._step_s = simulation.settings.dt * simulation.settings.decimation
        self._speeds = deque(maxlen=max(1, round(SPEED_WINDOW_S/self._step_s)))
        self._previous = self._start
        self._moving_until = 0.
        self._lifted = self._on_table = False

    def _still_in_cup(self, egg, duration):
        # With the shell constrained against several rim faces, solver velocities
        # can stay nonzero even at rest. Measure the actual motion at *every*
        # physics step and average magnitudes so rocking cannot cancel itself.
        previous, self._previous = self._previous, egg
        if duration == 0.:
            self._speeds.clear()
            self._moving_until = 0.
            return 0.
        limits = self.config.success
        travel = 1000.*np.linalg.norm(egg[:3, 3]-previous[:3, 3])
        angle = Rotation.from_matrix(previous[:3, :3].T @ egg[:3, :3]).magnitude()
        self._speeds.append(max(travel/limits.linear_mm_s, angle/limits.angular_rad_s) / self._step_s)
        if sum(self._speeds) >= len(self._speeds):
            self._moving_until = duration
        return duration - self._moving_until

    def _evaluate(self):
        limits = self.config.success
        cup = body_pose(self._cup)
        egg, other = (body_pose(self._bodies[k]) for k in (self.boiled, self.raw))
        cooked, raw = (self._contacts[k].read(limits.contact_n) for k in (self.boiled, self.raw))
        motion = corner_motion_mm(cup, self._home, (60., 60., 67.))
        self._lifted |= bool(cooked.pinched and 1000*(egg[2, 3]-self._start[2, 3]) >= limits.lift_mm)
        seated, metrics = in_cup(np.linalg.solve(cup, egg), self._axis, self._seat, limits)
        released = raw.released and cooked.released and self._hands.read(limits.contact_n).released
        table_height = 1000*(other[2, 3] - self._start[2, 3])
        self._on_table = bool(abs(table_height) < 1.5 and raw.released
                              and (self._on_table or raw.support[1, 2] >= limits.support_n))
        support = float(cooked.support[0] @ cup[:3, 2])
        placed = (seated and self._lifted and self._on_table and released and motion <= limits.cup_motion_mm)
        duration = self._release.update(placed=placed, contact=support >= limits.support_n)
        stable = self._still_in_cup(egg, duration)
        metrics.update(boiled=self.boiled, seated=seated, raw_on_table=self._on_table, lifted=self._lifted,
                       released=released, supported=self._release.supported, cup_motion_mm=motion, stable_seconds=stable)
        return Outcome(stable >= limits.stable_s, metrics)

    def play_once(self, p):
        """Twist and briefly arrest the first shell. Watch which way its stamp moves afterwards."""
        p.look("spin")
        shell = "LeftEgg/Shell"
        start = p.pose(shell)
        heading = yaw(start)
        xy = start[:2, 3]
        p.move("L", (*xy, 96.), yaw=heading, gap=58., t=2.32, tag="reach egg")
        p.move("L", (*xy, 25.), yaw=heading, linear=True, t=.84, tag="flank")
        p.grip("L", 42.2, t=.32, wait=.08, tag="grip shell")
        # Rotate at a steady rate, then brake quickly and let go while the fluid
        # of a raw egg would still carry momentum. This is a wrist turn only.
        q = p.current("L").copy()
        for delta in np.linspace(0., -108., 13)[1:]:
            turn = q.copy()
            turn[5] -= np.radians(delta)
            p.step(L=turn)
        p.hold(.04, "stop shell")
        reference = yaw(p.pose(shell))
        p.grip("L", 70., t=.28, wait=0., tag="open")
        p.move("L", (*xy, 102.), yaw=heading-108., linear=True, t=.6, wait=.12, tag="uncover")
        p.hold(.60, "watch shell")
        turned = (yaw(p.pose(shell))-reference+180.) % 360. - 180.
        side = "R" if turned < -12. else "L"
        p.look("cup")
        name = ("LeftEgg" if side == "L" else "RightEgg") + "/Shell"
        direction = -34. if side == "L" else 34.
        if side == "R":
            p.home("L", t=1.8)
        egg = p.pose(name)
        # Grip toward the pointed end to keep the pads above the rim as the
        # egg comes to rest, even if the shell was still rocking after the spin.
        offset = 4.*egg[:3, 0]+(0., 0., 3.)
        if side == "R":
            p.pick(side, name, offset, p.vertical(yaw(egg)), 56., 41.5, 108.)
        else:
            point = egg[:3, 3]+offset
            p.move(side, point, yaw=yaw(egg), gap=56., linear=True, t=1.24, tag="return to egg")
            p.grip(side, 41.5, t=.4, tag="grasp egg")
            p.move(side, (*point[:2], 108.), yaw=yaw(egg), linear=True, t=1.12, tag="lift egg")
        rot = p.rotation("z", direction) @ p.rotation("y", -90.) @ p.vertical(0.)
        seat = p.pose("Cup")[:3, 3]
        p.move(side, seat+[0., 0., 128.], rot=rot, linear=True, t=2.1, tag="tip up")
        # The ovoid rests at a slight angle. Align its long axis with the cup
        # and open just above the actual seat to keep the egg from tipping.
        goal = np.eye(4)
        tip = np.degrees(np.arctan2(self._axis[2], self._axis[0]))
        goal[:3, :3] = p.rotation("z", direction) @ p.rotation("y", tip-90.)
        goal[:3, 3] = seat + (0., 0., self._seat+12.)
        p.guide(side, name, goal, (0., 0., 0.), .8, "centre over cup")
        goal[:3, 3] = p.pose("Cup")[:3, 3] + (0., 0., self._seat+.4)
        p.guide(side, name, goal, (0., 0., 0.), .6, "lower into cup")
        p.grip(side, 72., t=.44, wait=.32, tag="release egg")
        cmd = p.chains[side].fk(p.current(side)[:6])
        p.move(side, cmd[:3, 3]+[0., 0., 76.], rot=cmd[:3, :3], linear=True, t=.84, tag="clear cup")
        p.home(side, t=2.4)
        p.look("check cup")
