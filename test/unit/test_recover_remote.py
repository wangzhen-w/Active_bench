"""Check the hidden approach lanes and force history of the remote recovery task."""

from importlib.util import find_spec
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.core.contact_sensors import ContactState
from tasks.definitions import recover_remote as recovery
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.layouts.factors import assert_factors


def pose(x, y=0, z=0, yaw=0):
    matrix = np.eye(4)
    matrix[:3, :3] = Rotation.from_euler("z", yaw, degrees=True).as_matrix()
    matrix[:3, 3] = np.array([x, y, z]) * .001
    return matrix


class LayoutTests(unittest.TestCase):
    def test_handle_position_does_not_reveal_the_approach(self):
        seeds = seeds_for("recover_remote")
        actual = [recovery.layout(seed) for seed in seeds]
        assert_factors(self, actual,
                       (0, 11), (-64, 0, 64), (-13, 13))


    def test_whole_case_must_clear_front_and_inside_of_hook(self):
        # The rotated footprint reaches farther forward than the unrotated one.
        self.assertGreater(recovery.clearance_mm(pose(-68)), 20)
        self.assertLess(recovery.clearance_mm(pose(-68, yaw=22)), 20)
        self.assertGreater(recovery.tool_gap_mm(pose(-250, -29)), 4)
        self.assertLess(recovery.tool_gap_mm(pose(-261, -29)), 1)  # Toe still engaged.
        self.assertLess(recovery.tool_gap_mm(pose(-250, -24)), 1)  # Rail still alongside.
        self.assertLess(recovery.tool_gap_mm(pose(76)), 0)        # Handle overlaps.

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_initial_three_cameras_cannot_see_the_case(self):
        from pxr import Usd, UsdGeom

        from env.environment import Environment
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        env = Environment()
        stage = env.compose(Usd.Stage.CreateInMemory())
        eyes = []
        for name in ("cam_head", "cam_left_wrist", "cam_right_wrist"):
            camera = env.cameras.get_camera(stage, name)
            eyes.append(np.array(UsdGeom.Xformable(camera).ComputeLocalToWorldTransform(0)).T[:3, 3] * 1000)
        low = load_views("recover_remote")["under the stereo"]["q"][-1]
        eye = offline_chains()["C"].fk(low)[:3, 3] + [0., 0., TABLE_HEIGHT]

        task = load_task("recover_remote")
        for seed in seeds_for("recover_remote"):
            with self.subTest(seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                bounds = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])

                def box(path):
                    extent = bounds.ComputeWorldBound(stage.GetPrimAtPath(path)).ComputeAlignedBox()
                    return np.array([extent.GetMin(), extent.GetMax()]) * 1000

                left, right = box("/World/Stereo/Visuals/Cabinet")
                start, end = box("/World/Remote")
                corners = np.array(list(product(*zip(start, end))))
                # Every ray enters the flat part of the cabinet's underside.
                for origin in eyes:
                    ray = corners - origin
                    hits = origin + ray * ((left[2] - origin[2]) / ray[:, 2:3])
                    self.assertTrue((hits[:, 0] > left[0] + 2).all() and (hits[:, 0] < right[0] - 2).all())
                    self.assertTrue((hits[:, 1] > left[1] + 15).all() and (hits[:, 1] < right[1] - 15).all())
                # The lower view exposes the coloured seam between the two front legs.
                a, b = box("/World/Remote/Visuals/Bumper")
                edge = np.array([a[0], (a[1]+b[1])/2, (a[2]+b[2])/2])
                ray = edge - eye
                cross = eye + ray * ((left[0] - eye[0]) / ray[0])
                self.assertLess(cross[2], left[2] - 1)
                self.assertLess(abs(cross[1] - (left[1]+right[1])/2), 173)


class ScoringTests(unittest.TestCase):
    def setUp(self):
        self.task = load_task("recover_remote")
        self.task._front = pose(-87)
        self.sim = SimpleNamespace(physics_steps=0, settings=SimpleNamespace(decimation=1, dt=.01))
        self.sim.scene = SimpleNamespace(rigid_objects={})
        still = SimpleNamespace(norm=lambda: 0.)
        for name, frame in (("Remote", pose(147)), ("Stereo", pose(120)), ("Hook", pose(-310, -180))):
            data = SimpleNamespace(root_lin_vel_w=[still], root_ang_vel_w=[still])
            body = SimpleNamespace(data=data, frame=frame)
            self.sim.scene.rigid_objects["/World/" + name] = body
        poses = patch.object(recovery, "body_pose", lambda b: b.frame)
        poses.start()
        self.addCleanup(poses.stop)
        with patch.object(recovery, "Contacts", side_effect=lambda *_: SimpleNamespace()):
            self.task.reset(self.sim)
        self.remote = self.task._remote

    def tick(self, *, pinch=False, force=0., touch=False, tool=0., case=0., n=1):
        self.task._tool.read = lambda _: ContactState(np.array([[0, 0, tool]]), pinch, pinch, not pinch)
        self.task._target.read = lambda _: ContactState(np.array([[force, 0, 0], [0, 0, case]]),
                                                        touch, False, not touch)
        for _ in range(n):
            self.sim.physics_steps += 1
            outcome = self.task.evaluate()
        return outcome

    def pull(self):
        self.remote.frame = pose(-70)
        self.assertFalse(self.tick(pinch=True, force=-.16, case=.45).success)

    def test_pull_needs_held_tool_outward_contact_and_no_direct_grasp(self):
        for x, grip, force, touching in ((100, False, -.16, False), (40, True, .16, False),
                                          (-20, True, 0., False), (-70, True, -.16, True)):
            self.remote.frame = pose(x)
            self.tick(pinch=grip, force=force, touch=touching)
        result = self.tick(tool=1.8, case=.45, n=60)
        self.assertFalse(result.success)
        self.assertEqual(result.metrics["pulled_mm"], 0)

    def test_replaying_a_short_stroke_does_not_accumulate_credit(self):
        for x in (125, 147, 125, 147, 125):
            self.remote.frame = pose(x)
            self.tick(pinch=True, force=-.16)
        self.remote.frame = pose(-70)
        result = self.tick(tool=1.8, case=.45, n=60)
        self.assertAlmostEqual(result.metrics["pulled_mm"], 22.)
        self.assertFalse(result.success)

    def test_separate_releases_sleep_and_renewed_contact(self):
        self.pull()
        self.assertFalse(self.tick(n=60).success)
        self.assertFalse(self.tick(tool=1.8).success)
        self.assertTrue(self.tick(n=60).success)
        self.assertFalse(self.tick(touch=True).success)
        self.assertFalse(self.tick(n=60).success)
        self.assertTrue(self.tick(case=.45, n=60).success)
        self.task._hook.frame = pose(-331, -29)
        self.assertFalse(self.tick(tool=1.8, n=60).success)

    def test_moving_stereo_then_putting_it_back_fails(self):
        self.task._stereo.frame = pose(126)
        self.assertEqual(self.tick().failure, "stereo_moved")
        self.task._stereo.frame = pose(120)
        self.pull()
        self.assertFalse(self.tick(tool=1.8, case=.45, n=60).success)


if __name__ == "__main__":
    unittest.main()
