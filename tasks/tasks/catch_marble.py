"""Release a marble and slide a receiving cup beneath its actual outlet."""

from itertools import product

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice
from tasks.base import BaseTask, Config, Outcome, StableRelease
from tasks.base import body_pose, local_frame, report_contacts
from tasks.contacts import Contacts
from tasks.handling import WorkstationConfig

LANES_MM = {"far": -52, "middle": 0, "near": 52}
DECK_CORNERS = np.array([(x, y, 0., 1.) for x, y in product((-.215, .195), (-.091, .091))]).T


class Success(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    board_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class SorterConfig(WorkstationConfig):
    assets = {"Run": "marble_run", "Gate": "marble_gate", "Cup": "marble_cup", "Marble": "acetal_marble"}
    success: Success


def layout(seed):
    return (sample_choice(seed, "sorter.lane", LANES_MM),
            sample_choice(seed, "sorter.carriage", (-26, 26)))


def _slide(stage, run, part, limits, drag, start=0.):
    from pxr import Gf, UsdPhysics

    anchor = local_frame(run, part.GetName()+"Slide")[:3, 3]
    anchor[1] += start
    joint = UsdPhysics.PrismaticJoint.Define(stage, part.GetPath().AppendChild("Slide"))
    joint.CreateBody0Rel().SetTargets([run.GetPath()])
    joint.CreateBody1Rel().SetTargets([part.GetPath()])
    joint.CreateAxisAttr("Y")
    joint.CreateLocalPos0Attr(Gf.Vec3f(*anchor))
    joint.CreateCollisionEnabledAttr(False)
    joint.CreateLowerLimitAttr(limits[0]-start)
    joint.CreateUpperLimitAttr(limits[1]-start)
    # A passive bearing. No target displacement, only viscous resistance.
    drive = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "linear")
    drive.CreateTypeAttr("force")
    drive.CreateDampingAttr(drag)


class Task(BaseTask):
    Config = SorterConfig

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        self.lane, self.start_mm = layout(seed)
        run = self.objects["Run"]
        selector = run.GetVariantSet("lane")
        if set(selector.GetVariantNames()) != LANES_MM.keys():
            raise ValueError(f"{run.GetPath()} needs three lane variants")
        selector.SetVariantSelection(self.lane)
        world = np.asarray(UsdGeom.Xformable(run).GetLocalTransformation()).T
        for name, frame in (("Gate", "GateSlide"), ("Cup", "CupSlide"), ("Marble", "Start")):
            part = self.objects[name]
            pose = world @ local_frame(run, frame)
            if not np.allclose(pose, np.asarray(UsdGeom.Xformable(part).GetLocalTransformation()).T, atol=1e-6):
                raise ValueError(f"{name} must start at Run/{frame} before applying the layout")
            if name == "Cup":
                pos = pose[:3, 3] + .001 * self.start_mm * world[:3, 1]
                UsdGeom.XformCommonAPI(part).SetTranslate(Gf.Vec3d(*pos))
            report_contacts(part)
        _slide(stage, run, self.objects["Gate"], (0., .024), 3.5)
        _slide(stage, run, self.objects["Cup"], (-.055, .055), 5., .001*self.start_mm)

    def reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._run, self._gate, self._cup, self._ball = [
            bodies["/World/"+name] for name in ("Run", "Gate", "Cup", "Marble")]
        self._initial = body_pose(self._run)
        self._gate_contacts = Contacts(simulation, "/World/Gate")
        self._cup_contacts = Contacts(simulation, "/World/Cup")
        self._ball_contacts = Contacts(simulation, "/World/Marble", "/World/Cup")
        self._release = StableRelease(simulation, self.config.success, self._run, self._gate, self._cup, self._ball)
        self._gate_touched = self._cup_touched = self._supported = False
        self._opened = self._slid = self._rolling = self._exited = self._caught = False
        self._failure = None

    def evaluate(self):
        limits = self.config.success
        board = body_pose(self._run)
        inverse = np.linalg.inv(board)
        movement = float(1000 * np.linalg.norm((board-self._initial) @ DECK_CORNERS, axis=0).max())
        gate = float(1000 * (inverse @ body_pose(self._gate))[1, 3])
        cup = inverse @ body_pose(self._cup)
        cup_y = float(1000 * cup[1, 3])
        ball = inverse @ body_pose(self._ball)
        x, y, z = 1000 * ball[:3, 3]
        gate_contact = self._gate_contacts.read(limits.contact_n)
        cup_contact = self._cup_contacts.read(limits.contact_n)
        ball_contact = self._ball_contacts.read(limits.contact_n)

        # A slider may coast after the finger leaves it.
        self._gate_touched |= gate_contact.touched
        self._cup_touched |= cup_contact.touched
        if self._gate_touched and gate >= 12:
            self._opened = True
        if self._cup_touched and abs(cup_y-self.start_mm) >= 10:
            self._slid = True
        if self._opened and -100 <= x <= 35 and abs(y-LANES_MM[self.lane]) < 4 and z > 105:
            self._rolling = True
        if self._rolling and -190 < x < -154 and abs(y-LANES_MM[self.lane]) < 5 and z > 82:
            self._exited = True

        # 54 x 40 mm cavity, 18 mm ball, 66 mm rim. Require genuine descent
        # below the lip and contact with the 30 mm high bottom lining.
        dx, dy, h = 1000 * (np.linalg.inv(cup) @ ball)[:3, 3]
        inside = bool(abs(dx) <= 18.3 and abs(dy) <= 11.3)
        if not self._caught and h <= 57:
            if self._exited and self._slid and inside and h >= 38:
                self._caught = True
            else:
                self._failure = "missed_cup"
        if not ball_contact.released:
            self._failure = "marble_touched"
        if movement > limits.board_motion_mm:
            self._failure = "run_moved"
        released = gate_contact.released and cup_contact.released and ball_contact.released
        # The ball may sleep while a finger still holds the gate. Latch liner
        # support only as long as the ball remains seated, then time release.
        seated = bool(self._caught and inside and abs(h-39.) <= .5)
        supported = float(ball_contact.support[0] @ board[:3, 2]) > limits.support_n
        self._supported = seated and (self._supported or supported)
        stable = self._release.update(placed=self._supported and released, contact=self._supported)
        metrics = dict(lane=self.lane, start_mm=self.start_mm, gate_mm=gate, cup_mm=cup_y, board_motion_mm=movement,
                       opened=self._opened, slid=self._slid, rolling=self._rolling, exited=self._exited,
                       caught=self._caught, released=released, supported=self._supported, stable_seconds=stable)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
