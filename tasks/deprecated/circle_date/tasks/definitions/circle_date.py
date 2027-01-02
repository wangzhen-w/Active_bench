"""Identify the ink of a refillable pen and circle a date without spoiling the calendar."""

from itertools import permutations

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease,
                                  body_pose, local_frame, report_contacts)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, tilt_deg


PENS = ("PenA", "PenB", "PenC")
COLOURS = ("blue", "red", "green")
SHEETS = ("Notes", "Calendar")
POINT_MM = 1.5


class WritingLimits(Config):
    pressure_n: PositiveFloat
    contact_n: PositiveFloat
    support_n: PositiveFloat
    inner_mm: PositiveFloat
    outer_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class PlannerConfig(WorkstationConfig):
    assets = {"Calendar": "month_planner", "Notes": "canary_jotter", "Stand": "pen_organizer",
              **{pen: "roller_marker" for pen in PENS}}
    success: WritingLimits


def request(seed):
    day = sample_choice(seed, "appointment", (11, 12, 13, 18, 19, 20, 25, 26))
    return day, sample_choice(seed, "colour", COLOURS)


def refills(seed):
    return sample_choice(seed, "refills", permutations(COLOURS))


class Ink:
    """Build a film from the actual contact positions, in the moving page's local frame."""

    def __init__(self, paper, colour):
        from pxr import UsdGeom, UsdShade

        self.sites = []
        self.mesh = UsdGeom.Mesh.Define(paper.GetStage(), paper.GetPath().AppendChild("Ink_"+colour))
        self.mesh.CreateSubdivisionSchemeAttr("none")
        self.mesh.MakeInvisible()
        material = UsdShade.Material(paper.GetChild("Looks").GetChild(colour))
        UsdShade.MaterialBindingAPI.Apply(self.mesh.GetPrim()).Bind(material)
        # Thickness is exaggerated to avoid z fighting on the raised printed glyphs.
        self.height = local_frame(paper, "Sheet")[2, 3] + .00016
        self.dirty = False

    def deposit(self, xy):
        if self.sites and np.linalg.norm(xy-self.sites[-1]) < .65:
            return False
        self.sites.append(xy)
        self.dirty = True
        return True

    def update(self):
        if not self.dirty:
            return
        from pxr import Vt

        n = 12
        angle = np.arange(n)*(2*np.pi/n)
        rim = POINT_MM * np.stack([np.cos(angle), np.sin(angle)], axis=1)
        xy = .001*(np.array(self.sites)[:, None, :] + rim[None, :, :])
        pts = np.c_[xy.reshape(-1, 2), np.full(xy.size//2, self.height)]
        v = Vt.Vec3fArray.FromNumpy(pts.astype("float32"))
        self.mesh.GetPointsAttr().Set(v)
        self.mesh.GetExtentAttr().Set(self.mesh.ComputeExtent(v))
        self.mesh.GetFaceVertexCountsAttr().Set([n]*len(self.sites))
        self.mesh.GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(np.arange(len(pts), dtype="int32")))
        self.mesh.MakeVisible()
        self.dirty = False


def ring_gap_mm(sites):
    """Largest uncovered span around the numeral, measured on the coloured stroke."""
    if len(sites) < 2:
        return 2*np.pi*15.
    points = np.array(sites)
    angles = np.arctan2(points[:, 1], points[:, 0])
    order = np.argsort(angles)
    # First rule out an open arc or a collection of dots on just one side.
    if np.diff(np.r_[angles[order], angles[order[0]]+2*np.pi]).max() > np.pi/2:
        return 2*np.pi*15.
    sorted_points = points[order]
    step = np.linalg.norm(sorted_points - np.roll(sorted_points, 1, axis=0), axis=1)
    return float(max(0., step.max()-2*POINT_MM))


class CircleDate(BaseTask):
    Config = PlannerConfig

    @staticmethod
    def layout_key(seed):
        return LayoutKey(request(seed), refills(seed), (
            sample_xy(seed, "calendar", 16, 8), sample_xy(seed, "notes", 13, 5), sample_xy(seed, "rack", 12, 9)))

    def instruction_for(self, seed):
        day, colour = request(seed)
        return self.config.instruction.format(day=day, colour=colour)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        (day, self.colour), self.refills = layout.setting, layout.variant
        self.day = local_frame(self.objects["Calendar"], f"Day{day}")
        self.wells = [local_frame(self.objects["Stand"], f"Well{i}") for i in range(3)]
        for names, (dx, dy) in zip((("Calendar",), ("Notes",), ("Stand", *PENS)), layout.offsets_mm):
            for name in names:
                arrange(self.objects[name], self.config.objects[name], dx_mm=dx, dy_mm=dy)
        self.paper = {name: {colour: Ink(self.objects[name], colour) for colour in COLOURS} for name in SHEETS}
        for name in (*PENS, "Calendar", "Stand"):
            report_contacts(self.objects[name])

    def _reset(self, simulation):
        self.sim = simulation
        self.contacts = [Contacts(simulation, "/World/"+key, "/World/Stand") for key in PENS]
        self.points = [simulation.context.physics_sim_view.create_rigid_contact_view(
            "/World/"+name, filter_patterns=["/World/"+k for k in SHEETS], max_contact_data_count=32)
            for name in PENS]
        self.bodies = {name: simulation.scene.rigid_objects["/World/"+name] for name in self.objects}
        self.release = [StableRelease(simulation, self.config.success, self.bodies[key], self.bodies["Stand"])
                        for key in PENS]
        self.desk = [
            (key, Contacts(simulation, "/World/"+key, "/World/Table/tabletop"),
             StableRelease(simulation, self.config.success, self.bodies[key]), body_pose(self.bodies[key])[2, 3])
            for key in ("Calendar", "Stand")]
        self.ring = []
        self.gap = float(ring_gap_mm(self.ring))
        self.failure = None

    def before_step(self):
        if 2*(self.sim.physics_steps+1) % self.sim.settings.render_interval == 0:
            for inks in self.paper.values():
                for ink in inks.values():
                    ink.update()

    def _write(self, pen, colour, sensor):
        limits = self.config.success
        force, sites, _, _, counts, starts = sensor.get_contact_data(dt=self.sim.settings.dt)
        counts = counts[0].cpu().numpy()
        for i in np.flatnonzero(counts):
            name = SHEETS[i]
            paper = body_pose(self.bodies[name])
            ink = self.paper[name][colour]
            start = int(starts[0, i])
            for j in range(start, start+counts[i]):
                if abs(float(force[j, 0])) < limits.pressure_n:
                    continue
                pt = sites[j].cpu().numpy()
                tip = 1000*(pt-pen[:3, 3])@pen[:3, :3]
                local = (pt-paper[:3, 3])@paper[:3, :3]
                if not (-.5 < tip[2] < 2.4 and np.linalg.norm(tip[:2]) < 1.8 and
                        abs(local[2]-ink.height) < .0015):
                    continue
                xy = 1000*local[:2]
                if not ink.deposit(xy) or name != "Calendar":
                    continue
                offset = xy-1000*self.day[:2, 3]
                self.ring.append(offset)
                if colour != self.colour:
                    self.failure = "wrong_ink"
                elif not limits.inner_mm <= np.linalg.norm(offset) <= limits.outer_mm:
                    self.failure = "marked_outside_ring"
                self.gap = ring_gap_mm(self.ring)

    def _evaluate(self):
        limits = self.config.success
        rack = body_pose(self.bodies["Stand"])
        wells = 1000*np.stack([w[:3, 3] for w in self.wells])
        times = []
        for name, colour, sense, forces, timer in zip(PENS, self.refills, self.points, self.contacts, self.release):
            pen = body_pose(self.bodies[name])
            self._write(pen, colour, sense)
            relative = np.linalg.solve(rack, pen)
            close = np.min(np.linalg.norm(wells-1000*relative[:3, 3], axis=1)) < 4.
            contact = forces.read(limits.contact_n)
            times.append(timer.update(placed=close and tilt_deg(relative) < 7. and contact.released,
                                      contact=contact.support[0, 2] > limits.support_n))
        resting = []
        for name, sensor, timer, z in self.desk:
            pose = body_pose(self.bodies[name])
            contact = sensor.read(limits.contact_n)
            flat = abs(pose[2, 3]-z) < .001 and tilt_deg(pose) < 1.5
            resting.append(timer.update(placed=flat and contact.released,
                                        contact=contact.support[0, 2] > limits.support_n))
        closed = self.gap <= 1.
        stable = min(*times, *resting)
        metrics = dict(swatches=sum(bool(i.sites) for i in self.paper["Notes"].values()),
                       dots=len(self.ring), gap_mm=self.gap, closed=closed, stable_seconds=stable,
                       stored=sum(t >= limits.stable_s for t in times), desk_supported=min(resting) >= limits.stable_s)
        return Outcome(not self.failure and closed and stable >= limits.stable_s, metrics, self.failure)

    def _circle(self, p, pen):
        p.look("read day")
        page = p.fixture("Calendar", self.day)
        page[:3, :3] = page[:3, :3] @ p.rotation("z", 25.)
        p.guide("R", pen, page, (14.7, 0, 46), 1.56, "over date")
        p.guide("R", pen, page, (14.7, 0, 3), .72, "aim")
        p.guide("R", pen, page, (14.7, 0, -.85), .28, "touch down")
        # Trace a little past the start. The roll of the ball is passive.
        chain = p.chains["R"]
        start = chain.fk(p.current("R")[:6])
        for u in np.linspace(.0, 1., 62)[1:]:
            t = 2*np.pi*1.04*u*u*(3.-2.*u)
            point = start[:3, 3] + page[:3, :3] @ (14.7*np.array([np.cos(t)-1., np.sin(t), 0.]))
            prev = p.current("R")
            q = chain.solve(point, seed=prev[:6], rot=start[:3, :3], continuous=True)
            p.step(R=np.r_[q, prev[6]])
        p.hold(.16, "circle")
        p.guide("R", pen, page, (13., 4., 57.), .76, "lift pen")

    def play_once(self, p):
        p.look("check pens")
        rot = p.rotation("y", -30.) @ p.vertical(0)
        for i, pen in enumerate(PENS):
            p.pick("R", pen, (0, 0, 66.), rot, 38., 17.5, 194.)
            note = p.fixture("Notes", local_frame(self.objects["Notes"], "Sheet"))
            note[0, 3] += 18.-24.*i
            p.guide("R", pen, note, (0, 18, 56), .88, "over jotter")
            p.guide("R", pen, note, (0, 18, 3), .68, "aim swatch")
            p.guide("R", pen, note, (0, 18, -.85), .28, "touch jotter")
            tip = p.tcp("R")
            p.move("R", tip[:3, 3]+(0, -36, 0), rot=tip[:3, :3], linear=True, t=.88, tag="test stroke")
            p.guide("R", pen, note, (0, -38, 45), .64, "show swatch")
            p.hold(.4)
            # Read the ink actually transferred to the test sheet. No look-up of the refill order.
            found = bool(self.paper["Notes"][self.colour].sites)
            if found:
                p.mark("right ink")
                self._circle(p, pen)
                p.look("lift view")
            home = p.fixture("Stand", self.wells[i])
            p.guide("R", pen, home, (0, 0, 68), 1.88 if found else .88, "return pen")
            p.guide("R", pen, home, (0, 0, 25), .72, "align pen")
            if found:
                p.look("verify date")
            p.guide("R", pen, home, (0, 0, 1.2), .64, "insert pen")
            p.grip("R", 38., tag="let go")
            p.move("R", (*home[:2, 3], 194.), rot=rot, linear=True, t=1., tag="clear pen")
            if found:
                p.home("R", t=2.28)
                p.hold(.6, tag="review calendar")
                return
