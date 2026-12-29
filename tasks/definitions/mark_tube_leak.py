"""Submerge a bicycle inner tube, then leave a local wax mark on the rubber."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, body_pose, report_contacts
from tasks.core.immersion import Bath
from tasks.core.transfer_task import WorkstationConfig, arrange
from tasks.core.tube_surface import AirLeak, TubeSurface, surface


class LeakLimits(Config):
    pressure_n: PositiveFloat
    mark_mm: PositiveFloat
    spread_mm: PositiveFloat
    stable_s: PositiveFloat


class RepairConfig(WorkstationConfig):
    assets = {"Tube": "cycle_tube", "Basin": "wash_basin", "Stand": "chalk_holder", "Chalk": "tyre_chalk"}
    success: LeakLimits


def puncture(seed):
    """A point on the upper tread, independent of the valve orientation in the bath."""
    return np.radians([sample_uniform(seed, "hole.along", 0., 360.),
                       sample_uniform(seed, "hole.across", 71., 109.)])


def distance_mm(a, b, radius, section):
    """Distance along the tube and around its cross section, including both wrap seams."""
    delta = (np.asarray(a)-b+np.pi) % (2*np.pi)-np.pi
    return float(1000.*np.linalg.norm(delta*[radius, section]))


class MarkTubeLeak(BaseTask):
    Config = RepairConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        x, y = sample_xy(seed, "wash", 14, 11)
        a, b = sample_xy(seed, "stand", 24, 12)
        turn = sample_uniform(seed, "valve", -180., 180.)
        for key in ("Basin", "Tube"):
            arrange(self.objects[key], self.config.objects[key], dx_mm=x, dy_mm=y,
                    yaw_deg=turn if key == "Tube" else 0.)
        for key in ("Stand", "Chalk"):
            arrange(self.objects[key], self.config.objects[key], dx_mm=a, dy_mm=b)
        report_contacts(self.objects["Chalk"])
        tube = self.objects["Tube"]
        links = sorted(str(c.GetPath()) for c in tube.GetChildren() if c.GetName().startswith("Arc"))
        self.bath = Bath(tube.GetAttribute("tube:radius").Get(), tube.GetAttribute("tube:section").Get(), links)
        self.hole = puncture(seed)
        self.skin = TubeSurface(stage, self.bath)
        self.stream = AirLeak(stage)

    def settle(self, simulation, steps):
        self.bath.bind(simulation)
        for i in range(steps):
            self.bath.step()
            if (i+1) % simulation.settings.render_interval == 0:
                self.skin.update(*self.bath.poses(), [])
            simulation.step()

    def _reset(self, simulation):
        self.dt = simulation.settings.dt
        self._sim = simulation
        self.bath.bind(simulation)
        self.chalk = simulation.scene.rigid_objects["/World/Chalk"]
        self.basin = simulation.scene.rigid_objects["/World/Basin"]
        self.contact = simulation.context.physics_sim_view.create_rigid_contact_view(
            "/World/Chalk", filter_patterns=self.bath.paths, max_contact_data_count=128)
        self.marks = []
        self.clear_s = 0.
        self.wet_s = 0.
        self.error = self.spread = 0.
        self.positions, self.frames = self.bath.poses()

    def before_step(self):
        self.bath.step()
        if (self._sim.physics_steps+1) % self._sim.settings.render_interval == 0:
            self.skin.update(self.positions, self.frames, self.marks)
            self.skin.ripples.update(self.stream.update(self.bath.level))

    def point(self, uv):
        return surface(self.positions, self.frames, self.bath.radius, self.bath.section, *uv)[0]

    def _wax(self, chalk):
        """Only impulses on the exposed nib deposit wax. Track strokes in material space."""
        force, xyz, _, _, counts, starts = self.contact.get_contact_data(dt=self.dt)
        counts = counts[0].cpu().numpy()
        radius, section = self.bath.radius, self.bath.section
        for i in np.flatnonzero(counts):
            start = int(starts[0, i])
            for j in range(start, start+counts[i]):
                site = xyz[j].cpu().numpy()
                # Signed normal impulses change sign with the pair's PhysX ordering.
                if abs(float(force[j, 0])) < self.config.success.pressure_n:
                    continue
                tip = (site-chalk[:3, 3]) @ chalk[:3, :3]
                if not (-.003 < tip[2] < .005 and np.linalg.norm(tip[:2]) < .007):
                    continue
                x, y, z = (site-self.positions[i]) @ self.frames[i]
                along = i*2.*np.pi/len(self.positions) + np.arctan2(y, radius+x)
                mark = np.array([along, np.arctan2(z, np.hypot(radius+x, y)-radius)])
                if any(distance_mm(mark, p, radius, section) < 2. for p in self.marks):
                    continue
                self.error = max(self.error, distance_mm(mark, self.hole, radius, section))
                if self.marks:
                    self.spread = max(self.spread, *(distance_mm(mark, p, radius, section) for p in self.marks))
                self.marks.append(mark)
        return bool(counts.any())

    def _evaluate(self):
        self.positions, self.frames = self.bath.poses()
        basin = body_pose(self.basin)
        site = self.point(self.hole)
        local = (site-basin[:3, 3]) @ basin[:3, :3]
        wet = np.linalg.norm(local[:2]) < .161 and .005 < local[2] < self.bath.level-.001
        self.stream.advance(self.dt, wet, local, self.bath.level)
        self.wet_s = self.wet_s+self.dt if wet else 0.
        chalk = body_pose(self.chalk)
        contact = self._wax(chalk)
        clear = np.min(np.linalg.norm(self.positions-chalk[:3, 3], axis=1)) > self.bath.section+.014
        self.clear_s = self.clear_s+self.dt if self.marks and not contact and clear else 0.
        limits = self.config.success
        ok = self.error <= limits.mark_mm and self.spread <= limits.spread_mm and self.clear_s >= limits.stable_s
        metrics = dict(marked=bool(self.marks), bubbles=self.wet_s > .04,
                       spread_mm=self.spread, clear_seconds=self.clear_s)
        if self.marks:
            metrics["error_mm"] = self.error
        return Outcome(ok, metrics)

    def _visible_stream(self, p, side):
        """The expert keeps probing if the stream is hidden behind the hand."""
        if not self.stream.air:
            return False
        # Sight the air actually rising through the water, not the puncture
        # coordinates. The crayon hand and scoring never consume this test.
        basin = p.pose("Basin")
        xy = self.stream.air[0][0][:2]
        point = basin[:3, 3]+basin[:3, :3]@(1000.*np.r_[xy, self.bath.level])
        eye = p.chains["C"].fk(p.current("C"))[:3, 3]
        ray = (eye-point)/np.linalg.norm(eye-point)
        hand = p.tcp(side)
        # Approximate the closed pads, finger hinges and wrist by sections
        # along the approach axis. All distances are in the pilot's mm.
        along = np.array([12., 35., 58., 80., 110., 140., 170., 200.])
        radii = np.array([16., 21., 32., 37., 41., 47., 43., 38.])
        centres = hand[:3, 3]-along[:, None]*hand[:3, 2]
        clearance = np.linalg.norm(np.cross(centres-point, ray), axis=1)-radii
        return bool(np.min(clearance) > 1.)

    def _search(self, p, side, start_angle):
        """Sweep adjacent sections. The search order never depends on the leak location."""
        shoulder = -300. if side == "R" else 300.
        for step in range(6):
            theta = np.radians(start_angle+30.*step)
            centre = 1000.*self.positions[:, :2].mean(axis=0)
            xy = centre + (1000.*self.bath.radius-2.)*np.array([np.cos(theta), np.sin(theta)])
            yaw = np.degrees(np.arctan2(xy[1]-shoulder, xy[0]+450.))
            # Reach forward across the bowl. At the near rim keep the
            # fingers nearly vertical so their knuckles clear the rolled lip.
            reach = np.hypot(xy[1]-shoulder, xy[0]+450.)
            tilt = np.clip(10. + .111*(reach-365.), 7., 32.)
            rot = p.rotation("z", yaw) @ p.rotation("y", -tilt) @ p.vertical(0)
            above = [*xy, 135.]
            p.move(side, above, rot=rot, gap=1., t=.74 if step else 2.48, linear=step > 0, tag="next section")
            before = self.stream.emitted
            p.move(side, [*xy, 56.], rot=rot, t=.86, wait=.4, linear=True, tag="dip")
            found = self.stream.emitted-before >= 3 and self._visible_stream(p, side)
            if found:
                p.hold(.96, tag="bubbles")
            p.move(side, above, rot=rot, t=.86, linear=True, tag="refloat")
            if found:
                break
        p.home(side, t=2.52)
        return found

    def _track(self, p):
        # The demonstration uses the material coordinates of the observed
        # source to follow that same patch as the tube floats back up.
        basin = body_pose(self.basin)
        point = (self.point(self.hole)-basin[:3, 3])@basin[:3, :3]
        pose = p.pose("Basin")
        return pose[:3, 3]+pose[:3, :3]@(1000.*point)

    def play_once(self, p):
        p.look("inspect basin")
        p.look("probe left")
        found = self._search(p, "L", 5.)
        p.look("over basin")
        if found:
            p.look("pick crayon")
        else:
            p.look("probe right")
            if not self._search(p, "R", 185.):
                raise RuntimeError("No sustained bubbles during the two passes over the tube")
            p.look("reach stand")

        def yaw(pt):
            return np.degrees(np.arctan2(pt[1]+300., pt[0]+450.))

        start = p.pose("Chalk")[:3, 3]
        # Close squarely across the jacket. An oblique pinch can roll
        # the crayon between the pads while the tip clears the holder.
        rot = p.rotation("y", -35) @ p.vertical(0)
        p.pick("R", "Chalk", [0., 0., 62.], rot, 42., 18.2, 193.)
        p.look("mark tyre")
        aim = self._track(p)
        goal = np.eye(4)
        goal[:3, :3] = p.rotation("z", yaw(aim))
        goal[:3, 3] = aim
        p.guide("R", "Chalk", goal, [0, 0, 33.], 2.32, "above puncture")
        goal[:3, 3] = self._track(p)
        p.guide("R", "Chalk", goal, [0, 0, 6], .68, "aim chalk")
        p.guide("R", "Chalk", goal, [0, 0, -7.5], .56, "mark leak")
        p.guide("R", "Chalk", goal, [0, 0, 32.], .86, "lift chalk")
        stand = p.pose("Stand")
        p.guide("R", "Chalk", stand, [0, 0, 131], 2.35, "over stand")
        p.guide("R", "Chalk", stand, [0, 0, 35], 1.07, "seat crayon")
        p.guide("R", "Chalk", stand, [0, 0, 10.4], .68, "return crayon")
        p.grip("R", 40., t=.44, tag="release crayon")
        p.move("R", [*start[:2], 172.], rot=rot, linear=True, t=1.16, tag="clear crayon")
        p.home("R", t=2.32)
        p.hold(.6, tag="check mark")
