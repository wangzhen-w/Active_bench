"""Check hidden alternatives and counterexamples without using demonstration trajectories."""

from importlib.util import find_spec
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.definitions import load_device_stands
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


def incline(angle):
    result = np.eye(4)
    result[:3, :3] = Rotation.from_euler("y", angle, degrees=True).as_matrix()
    return result


class BranchTests(unittest.TestCase):
    def test_same_goal_in_each_physical_alternative(self):
        name, choices, expected = ("load_device_stands", load_device_stands.weak_stand, {"Left", "Right"})
        task = load_task(name, check_assets=False)
        seeds = seeds_for(name)
        with self.subTest(name=name):
            self.assertEqual({choices(s) for s in seeds}, expected)
            self.assertEqual({task.instruction_for(s) for s in seeds}, {task.config.instruction})
            self.assertEqual(task.config.cue.kind, "probe")


@USD
class ManipulationTests(unittest.TestCase):
    def test_empty_stands_have_identical_geometry_and_different_torque_limits(self):
        from pxr import UsdPhysics

        for seed in (0, 1):
            e = Episode("load_device_stands", seed)
            for side in ("Left", "Right"):
                stand = e.task.objects[side]
                hinge = stand.GetChild("Tilt")
                drive = UsdPhysics.DriveAPI.Get(hinge, "angular")
                self.assertAlmostEqual(
                    drive.GetMaxForceAttr().Get(),
                    0.09 if side == load_device_stands.weak_stand(seed) else 0.22,
                )
                self.assertEqual(drive.GetTargetPositionAttr().Get(), -25.0)
                self.assertEqual(
                    stand.GetPrimStack()[-1].layer.identifier,
                    e.task.objects["Right"].GetPrimStack()[-1].layer.identifier,
                )
            left = np.linalg.solve(e.start["Left/Base"], e.start["Left/Back"])
            right = np.linalg.solve(e.start["Right/Base"], e.start["Right/Back"])
            np.testing.assert_allclose(left, right, atol=1e-7)

    def test_both_screens_must_be_supported_upright_and_hands_off(self):
        e = Episode("load_device_stands", 0)
        for item, side, height in (("Tablet", "Left", 154.0), ("Phone", "Right", 148.0)):
            ref = e.start[side + "/Back"]
            e.bodies[item].set(ref @ pose(x=9.0, z=height * 0.5))
        e.loads["Phone", "Right/Back"] = 1.77
        self.assertFalse(e.wait().success)
        e.loads["Tablet", "Left/Back"] = 4.21
        e.fingers["Left/Back"] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        back = e.start["Left/Back"]
        e.bodies["Tablet"].set(back @ pose(x=9.0, z=82.0))
        self.assertFalse(e.tick().success)
        e.bodies["Tablet"].set(back @ pose(x=9.0, z=77.0, yaw=180.0))
        self.assertFalse(e.wait().success)
        folded = back @ incline(-38.0)
        e.bodies["Left/Back"].set(folded)
        e.bodies["Tablet"].set(folded @ pose(x=9.0, z=77.0))
        self.assertFalse(e.wait().success)
