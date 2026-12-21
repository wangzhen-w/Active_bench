"""Two-handed counter cleanup with individual loose beans and a raised dustpan."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Config, Outcome, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, tilt_deg


BEANS = tuple(f"Bean{i}" for i in range(1, 7))
# The 166 mm blade and the outer rear edges of the rubber feet.
CONTACTS_MM = np.array([[-83, 0], [83, 0], [-78.5, 125], [78.5, 125]])


def layout(seed):
    return (sample_choice(seed, "sweep.offset", (-9, 9)),
            sample_choice(seed, "sweep.under", (-53, 0, 53)),
            sample_choice(seed, "sweep.scatter", (-1, 1)))


class SweepLimits(Config):
    grasp_n: PositiveFloat
    contact_n: PositiveFloat
    stroke_mm: PositiveFloat
    lift_mm: PositiveFloat
    settled_mm: PositiveFloat
    tilt_deg: float = Field(gt=0, lt=30)
    stable_s: PositiveFloat


class SweepConfig(WorkstationConfig):
    assets = {"Pan": "crumb_pan", "Brush": "crumb_brush", **dict.fromkeys(BEANS, "coffee_bean")}
    success: SweepLimits


def inside_pan(centres):
    """Bean centres relative to the pan lip in mm, clear of the open blade."""
    x, y, z = np.asarray(centres).T
    return (np.abs(x) < 78.) & (y > 55.) & (y < 121.) & (z > 14.) & (z < 39.)


def pan_support(contacts, threshold):
    """Include beans resting on other beans if the pile bears on the pan."""
    bearing = np.array([c.support[:, 2] for c in contacts]) >= threshold
    supported = bearing[:, 0].copy()
    if not supported.all() and supported.any():
        # The first column is the pan. The remaining columns omit the sensed bean.
        links = np.zeros_like(bearing)
        links[~np.eye(len(contacts), dtype=bool)] = bearing[:, 1:].ravel()
        for _ in range(len(contacts)-1):
            added = np.any(links[:, supported], axis=1) & ~supported
            if not added.any():
                break
            supported |= added
    return supported


class SweepCoffeeBeans(BaseTask):
    Config = SweepConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        shift, under, mirror = layout(seed)
        specs = self.config.objects
        for name, prim in self.objects.items():
            spec = specs[name]
            dx = shift
            if name == BEANS[-1]:
                dx += under
            elif name in BEANS:
                dx += (mirror-1) * 1000 * (spec.position[0]-specs["Pan"].position[0])
            arrange(prim, spec, dx_mm=dx)
            report_contacts(prim)
        self._grip = local_frame(self.objects["Pan"], "GripCentre")
        self._stock = local_frame(self.objects["Brush"], "GripCentre")

    def _reset(self, simulation):
        paths = ["/World/" + name for name in BEANS]
        bodies = simulation.scene.rigid_objects
        self._pan = bodies["/World/Pan"]
        self._beans = [bodies[path] for path in paths]
        self._level = body_pose(self._pan)[2, 3]
        self._handle = Contacts(simulation, "/World/Pan")
        self._brush = Contacts(simulation, "/World/Brush", *paths)
        self._load = [Contacts(simulation, path, "/World/Pan", *(j for j in paths if j != path))
                      for path in paths]
        self._sim = simulation
        self._last = simulation.physics_steps
        self._on_brush = {}
        self._swept = False
        self._settled = None
        self._failure = None

    def play_once(self, p):
        pan = p.pose("Pan")
        x, mouth, _ = pan[:3, 3]
        grip = p.fixture("Pan", self._grip)[:3, 3]
        p.move("L", grip + [0, 0, 60], -90, gap=47, t=2.48, tag="over handle")
        p.move("L", grip, -90, linear=True, t=.96, tag="at handle")
        p.grip("L", 17, t=.40, tag="hold pan")
        p.look("approach")
        rot = p.rotation("x", 30) @ p.vertical(90)
        bgrip = p.fixture("Brush", self._stock)[:3, 3]
        p.move("R", bgrip + [0, 0, 47], 90, rot=rot, gap=47, t=2.48, tag="over brush")
        p.move("R", bgrip, 90, rot=rot, linear=True, t=1., tag="at brush")
        p.grip("R", 25, t=.40, tag="hold brush")

        def guide(side, item, xyz, seconds, phase):
            target = np.eye(4)
            target[:3, 3] = xyz
            p.guide(side, item, target, [0., 0., 0.], seconds, phase)

        def sweep(px, py, depth, tag):
            guide("R", "Brush", [px, py-10., .9], 2.12, tag+" across")
            guide("R", "Brush", [px, py+39., 13.6], 1.28, tag+" up")
            guide("R", "Brush", [px, py+depth, 13.6], 1.12, tag+" sweep")
            guide("R", "Brush", [px, py+depth-13., 47.], .76, tag+" lift")

        guide("R", "Brush", [x, mouth-181., 1.], .48, "start")
        sweep(x, mouth, 85., "first")
        guide("R", "Brush", [x, -80., 47.], 1.44, "brush aside")
        guide("L", "Pan", [x, mouth, 25.], .88, "pan up")
        guide("L", "Pan", [x, mouth+122., 25.], 1.44, "inspect counter")
        p.look("under the pan")
        # Reinspect the exposed counter. Aim the second pass at the bean below tray level.
        positions = [p.pose(name)[:3, 3] for name in BEANS]
        px, py, _ = min(positions, key=lambda point: point[2])
        mx = (x+px)/2.
        px = .75*px + .25*x
        guide("L", "Pan", [mx, py+40., .1], .92, "set pan")
        guide("R", "Brush", [px, py-47., 1.], 1.44, "behind bean")
        p.look("follow brush")
        sweep(px, py+40., 67., "second")
        p.look("inside pan")
        guide("R", "Brush", [x, -58., 46.], 1.6, "clear")
        guide("L", "Pan", [mx, py+39., 54.], 1.16, "collect")
        guide("R", "Brush", [*bgrip[:2], .25], 1.32, "park")
        p.grip("R", 48., t=.44, tag="release brush")
        p.move("R", bgrip+[0, 0, 50], 90, rot=rot, t=.84, linear=True, tag="withdraw")

    def _hold_time(self, points, placed, supported):
        # Watch actual world positions. The loaded handle vibrates between the
        # fingers, and individual beans can rock even while the tray stays put.
        step = self._sim.physics_steps
        continuous = 0 <= step-self._last <= self._sim.settings.decimation
        self._last = step
        if not continuous or not placed:
            self._settled = None
        if self._settled is not None:
            since, start = self._settled
            if np.linalg.norm(points-start, axis=1).max() <= self.config.success.settled_mm:
                return (step-since) * self._sim.settings.dt
            self._settled = None
        # Sleeping bodies stop reporting forces. Require fresh support after
        # movement, a missed tick or any interruption of the grasp.
        if placed and supported:
            self._settled = step, points
        return 0.

    def _evaluate(self):
        limits = self.config.success
        pan = body_pose(self._pan)
        poses = np.stack([body_pose(b) for b in self._beans])
        centres = poses[:, :3, 3] + poses[:, :3, 2]*.00325
        if (centres[:, 2] < self._level-.006).any():
            self._failure = "bean_dropped"
        local = 1000 * (centres-pan[:3, 3]) @ pan[:3, :3]
        inside = inside_pan(local)
        held = self._handle.read(limits.grasp_n).pinched
        if not self._swept:
            brush = self._brush.read(limits.grasp_n)
            if brush.pinched:
                for i in np.flatnonzero(np.linalg.norm(brush.support, axis=1) >= limits.contact_n):
                    start = self._on_brush.setdefault(i, centres[i, :2].copy())
                    if 1000 * np.linalg.norm(centres[i, :2]-start) >= limits.stroke_mm:
                        self._swept = True
            else:
                self._on_brush.clear()

        feet = 1000 * pan[:3, 3] + CONTACTS_MM @ pan[:3, :2].T
        lift = feet[:, 2].min() - 1000 * self._level
        raised = held and lift >= limits.lift_mm and tilt_deg(pan) < limits.tilt_deg
        contacts = [c.read(limits.contact_n) for c in self._load]
        supported = pan_support(contacts, limits.contact_n)
        placed = raised and inside.all() and all(c.released for c in contacts)
        points = np.vstack([feet, 1000 * centres])
        stable = self._hold_time(points, placed, supported.all())
        metrics = dict(swept=self._swept, held=held, lift_mm=float(lift),
                       inside=int(inside.sum()), supported=int(supported.sum()), stable_seconds=stable)
        return Outcome(self._failure is None and self._swept and stable >= limits.stable_s, metrics, self._failure)
