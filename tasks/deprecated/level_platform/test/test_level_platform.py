import unittest
from importlib.util import find_spec

import numpy as np

from tasks.definitions import level_platform
from tasks.registry import load_task
from test.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec('pxr'), 'Run with bash scripts/usd_python.sh')
from scipy.spatial.transform import Rotation


def pitch(angle):
    transform = np.eye(4)
    transform[:3, :3] = Rotation.from_euler("y", angle, degrees=True).as_matrix()
    return transform


@USD
class ScoringTests(unittest.TestCase):
    def test_level_surface_needs_load_through_both_interfaces(self):
        for seed in load_task("level_platform").config.evaluation_seeds:
            e = Episode("level_platform", seed)
            block = e.task.item
            clearance, phase = level_platform.layout(seed)
            self.assertEqual(level_platform.THICKNESS[block], clearance)
            frame = e.start["Bench/Frame"]
            top = frame @ pose(-80, 0, 58)
            e.bodies["Bench/Leaf"].set(top @ pitch(-6))
            e.fingers["Bench/Leaf"] = 1
            self.assertTrue(e.tick().metrics["raised"])
            e.hold(block)
            e.bodies[block].set(frame @ e.task._seat)
            e.bodies["Bench/Leaf"].set(top)
            e.loads[block, "Bench/Frame"] = 1.3
            self.assertFalse(e.wait().success)
            e.loads[block, "Bench/Leaf"] = -.9
            self.assertTrue(e.wait().success)
