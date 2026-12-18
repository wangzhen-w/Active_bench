"""Two physically independent supports and hidden offsets on a freestanding picture wall."""

from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.definitions.hang_picture import layout
from tasks.registry import load_task
from test.fixtures import Episode, pose


class PictureLayouts(unittest.TestCase):
    def test_factorial_offsets(self):
        spec = load_task("hang_picture", check_assets=False).config
        self.assertEqual(spec.table, "robot_island")
        self.assertCountEqual(map(layout, spec.evaluation_seeds),
                              product((-14, 14), ("Left", "Right"), (-12, 12), (-9, 9)))


@unittest.skipUnless(find_spec("pxr"), "Run with scripts/usd_python.sh")
class HangerTests(unittest.TestCase):
    def target(self, e):
        return e.start["Wall/LeftHook"] @ e.task._seats[0] @ np.linalg.inv(e.task._bridges[0])

    def test_same_front_different_mount_and_same_wall(self):
        from pxr import UsdGeom

        a, b = Episode("hang_picture", 0), Episode("hang_picture", 53)
        cue = a.task.config.cue
        self.assertTrue(cue.require_all)
        for path in cue.paths:
            self.assertTrue(UsdGeom.Mesh(a.stage.GetPrimAtPath(path)))
        for path in a.start:
            np.testing.assert_array_equal(a.start[path], b.start[path])
        for index, side in enumerate(("Left", "Right")):
            np.testing.assert_allclose(self.target(a) @ a.task._bridges[index],
                                       a.start["Wall/"+side+"Hook"] @ a.task._seats[index], atol=1e-7)
        self.assertAlmostEqual(abs(self.target(a)[1, 3]-self.target(b)[1, 3]), .024, places=6)
        b.hold("Picture")
        b.loads["Picture", "Wall/LeftHook"] = b.loads["Picture", "Wall/RightHook"] = 2.2
        b.bodies["Picture"].set(self.target(a))
        self.assertFalse(b.wait().success)
        b.bodies["Picture"].set(self.target(b))
        self.assertTrue(b.wait().success)

    def test_level_is_not_sufficient_when_only_one_side_is_supported(self):
        e = Episode("hang_picture")
        e.hold("Picture")
        e.bodies["Picture"].set(self.target(e))
        e.loads["Picture", "Wall/LeftHook"] = 4.54
        self.assertFalse(e.wait().success)
        e.loads.clear()
        e.loads["Picture", "Wall/RightHook"] = 4.54
        self.assertFalse(e.wait().success)
        e.fingers["Picture"] = 1
        e.loads["Picture", "Wall/LeftHook"] = e.loads["Picture", "Wall/RightHook"] = 2.27
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertFalse(e.tick().success)
        e.loads.clear()
        asleep = e.wait()
        self.assertTrue(asleep.success)
        self.assertAlmostEqual(asleep.metrics["left_support_n"], 2.27)
        e.bodies["Picture"].set(self.target(e) @ pose(x=-14))
        self.assertFalse(e.tick().success)
        e.bodies["Picture"].set(self.target(e))
        self.assertFalse(e.wait().success)

    def test_both_bridges_must_stay_between_the_lips(self):
        e = Episode("hang_picture", 6)
        e.hold("Picture")
        e.loads["Picture", "Wall/LeftHook"] = e.loads["Picture", "Wall/RightHook"] = 2.27
        for error in (pose(z=7), pose(x=-11), pose(y=12), pose(yaw=5), pose(tilt=4)):
            e.bodies["Picture"].set(self.target(e) @ error)
            self.assertFalse(e.wait().success)
        e.bodies["Picture"].set(self.target(e))
        self.assertTrue(e.wait().success)

    def test_dropped_frame_and_displaced_partition_fail_immediately(self):
        for name, delta, failure in (("Picture", pose(z=-240), "dropped_picture"),
                                     ("Wall/Frame", pose(x=12), "wall_moved")):
            e = Episode("hang_picture")
            e.bodies[name].set(e.start[name] @ delta)
            self.assertEqual(e.tick().failure, failure)
            e.bodies[name].set(e.start[name])
            self.assertEqual(e.tick().failure, failure)
