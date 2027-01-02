"""A cover sitting over the neck is different from a closed bayonet."""

from importlib.util import find_spec
import unittest

from tasks.definitions.lock_food_flask import engagement, layout
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


class Bayonet(unittest.TestCase):
    def test_the_four_entries_are_interchangeable(self):
        self.assertEqual({layout(s).variant for s in range(20)}, {16, 29, 47, 58, 74})
        for offset in range(0, 360, 90):
            seated, gap, turn = engagement(pose(yaw=47.+offset), 47.)
            self.assertTrue(seated)
            self.assertAlmostEqual(gap, 0.)
            self.assertAlmostEqual(turn, 0.)
            self.assertAlmostEqual(engagement(pose(yaw=21.+offset), 47.)[2], 26.)
            self.assertAlmostEqual(engagement(pose(yaw=73.+offset), 47.)[2], -26.)

    def test_the_lugs_must_clear_the_rim(self):
        for cap in (pose(z=14.), pose(z=3.), pose(x=4.), pose(tilt=6.)):
            self.assertFalse(engagement(cap, 29.)[0])


@unittest.skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class FlaskScoring(unittest.TestCase):
    @staticmethod
    def place_lid(e, turn, height=0.):
        rim = e.start["Flask"] @ e.task._rim
        e.bodies["Lid"].set(rim @ pose(z=height, yaw=e.task._index-turn))

    def test_a_supported_lid_must_enter_the_slot_and_turn_in_the_locking_direction(self):
        for seed in seeds_for("lock_food_flask"):
            with self.subTest(seed=seed):
                e = Episode("lock_food_flask", seed)
                e.loads["Lid", "Flask"] = 1.
                self.place_lid(e, 25.)
                self.assertFalse(e.wait().success, "cannot skip entry into the slot")
                for turn in (0., -25., 12.):
                    self.place_lid(e, turn)
                    self.assertFalse(e.wait().success)
                self.place_lid(e, 25.)
                self.assertFalse(e.tick().success, "the lid has just reached the stop")
                self.assertTrue(e.wait().success)
                self.place_lid(e, 25., height=14.)
                self.assertFalse(e.tick().success)
                self.place_lid(e, 25.)
                self.assertFalse(e.wait().success, "lifting clear cancels the earlier entry")

    def test_support_and_release_are_both_required_and_the_flask_must_stay_put(self):
        e = Episode("lock_food_flask")
        self.place_lid(e, 0.)
        e.tick()
        self.place_lid(e, 25.)
        self.assertFalse(e.wait().success, "the lid has no load on the rim")
        e.loads["Lid", "Flask"] = 1.
        for part in ("Flask", "Lid"):
            e.fingers[part] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
        self.assertTrue(e.wait().success)
        e.bodies["Flask"].set(e.start["Flask"] @ pose(x=10.))
        self.assertEqual(e.tick().failure, "flask_displaced")
        e.bodies["Flask"].set(e.start["Flask"])
        self.assertFalse(e.wait().success)
