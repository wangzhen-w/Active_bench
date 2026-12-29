"""Lift a framed print off a narrow ledge and seat its back hangers on two hooks."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


def layout(seed):
    return (sample_choice(seed, "picture.hooks", (-14, 14)),
            sample_choice(seed, "picture.brackets", ("Right", "Left")),
            sample_choice(seed, "picture.ledge", (-12, 12)),
            sample_choice(seed, "picture.height", (-9, 9)),
            sample_choice(seed, "picture.handles", ("A", "B", "C", "D")))


def placement(seed):
    """Independent mounting and ledge tolerances in tenths of a millimetre."""
    return tuple(round(sample_uniform(seed, "picture."+axis, -3., 3.), 1)
                 for axis in ("mount.lateral", "mount.z", "ledge.offset"))


class HangingLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    level_deg: PositiveFloat
    tilt_deg: PositiveFloat
    wall_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class HangingConfig(WorkstationConfig):
    assets = {"Wall": "gallery_partition", "Picture": "framed_botanical"}
    success: HangingLimits


class HangPicture(BaseTask):
    Config = HangingConfig
    sides = ("Left", "Right")

    @staticmethod
    def layout_key(seed):
        shift, brackets, ledge, height, handles = layout(seed)
        lateral, rise, slide = placement(seed)
        return LayoutKey(setting=(shift, height, ledge), variant=(brackets, handles),
                         offsets_mm=((lateral, rise), (slide,)))

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom, UsdPhysics

        super().setup(stage, seed=seed)
        wall, frame = self.objects["Wall"], self.objects["Picture"]
        shift, brackets, ledge, height, handles = layout(seed)
        select_variant(frame, "Hangers", brackets+handles)
        lateral, rise, slide = placement(seed)
        arrange(frame, self.config.objects["Picture"], dy_mm=ledge+slide)
        grips = local_frame(frame, "Grips")
        self._pulls = [grips @ local_frame(frame.GetChild("Grips"), side) for side in self.sides]
        back = local_frame(frame, "Hardware")
        self._bridges, self._seats = [], []
        for side in self.sides:
            hook = wall.GetChild(side+"Hook")
            screw = UsdPhysics.FixedJoint(wall.GetChild(side+"Screw"))
            anchor = screw.GetLocalPos0Attr()
            pos = anchor.Get() + .001*Gf.Vec3f(0, shift+lateral, height+rise)
            anchor.Set(pos)
            UsdGeom.XformCommonAPI(hook).SetTranslate(Gf.Vec3d(*pos))
            self._seats.append(local_frame(hook, "Saddle"))
            self._bridges.append(back @ local_frame(frame.GetChild("Hardware"), side))
            report_contacts(hook)
        report_contacts(frame)
        report_contacts(wall.GetChild("Frame"))

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._frame = bodies["/World/Picture"]
        self._wall = bodies["/World/Wall/Frame"]
        hooks = ["/World/Wall/"+s+"Hook" for s in self.sides]
        self._hooks = [bodies[name] for name in hooks]
        self._contact = Contacts(simulation, "/World/Picture", *hooks)
        self._wall_start = body_pose(self._wall)
        self._rest = StableRelease(simulation, self.config.success, self._frame, self._wall, *self._hooks)
        self._failure = None
        self._touched = False
        self._supported_load = np.zeros(2)

    def play_once(self, p):
        # The hooks are visible at rest. Look over the top rail once and
        # keep both rear fittings in view through the two-handed lift.
        p.look("bridges")
        # Approach both side handles from the front. Each hand straddles
        # its own handle with a finger above and a finger below the cork.
        pulls = [p.fixture("Picture", pull)[:3, 3] for pull in self._pulls]
        centre = np.mean(pulls, axis=0) - (4, 0, 0)
        half = .5*(pulls[0][1] - pulls[1][1])
        goals = {}
        # Keep the same jaw under both cork pads so they bear the load
        # on matching flats. Mirror only the approach angle in plan view.
        yaw = 90
        for side, sign in (("L", 1), ("R", -1)):
            rot = p.rotation("z", -13*sign) @ p.rotation("y", -90) @ p.vertical(yaw)
            q = p.chains[side].solve(centre+[-47, (half+10)*sign, 0], yaw, rot=rot)
            goals[side] = np.r_[q, 36/88]
        p.interpolate(goals, t=2.8, wait=.12, tag="along sides")

        def carry(at, seconds, tag):
            p.pair(at+[0, half, 0], at-[0, half, 0], t=seconds, tag=tag)

        def pinch(gap, tag):
            p.interpolate({k: np.r_[p.current(k)[:6], gap/88] for k in goals}, t=.5, wait=.2, tag=tag)

        carry(centre, .92, "straddle handles")
        pinch(16., "grasp handles")
        target = np.mean([p.fixture("Wall/"+side+"Hook", seat)[:3, 3] - 1000*bridge[:3, 3]
                          for side, seat, bridge in zip(self.sides, self._seats, self._bridges)], axis=0)
        above = target + centre - p.pose("Picture")[:3, 3] + [0, 0, 22]
        lift = np.array([centre[0], target[1], above[2]])
        p.look("follow")
        carry(lift, 2., "lift")
        carry(above, 1.56, "over hooks")
        seated = above-[0, 0, 21]
        carry(seated, .92, "lower")
        pinch(36., "release")
        p.look("level")
        carry(seated-[85, 0, 0], 1.48, "clear")
        p.interpolate({k: np.r_[p.chains[k].home, 0.] for k in goals}, t=2.92, wait=.2, tag="home")
        p.hold(.88, tag="check level")

    def _evaluate(self):
        limits = self.config.success
        wall = body_pose(self._wall)
        motion = corner_motion_mm(wall, self._wall_start, (45, 784, 1470))
        frame = body_pose(self._frame)
        if motion > limits.wall_motion_mm:
            self._failure = self._failure or "wall_moved"
        if frame[2, 3] < .76:
            self._failure = self._failure or "dropped_picture"
        contact = self._contact.read(limits.contact_n)
        self._touched |= bool(contact.touched)
        errors = []
        for hook, seat, bridge in zip(self._hooks, self._seats, self._bridges):
            relative = np.linalg.solve(body_pose(hook) @ seat, frame @ bridge)
            errors.append(1000*relative[:3, 3])
        x, y, z = np.max(np.abs(errors), axis=0).tolist()
        level = float(np.degrees(np.arcsin(np.clip(abs(frame[2, 1]), 0., 1.))))
        tilt = tilt_deg(frame)
        # Each 2.4 mm bridge must lie inside the throat, between its returns.
        seated = x <= 7.2 and y <= 8.5 and z <= 1.5 and level <= limits.level_deg and tilt <= limits.tilt_deg
        load = contact.support[:, 2]
        placed = seated and self._touched and contact.released
        if not placed:
            self._supported_load.fill(0.)
        elif load.any():
            # Sleeping hooks report zero together. A live, one-sided reading
            # supersedes the previous pair and restarts the dwell.
            self._supported_load = load.copy()
        supported = bool(np.all(self._supported_load >= limits.support_n))
        stable = self._rest.update(placed=supported, contact=supported)
        return Outcome(stable >= limits.stable_s and self._failure is None, {
            "level_deg": level, "tilt_deg": tilt, "wall_motion_mm": motion, "seated": seated,
            "depth_error_mm": x, "lateral_error_mm": y, "seat_error_mm": z,
            "left_support_n": float(self._supported_load[0]), "right_support_n": float(self._supported_load[1]),
            "both_supported": self._rest.supported,
            "released": contact.released, "stable_s": stable,
        }, self._failure)
