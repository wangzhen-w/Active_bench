"""Align two displays in depth, elevation and yaw on a floor-mounted monitor stand."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import body_pose, local_frame
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits
from tasks.core.transfer_task import corner_motion_mm


def layout(seed):
    return (sample_choice(seed, "monitor.depth", (-22, 22)),
            sample_choice(seed, "monitor.height", (-14, 14)),
            sample_choice(seed, "monitor.yaw", (-5, 5)))


class DisplayLimits(Limits):
    reference_motion_mm: PositiveFloat
    level_mm: PositiveFloat
    flush_mm: PositiveFloat
    seam_mm: PositiveFloat


class DisplayConfig(InstrumentConfig):
    device = "Stand"
    success: DisplayLimits


class AlignDualMonitors(InstrumentTask):
    Config = DisplayConfig
    links = ("Frame", "LeftLift", "LeftArm", "Left", "RightLift", "RightArm", "Right")

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom, UsdPhysics

        super().setup(stage, seed=seed)
        depth, height, yaw = layout(seed)
        # The reference clamps are locked at independently sampled detents.
        for name, x, z in (("LeftLift", 0, height), ("LeftArm", depth, height), ("Left", depth, height)):
            prim = self.device.GetChild(name)
            pos = UsdGeom.Xformable(prim).GetLocalTransformation().ExtractTranslation()
            UsdGeom.XformCommonAPI(prim).SetTranslate(pos + Gf.Vec3d(x, 0, z)*.001)
        for name, delta in (("Clamp", (0, 0, height)), ("Lock", (depth, 0, 0))):
            anchor = UsdPhysics.FixedJoint(self.device.GetChild(name)).GetLocalPos0Attr()
            anchor.Set(anchor.Get() + Gf.Vec3f(*delta)*.001)
        right = self.device.GetChild("Right")
        UsdGeom.XformCommonAPI(right).SetRotate(Gf.Vec3f(0, 0, yaw))
        self._grasp = local_frame(right, "Top")
        self._glass = local_frame(right, "Glass")

    def _reset(self, simulation):
        super()._reset(simulation)
        self._reference = body_pose(self.bodies["Left"])

    def play_once(self, p):
        p.look("inner edges")
        p.look("depth")
        top = p.fixture("Stand/Right", self._grasp)
        grasp = top[:3, :3] @ p.vertical(90)
        above = top[:3, 3] + [0, 0, 49]
        p.move("R", above, 90, rot=grasp, gap=31, t=2.6, tag="over bezel")
        p.move("R", top[:3, 3], 90, rot=grasp, t=1., linear=True, tag="straddle bezel")
        p.grip("R", 13.55, tag="hold frame")
        target = p.pose("Stand/Left")
        target[:3, 3] -= 300 * target[:3, 1]
        p.guide("R", "Stand/Right", target, (0, 0, 0), 1.84, "align")
        p.grip("R", 32, t=.48, wait=.32, tag="release")
        p.move("R", p.tcp("R")[:3, 3] + [0, 0, 40], 90, rot=p.tcp("R")[:3, :3],
               t=.8, linear=True, tag="clear")
        p.home("R", t=2.6)
        p.look("recheck")

    def readout(self, relative, contacts):
        limit = self.config.success
        reference = body_pose(self.bodies["Left"])
        movement = corner_motion_mm(reference, self._reference, (68, 292, 176))
        if movement > limit.reference_motion_mm:
            self.failure = self.failure or "left_screen_moved"
        # Express all four right screen corners in the actual left glass plane.
        # Checking only the inner edge would accept an angled screen with a neat seam.
        screen = np.linalg.solve(relative["Left"] @ self._glass, relative["Right"] @ self._glass)
        corners = np.array([[0, y, z] for y in (-146, 146) for z in (-88, 88)])
        error = 1000*screen[:3, 3] + corners @ screen[:3, :3].T - corners + [0, 300, 0]
        flush, seam, height = np.max(abs(error), axis=0).tolist()
        aligned = flush <= limit.flush_mm and height <= limit.level_mm and seam <= limit.seam_mm
        return contacts["Right"].touched, aligned, dict(
            flush_error_mm=flush, seam_error_mm=seam, height_error_mm=height, reference_motion_mm=movement)
