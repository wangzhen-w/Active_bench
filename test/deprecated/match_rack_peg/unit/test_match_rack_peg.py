"""The lip, the floor and the loaded dowel must agree on the missing length."""

from importlib.util import find_spec
from itertools import permutations, product
from unittest import TestCase, skipUnless

from tasks.definitions.match_rack_peg import PINS, layout, socket_fit
from tasks.registry import load_task
from test.physics.fixtures import Episode, pose


class PegLengths(TestCase):
    def test_bore_depth_is_independent_of_stock_order(self):
        combinations = {(key.variant, key.setting) for key in map(layout, range(300))}
        self.assertEqual(combinations, set(product((25, 45, 65), permutations(range(3)))))

    def test_both_ends_and_alignment_matter(self):
        limits = load_task("match_rack_peg", check_assets=False).config.success
        self.assertTrue(socket_fit(pose(), 85., 45., 40., limits)[0])
        for transform, length in ((pose(z=20.), 65.), (pose(), 105.), (pose(x=3.), 85.), (pose(tilt=6.), 85.)):
            with self.subTest(length=length, transform=transform):
                self.assertFalse(socket_fit(transform, length, 45., 40., limits)[0])


@skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class Installation(TestCase):
    def test_rule_and_pin_make_distinct_contacts(self):
        for depth in (25, 45, 65):
            seed = next(i for i in range(100) if layout(i).variant == depth)
            e = Episode("match_rack_peg", seed)
            t = e.task
            self.assertAlmostEqual(t.depth, depth)
            self.assertAlmostEqual(t.lengths[t.item], depth+40)
            floor = e.start["Rail"] @ t.floor
            e.bodies["Rule"].set(floor)
            self.assertFalse(e.tick().metrics["rule_reached_bottom"])
            e.loads["Rule", "Rail"] = .1
            self.assertTrue(e.tick().metrics["rule_reached_bottom"])
            e.bodies["Rule"].set(e.start["Rule"])
            e.loads.clear()
            e.hold(t.item)
            e.bodies[t.item].set(floor)
            self.assertFalse(e.wait().success)
            e.loads[t.item, "Rail"] = .18
            e.fingers[t.item] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
            self.assertTrue(e.wait().success)
            spare, other = (k for k in PINS if k != t.item)
            e.bodies[spare].set(e.start[t.item] @ pose(yaw=90.))
            self.assertTrue(e.wait().success, "a round spare may turn and change sockets")
            e.bodies[spare].set(e.start[other])
            self.assertFalse(e.wait().success, "spares need distinct sockets")
            e.bodies[spare].set(e.start[spare] @ pose(tilt=12.))
            self.assertFalse(e.wait().success)
            e.bodies[spare].set(e.start[spare] @ pose(x=30.))
            self.assertFalse(e.wait().success)
            e.bodies[spare].set(e.start[spare])
            e.bodies["Rail"].set(e.start["Rail"] @ pose(y=9.))
            e.tick()
            e.bodies["Rail"].set(e.start["Rail"])
            self.assertFalse(e.wait().success)
