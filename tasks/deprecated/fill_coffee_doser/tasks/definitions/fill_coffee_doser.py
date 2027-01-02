"""Top up the clear measuring drawer to its band, allowing for coffee still on the way."""

from math import atan2, degrees

import numpy as np
from pydantic import PositiveFloat
from scipy.spatial.transform import Rotation

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.instrument_task import set_slide_start
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

CASE = "Doser/Housing"
LEVER = "Doser/Lever"
COMB = "Doser/Comb"
BEANS = 54
SAMPLES = np.linspace(-14., 14., 15)
RADIUS = 4.1
HALF_LENGTH = .15


class DispenserLimits(Config):
    contact_n: PositiveFloat
    grain_speed_mm_s: PositiveFloat
    station_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class DoserConfig(WorkstationConfig):
    assets = {"Doser": "coffee_doser"}
    success: DispenserLimits


def drive(seed):
    return sample_uniform(seed, "beans.feed", 22., 46.), sample_uniform(seed, "beans.brake", .25, .48)


class FeedDrive:
    """A lever-operated gear motor, with a finite run-down after the switch opens."""

    def __init__(self, speed_mm_s, brake_s, stroke_mm):
        self.speed, self.brake, self.stroke = speed_mm_s, brake_s, stroke_mm
        self.rate = self.position = 0.

    def advance(self, dt, pressed):
        if pressed:
            self.rate = min(self.speed, self.rate + dt*self.speed/.18)
        else:
            self.rate = max(0., self.rate - dt*self.speed/self.brake)
        self.position = min(self.stroke, self.position + dt*self.rate)
        return -.001*self.position


def angle(frame, lever):
    relative = frame[:3, :3].T @ lever[:3, :3]
    return degrees(atan2(relative[2, 0], relative[0, 0]))


def surface_mm(centres, axes):
    """Average the upper silhouette across the window, allowing for the uneven bean bed."""
    if not len(centres):
        return 0.
    # Three samples along the cylindrical section of each capsule include both endcaps.
    points = np.concatenate([centres + d*axes for d in (-HALF_LENGTH, 0., HALF_LENGTH)])
    r2 = RADIUS**2 - (points[:, 1, None]-SAMPLES)**2
    top = np.where(r2 >= 0., points[:, 2, None] + np.sqrt(np.maximum(0., r2)), 0.)
    return float(top.max(axis=0).mean())


class FillCoffeeDoser(BaseTask):
    Config = DoserConfig

    @staticmethod
    def layout_key(seed):
        left = sample_choice(seed, "beans.left", (0, 3, 6, 9))
        return LayoutKey(setting=left, variant=drive(seed), offsets_mm=(sample_xy(seed, "beans.origin", 13, 23),))

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom, UsdPhysics

        super().setup(stage, seed=seed)
        device = self.objects["Doser"]
        key = self.layout_key(seed)
        x, y = key.offsets_mm[0]
        arrange(device, self.config.objects["Doser"], dx_mm=x, dy_mm=y,
                yaw_deg=sample_uniform(seed, "beans.orientation", -7., 7.))
        body, arm = device.GetChild("Housing"), device.GetChild("Lever")
        self._floor = local_frame(body, "DrawerFloor")
        self._target = 1000*(local_frame(body, "FillBand")[2, 3]-self._floor[2, 3])
        self._pad = local_frame(arm, "Press")
        # Redistribute a few rows left over from an earlier pour. The same 54
        # physical beans remain in the apparatus in every episode.
        shift = key.setting//3 * 8.64
        comb = device.GetChild("Comb")
        start = 1000*local_frame(device, "Comb")[0, 3]
        set_slide_start(comb, start-shift, guide="Feed")
        for i in range(key.setting):
            prim = device.GetChild(f"Bean{BEANS-1-i:02}")
            xf = UsdGeom.XformCommonAPI(prim)
            row, col = divmod(i, 3)
            xf.SetTranslate(Gf.Vec3d(.002*(-1)**row, .010*(col-1), .02035+row*.009))
            xf.SetRotate(Gf.Vec3f(0, 0, sample_uniform(seed, f"beans.turn{i}", -18., 18.)))
        self._drive = UsdPhysics.DriveAPI(device.GetChild("Feed"), "linear").GetTargetPositionAttr()
        self._motor = FeedDrive(*key.variant, 151.5-shift)
        for path in (CASE, LEVER, COMB):
            report_contacts(stage.GetPrimAtPath("/World/"+path))

    def _reset(self, simulation):
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in (CASE, LEVER, COMB)}
        self._contacts = {k: Contacts(simulation, "/World/"+k) for k in self._bodies}
        self._beans = simulation.context.physics_sim_view.create_rigid_body_view("/World/Doser/Bean*")
        if self._beans.count != BEANS:
            raise ValueError("The whole-bean magazine is incomplete")
        self._start = body_pose(self._bodies[CASE])
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._dt = simulation.settings.dt
        self._poured = False
        self._failure = None
        self._level = 0.
        self._arrived = 0

    def before_step(self):
        lever = angle(body_pose(self._bodies[CASE]), body_pose(self._bodies[LEVER]))
        position = self._motor.advance(self._dt, lever >= 4.)
        if abs(self._drive.Get()-position) > 1e-8:
            self._drive.Set(position)

    def _read_drawer(self, case):
        """Read only the settled region below the spout when estimating fill height."""
        pose = self._beans.get_transforms().cpu().numpy()
        motion = self._beans.get_velocities().cpu().numpy()
        floor = case @ self._floor
        xyz = 1000*(pose[:, :3]-floor[:3, 3]) @ floor[:3, :3]
        axes = Rotation.from_quat(pose[:, 3:]).as_matrix()[:, :, 0] @ floor[:3, :3]
        x, y, z = xyz.T
        speed = np.linalg.norm(1000*motion[:, :3], axis=1)
        escaped = (z < -1.) | (abs(y) > 19.) | (x < -10.1) | ((x > 10.1) & (z < 85.))
        arrived = z < 79.
        resting = arrived & (speed < self.config.success.grain_speed_mm_s)
        self._arrived = int(arrived.sum())
        self._level = surface_mm(xyz[resting], axes[resting])
        pending = int(((z < 95.) & ~resting).sum())
        return pending, float(speed.max()), int(escaped.sum())

    def _evaluate(self):
        limits = self.config.success
        case, lever = body_pose(self._bodies[CASE]), body_pose(self._bodies[LEVER])
        motion = corner_motion_mm(case, self._start, (470, 174, 153))
        contacts = {k: reader.read(limits.contact_n) for k, reader in self._contacts.items()}
        pressed = angle(case, lever)
        self._poured |= contacts[LEVER].touched and pressed >= 4.
        released = all(c.released for c in contacts.values()) and pressed < .6
        pending, peak, escaped = self._read_drawer(case)
        if escaped:
            self._failure = "spilled_beans"
        elif motion > limits.station_motion_mm:
            self._failure = "dispenser_moved"
        stopped = not pending and peak < limits.grain_speed_mm_s and self._motor.rate == 0.
        filled = bool(abs(self._level-self._target) <= 4.)
        rest = self._rest.update(placed=self._poured and released and filled and stopped, contact=True)
        return Outcome(self._failure is None and rest >= limits.stable_s,
                       dict(drawer_beans=self._arrived, on_the_way=pending, spilled=escaped, height_mm=self._level,
                            at_band=filled, flow_stopped=stopped, lever_deg=pressed, released=released,
                            peak_mm_s=peak, station_motion_mm=motion, stable_seconds=rest), self._failure)

    def play_once(self, p):
        """Sample a burst, watch the last beans drop and release early on the longer pour."""
        p.look("read band")
        pad = p.fixture(LEVER, self._pad)[:3, 3]
        above, down = pad+(0, 0, 20.), pad+(0, 0, 1.6)
        p.move("R", above, gap=0., t=2.4, tag="reach lever")
        base, stock = self._level, self._arrived
        p.move("R", down, t=.36, wait=.72, linear=True, tag="trial stream")
        seen = self._arrived
        p.move("R", above, t=.24, wait=0., linear=True, tag="stop trial")
        p.hold(.52, "last trial beans")
        p.look("inspect level")
        tail = self._arrived - seen
        level, now = self._level, self._arrived
        # Roughly four beans fit across the drawer and two abreast. Blend
        # that first estimate with the measured rise. A short pulse may
        # just fill gaps, so allow for a dense staggered layer as well.
        slope = max(np.sqrt(3)*RADIUS/8, (2*RADIUS+level-base)/(8+now-stock))
        p.move("R", down, t=.32, wait=.04, linear=True, tag="resume")
        for _ in range(180):
            if level + slope*(self._arrived-now+tail) >= self._target-3.:
                break
            p.step()
        p.mark("before release")
        p.move("R", above, t=.24, wait=0., linear=True, tag="stop feed")
        p.hold(1., "check level")
        for i in range(6):
            if self._level >= self._target-3.5:
                break
            tap = .04 if self._target-self._level <= tail*slope else .12
            p.move("R", down, t=.24, wait=tap, linear=True, tag=f"top up {i}")
            p.move("R", above, t=.2, wait=.96, linear=True, tag=f"recheck {i}")
        p.mark("read dose")
        p.home("R", t=2.2)
