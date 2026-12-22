import unittest
from importlib.util import find_spec

import numpy as np

from tasks.definitions import hang_mug
from tasks.registry import load_task
from test.physics.fixtures import Episode, pose
from test.layouts.bank import seeds_for

USD = unittest.skipUnless(find_spec('pxr'), 'Run with bash scripts/usd_python.sh')


@USD
class ScoringTests(unittest.TestCase):
    def test_clear_mug_loop(self):
        limits = load_task("hang_mug").config.success
        hook = pose(42, 42, 32)
        self.assertTrue(hang_mug.threaded(hook, np.eye(4), limits)[0])
        for frame in (pose(x=14), pose(z=12), pose(y=-34), pose(y=44), pose(yaw=90)):
            self.assertFalse(hang_mug.threaded(hook, frame, limits)[0])

    def test_mug_needs_upward_force_once_on_the_correct_peg(self):
        for seed in seeds_for("hang_mug"):
            e = Episode("hang_mug", seed)
            e.hold("Mug")
            e.bodies["Mug"].set(e.start["Shelf"] @ e.task._peg @ pose(-42, -42, -32))
            self.assertFalse(e.wait().success)
            e.loads["Mug", "Shelf"] = .85
            self.assertTrue(e.tick().metrics["supported"])
            e.loads.clear()
            self.assertTrue(e.wait().success)
