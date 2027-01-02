"""A turn only counts if the loose block ends on top and the tower stays intact."""

from importlib.util import find_spec
import unittest
from unittest.mock import patch

import numpy as np

from tasks.definitions.restack_loose_block import BLUE, RestackLooseBlock, link, loose_block
from tasks.rounds import round_layouts
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

TASK = "restack_loose_block"


@unittest.skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class StackingTests(unittest.TestCase):
    def test_rounds_move_the_blocks_even_if_the_loose_piece_changes(self):
        for seed in seeds_for(TASK):
            e = Episode(TASK, seed)
            key = e.task.layout_key(seed)
            for name, delta in zip(("BlueA", "BlueC", "FourthA", "FourthC"), key.offsets_mm, strict=True):
                start = e.start[link(name)][:2, 3]
                nominal = e.task.config.objects[name].position[:2]
                np.testing.assert_allclose(1000.*(start-nominal), delta, atol=.001)
        for run in range(3):
            keys = [RestackLooseBlock.layout_key(s) for s in round_layouts(TASK, run)]
            for i, a in enumerate(keys):
                for b in keys[:i]:
                    error = np.subtract(a.offsets_mm, b.offsets_mm)
                    self.assertGreaterEqual(np.linalg.norm(error, axis=1).max(), 1.)

    def test_only_one_shorter_block_at_identical_starting_positions(self):
        from pxr import UsdGeom

        self.assertEqual({loose_block(seed) for seed in seeds_for(TASK)}, set(BLUE))
        first = None
        for candidate in BLUE:
            with patch("tasks.definitions.restack_loose_block.loose_block", return_value=candidate):
                e = Episode(TASK, 1)
            if first is None:
                first = e
            self.assertEqual(e.task.instruction, first.task.instruction)
            for key in e.start:
                np.testing.assert_array_equal(e.start[key], first.start[key])
            for name in BLUE:
                shape = e.stage.GetPrimAtPath("/World/"+link(name)+"/Collision/Timber")
                transform = np.asarray(UsdGeom.Xformable(shape).GetLocalTransformation()).T
                height = float(UsdGeom.Cube(shape).GetSizeAttr().Get()) * transform[2, 2]
                self.assertAlmostEqual(height*1000., 21.72 if name == candidate else 22., places=4)

    def turn(self, *, seed=1, angle=90., height=22., offset=0., lateral=0., wrong=False):
        e = Episode(TASK, seed)
        name = e.task.loose
        if wrong:
            name = next(k for k in BLUE if k != name)
        key = link(name)
        e.hold(key)
        e.bodies[key].set(e.start["TopB"] @ pose(x=offset, y=lateral, z=height, yaw=angle))
        e.loads[key, "TopB"] = .32
        return e, key

    def test_seated_crosspiece_must_rest_after_both_hands_let_go(self):
        for seed in seeds_for(TASK)[:3]:
            e, key = self.turn(seed=seed)
            e.fingers["TopA"] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
            self.assertTrue(e.wait().success)
            e.loads.clear()
            self.assertTrue(e.wait().success)
            e.fingers[key] = 1
            self.assertFalse(e.wait().success)

    def test_a_crosspiece_may_start_either_outside_row(self):
        for offset in (-28., 28.):
            e, _ = self.turn(offset=offset)
            self.assertTrue(e.wait().success)

    def test_missing_support_wrong_block_and_placement(self):
        for bad in [dict(wrong=True), dict(angle=0.), dict(offset=40.), dict(lateral=15.), dict(height=26.), {}]:
            with self.subTest(**bad):
                e, _ = self.turn(**bad)
                if not bad:
                    e.loads.clear()
                self.assertFalse(e.wait().success)

    def test_dismantling_then_rebuilding_the_tower_does_not_count(self):
        e, _ = self.turn()
        block = "SecondA"
        e.bodies[block].set(e.start[block] @ pose(x=22.))
        e.tick()
        e.bodies[block].set(e.start[block])
        self.assertFalse(e.wait().success)


if __name__ == "__main__":
    unittest.main()
