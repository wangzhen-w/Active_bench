"""Clear the tyre at both ends of its lateral runout, then let the wheel coast."""

from math import atan2, copysign, cos, degrees, pi, radians, sin

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

STAND = "Fork/Stand"
WHEEL = "Fork/Wheel"
GUARD = "Fork/Guard"


class WheelLimits(Config):
    contact_n: PositiveFloat
    stand_motion_mm: PositiveFloat
    clearance_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class MudguardConfig(WorkstationConfig):
    assets = {"Fork": "scooter_wheel"}
    success: WheelLimits


def runout(seed):
    side = sample_choice(seed, "mudguard.side", (-1, 1))
    return side*sample_uniform(seed, "mudguard.axle", 3.55, 4.35)


def lateral_mm(rim):
    """Position of the wheel mid-plane at the lip facing the camera."""
    normal = rim[:3, 1]
    return float(53*normal[0] / normal[1])


# Seven samples across the 52 degree lip. The tyre is 28 mm wide at
# the shoulder. Both side faces of the guard lie 19.5 mm off its centre.
ANGLE = np.linspace(-radians(26.), radians(26.), 7)
SHOULDER = 53*np.stack([np.cos(ANGLE), -np.sin(ANGLE)], axis=1)


def clearance_mm(rim, slide):
    normal = rim[:3, 1]
    centre = SHOULDER @ normal[[0, 2]] / normal[1]
    return float(19.5 - 14/abs(normal[1]) - max(abs(centre-slide)))


def turn(previous, now):
    """Signed wheel rotation in radians between successive samples."""
    rotation = now @ previous.T
    skew = rotation - rotation.T
    sine = np.linalg.norm(skew[[2, 0, 1], [1, 2, 0]])
    return copysign(atan2(sine, np.trace(rotation)-1.), skew[0, 2])


class AdjustMudguard(BaseTask):
    Config = MudguardConfig

    @staticmethod
    def layout_key(seed):
        return LayoutKey(setting=None, variant=runout(seed), offsets_mm=(sample_xy(seed, "mudguard.base", 14, 18),))

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdPhysics

        super().setup(stage, seed=seed)
        stand = self.objects["Fork"]
        key = self.layout_key(seed)
        x, y = key.offsets_mm[0]
        arrange(stand, self.config.objects["Fork"], dx_mm=x, dy_mm=y,
                yaw_deg=sample_uniform(seed, "mudguard.yaw", -5, 5))
        # The running axis is slightly skew to the rim. Both joint frames agree,
        # so the two possible directions of runout look identical before turning.
        half = -.5*radians(key.variant)
        axis = Gf.Quatf(cos(half), 0., 0., sin(half))
        bearing = UsdPhysics.RevoluteJoint(stand.GetChild("Axle"))
        bearing.CreateLocalRot0Attr(axis)
        bearing.CreateLocalRot1Attr(axis)
        for key in (STAND, WHEEL, GUARD):
            report_contacts(stage.GetPrimAtPath("/World/"+key))

    def _reset(self, simulation):
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in (STAND, WHEEL, GUARD)}
        self._contacts = {k: Contacts(simulation, "/World/"+k, "/World/"+GUARD) if k == WHEEL
                          else Contacts(simulation, "/World/"+k) for k in self._bodies}
        self._start = body_pose(self._bodies[STAND])
        self._last = self._start[:3, :3].T @ body_pose(self._bodies[WHEEL])[:3, :3]
        self._rest = StableRelease(simulation, self.config.success, self._bodies[STAND], self._bodies[GUARD])
        self._adjusted = self._spun = False
        self._coast = 0.
        self._failure = None
        self._dt = simulation.settings.dt

    def _evaluate(self):
        limits = self.config.success
        frame, wheel, guard = (body_pose(self._bodies[k]) for k in (STAND, WHEEL, GUARD))
        motion = corner_motion_mm(frame, self._start, (194, 142, 89))
        if motion > limits.stand_motion_mm:
            self._failure = "stand_moved"
        contact = {key: view.read(limits.contact_n) for key, view in self._contacts.items()}
        self._adjusted |= contact[GUARD].touched
        self._spun |= contact[WHEEL].touched
        released = all(c.released for c in contact.values())
        rub = float(np.linalg.norm(contact[WHEEL].support[0]))
        rim = frame[:3, :3].T @ wheel[:3, :3]
        angle = turn(self._last, rim)
        self._last = rim
        slide = float(1000*frame[:3, 1] @ (guard[:3, 3]-frame[:3, 3]))
        gap = clearance_mm(rim, slide)
        clear = (released and self._adjusted and self._spun and rub < limits.contact_n
                 and gap >= limits.clearance_mm)
        stable = self._rest.update(placed=clear, contact=True)
        if not stable:
            self._coast = 0.
        elif self._coast*angle < 0. and abs(angle) > .0005:
            self._coast = angle
        else:
            self._coast += angle
        turns = float(abs(self._coast)/(2*pi))
        return Outcome(self._failure is None and turns >= 1. and stable >= limits.stable_s,
                       dict(guard_mm=slide, tyre_mm=lateral_mm(rim), clearance_mm=gap,
                            speed_rad_s=angle/self._dt, rubbing_n=rub,
                            adjusted=self._adjusted, spun=self._spun, released=released, free_turns=turns,
                            stand_motion_mm=motion, stable_seconds=stable), self._failure)

    def play_once(self, p):
        """Roll the tyre, inspect its sideways excursion at the guard and shift the stay."""
        p.look("check tread")
        frame = p.pose(STAND)
        yaw = degrees(atan2(frame[1, 0], frame[0, 0]))
        lean = p.rotation("z", yaw) @ p.rotation("y", -12.) @ p.vertical(0.)
        # Keep the wrist lens above the crown of the tyre while gripping both faces.
        grip = p.rotation("z", yaw) @ p.rotation("y", -30.) @ p.vertical(0.)

        def point(x, y, z):
            return (frame @ [x, y, z, 1.])[:3]

        def roll(label, prepare, sweep):
            p.move("R", point(-35, 0, 165), gap=0., rot=lean, t=prepare,
                   linear=label != "test", tag="approach "+label)
            p.move("R", point(-35, 0, 144.4), rot=lean, t=.44, linear=True, tag="reach "+label)
            p.move("R", point(35, 0, 144.4), rot=lean, t=sweep, wait=0., linear=True, tag="roll "+label)
            p.move("R", point(35, 0, 165), rot=lean, t=.32, wait=.08, linear=True, tag="clear "+label)

        roll("test", 2.4, .64)
        offsets = []
        for _ in range(30):
            wheel = p.pose(STAND)[:3, :3].T @ p.pose(WHEEL)[:3, :3]
            offsets.append(lateral_mm(wheel))
            p.step()
        p.mark("see rub")
        excursion = max(offsets, key=abs)
        if abs(excursion) < 1.5:
            raise RuntimeError("The trial spin did not reveal which side was rubbing")
        target = copysign(3.8, excursion)
        frame = p.pose(STAND)
        actual = float(frame[:3, 1] @ (p.pose(GUARD)[:3, 3]-frame[:3, 3]))
        p.move("R", point(-60, actual, 136), gap=63., rot=grip, t=1.36, linear=True, tag="reach guard")
        p.move("R", point(-60, actual, 87), rot=grip, t=.68, linear=True, tag="straddle guard")
        p.grip("R", 40., tag="hold guard")
        p.move("R", point(-60, target, 87), rot=grip, t=.44, wait=.24, linear=True, tag="centre guard")
        p.grip("R", 63., t=.44, wait=.28, tag="release guard")
        p.move("R", point(-60, target, 136), rot=grip, t=.72, linear=True, tag="lift off guard")
        roll("check", 1.2, .36)
        # Follow the reflector back to its starting angle after clearing the tyre.
        # A glancing push may leave the same wheel coasting much more slowly.
        last = frame[:3, :3].T @ p.pose(WHEEL)[:3, :3]
        swept = 0.
        for _ in range(round(14. / p.dt)):
            p.step()
            rim = frame[:3, :3].T @ p.pose(WHEEL)[:3, :3]
            swept += turn(last, rim)
            last = rim
            if abs(swept) >= 2*pi:
                break
        else:
            raise RuntimeError("The released wheel did not complete a turn")
        p.mark("watch wheel")
        p.home("R", t=2.32)
