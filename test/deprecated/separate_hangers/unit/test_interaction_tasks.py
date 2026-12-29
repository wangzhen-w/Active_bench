"""Check hidden alternatives and counterexamples without using demonstration trajectories."""

from importlib.util import find_spec
import unittest

from tasks.definitions import separate_hangers
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class BranchTests(unittest.TestCase):
    def test_same_goal_in_each_physical_alternative(self):
        name, choices, expected = ("separate_hangers", separate_hangers.layout, {"free", "resting", "hooked"})
        task = load_task(name, check_assets=False)
        seeds = seeds_for(name)
        with self.subTest(name=name):
            self.assertEqual({choices(s) for s in seeds}, expected)
            self.assertEqual({task.instruction_for(s) for s in seeds}, {task.config.instruction})
            self.assertEqual(task.config.cue.kind, "probe")


@USD
class ManipulationTests(unittest.TestCase):
    def test_taking_both_hangers_or_dragging_a_hook_is_not_a_clean_pick(self):
        e = Episode("separate_hangers")
        surface = e.task._surface * 1000.0
        e.bodies["Orange"].set(pose(z=surface + 127.0))
        e.bodies["Teal"].set(pose(z=surface + 74.0))
        e.fingers["Orange"] = 2
        self.assertFalse(e.wait().success)
        e.bodies["Teal"].set(pose(z=surface + 3.6))
        e.loads["Teal", "Table/tabletop"] = 0.31
        e.loads["Orange", "Teal"] = 0.13
        self.assertFalse(e.wait().success)
        e.loads["Orange", "Teal"] = 0.0
        self.assertTrue(e.wait().success)
        e.bodies["Orange"].set(pose(z=surface + 80.0, tilt=30.0))
        self.assertFalse(e.tick().success)
        e.bodies["Orange"].set(pose(z=surface + 127.0))
        e.fingers["Orange"] = 1
        self.assertFalse(e.wait().success)
