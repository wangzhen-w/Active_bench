"""Spice selection depends on the upper pair. A successful serve requires the complete transfer."""

from importlib.util import find_spec
from itertools import product
import unittest

from tasks.definitions.fetch_spice_tin import OTHERS, TINS, layout
from tasks.registry import load_task
from test.fixtures import Episode, check_view_change, pose


class OrderTests(unittest.TestCase):
    def test_chilli_location_is_independent_of_rotor_and_lower_labels(self):
        config = load_task("fetch_spice_tin", check_assets=False).config
        combinations = []
        for seed in config.evaluation_seeds:
            angle, labels = layout(seed)
            self.assertCountEqual(labels, ("Chilli", "Basil", *OTHERS))
            combinations.append((angle, labels.index("Chilli"), labels[1:-1]))
        self.assertCountEqual(combinations, product((-6, 6), (0, 7), (OTHERS, OTHERS[::-1])))


@unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
class SpiceTests(unittest.TestCase):
    def test_top_pair_visible_only_after_looking_up(self):
        check_view_change(self, "fetch_spice_tin", {"top of the wheel": ("Tin0", "Tin7")})

    def test_cannot_skip_turn_or_pull(self):
        for seed in (0, 5):
            e = Episode("fetch_spice_tin", seed)
            tin = e.task.tin
            mat = e.start["Mat"] @ e.task.seat
            e.bodies[tin].set(mat)
            e.loads[tin, "Mat"] = 1.
            self.assertFalse(e.wait().success)
            # Turn the entire rack relative to the actual upright, keeping all tins inside.
            angle = 157.5 if tin == "Tin0" else -157.5
            drum = e.start["Wheel/Stand"] @ pose(z=360, tilt=angle)
            e.bodies["Wheel/Drum"].set(drum)
            for name in TINS:
                e.bodies[name].set(drum @ e.task.slots[name])
            self.assertFalse(e.tick().metrics["presented"])
            e.fingers["Wheel/Drum"] = 2
            self.assertTrue(e.tick().metrics["presented"])
            e.fingers.clear()
            e.bodies[tin].set(mat)
            self.assertFalse(e.wait().success)
            e.fingers[tin] = 2
            e.bodies[tin].set(drum @ e.task.slots[tin] @ pose(z=95))
            self.assertTrue(e.tick().metrics["extracted"])
            e.bodies[tin].set(mat)
            self.assertFalse(e.wait().success)
            e.fingers.clear()
            self.assertTrue(e.wait().success)
            e.bodies[tin].set(mat @ pose(tilt=8))
            self.assertFalse(e.tick().success)

    def test_other_tins_must_remain_in_their_own_sleeves(self):
        e = Episode("fetch_spice_tin")
        e.bodies["Tin3"].set(e.start["Tin3"] @ pose(z=20))
        self.assertEqual(e.tick().failure, "another_tin_displaced")
