import unittest
from importlib.util import find_spec

from tasks.definitions import replace_air_filter
from tasks.registry import load_task
from test.physics.fixtures import Episode, pose
from test.layouts.bank import seeds_for

USD = unittest.skipUnless(find_spec('pxr'), 'Run with bash scripts/usd_python.sh')


@USD
class ScoringTests(unittest.TestCase):
    def test_filter_clearances(self):
        task = load_task("replace_air_filter")
        for frame in (pose(yaw=180), pose(x=2.3), pose(z=1), pose(y=1.9, yaw=1), pose(tilt=4)):
            self.assertFalse(replace_air_filter.fit(frame, (92, 20), task.config.success)[0])
        self.assertTrue(replace_air_filter.fit(pose(yaw=180), (94, 21), task.config.success, reversible=True)[0])

    def test_installed_filter_alone_or_backwards_is_incomplete(self):
        for seed in seeds_for("replace_air_filter"):
            e = Episode("replace_air_filter", seed)
            e.hold("Used")
            e.bodies["Used"].set(e.start["Caddy"] @ e.task._park @ pose(yaw=180))
            e.loads["Used", "Caddy"] = .3
            self.assertFalse(e.wait().success)
            e.loads.clear()
            e.hold("Spare")
            target = e.start["Cleaner"] @ e.task._seat
            e.bodies["Spare"].set(target @ pose(yaw=180))
            e.loads["Spare", "Cleaner"] = .3
            self.assertFalse(e.wait().success)
            e.bodies["Spare"].set(target)
            self.assertTrue(e.wait().success)
            e.bodies["Used"].set(e.start["Used"])
            self.assertFalse(e.tick().success)
