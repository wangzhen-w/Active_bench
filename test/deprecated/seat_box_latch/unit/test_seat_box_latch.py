"""The transfer requires two contacts. The useful outcome is a closed and supported lid."""

from importlib.util import find_spec
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.definitions.seat_box_latch import BOX, KEEPER, LID, layout, magnetic_force
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


def lower(e, degrees):
    panel = e.start[LID].copy()
    panel[:3, :3] = Rotation.from_euler("y", degrees, degrees=True).as_matrix()
    e.bodies[LID].set(panel)


@unittest.skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class BoxTests(unittest.TestCase):
    def test_the_print_comes_from_the_tip_only_after_picking_up_ink(self):
        angles = np.degrees(np.arctan2(12., 142.))
        offsets = set()
        for seed in seeds_for("seat_box_latch"):
            with self.subTest(seed=seed):
                e = Episode("seat_box_latch", seed)
                offset = e.task._point[1]
                offsets.add(round(1000.*offset))
                lower(e, angles)
                e.loads[LID, KEEPER] = 1.
                self.assertFalse(e.tick().metrics["printed"])
                e.loads.clear()
                e.bodies[LID].set(e.start[LID])
                # Pressing the wrong part of the pad leaves the stud dry.
                e.loads[LID, "Pad"] = 1.
                e.bodies["Pad"].set(e.start[LID] @ pose(-180., 0., -26.))
                self.assertFalse(e.tick().metrics["dyed"])
                e.bodies["Pad"].set(e.start[LID] @ pose(-142., 0., -26.))
                self.assertTrue(e.tick().metrics["dyed"])
                e.loads.clear()
                lower(e, angles)
                self.assertFalse(e.tick().metrics["printed"])
                e.loads[LID, KEEPER] = .4
                self.assertTrue(e.tick().metrics["printed"])
                self.assertAlmostEqual(e.task.print_xy[1], offset, places=6)
                self.assertFalse(e.wait().success)
        self.assertEqual(offsets, {-20, -15, -10, 10, 15, 20})

    def test_another_way_to_align_the_plate_is_valid_but_holding_it_down_is_not(self):
        for seed in (1, 6):
            e = Episode("seat_box_latch", seed)
            shift = e.task._point[1]*1000
            lower(e, 0.)
            e.loads[LID, BOX] = 1.
            e.bodies[KEEPER].set(e.start[KEEPER] @ pose(y=-shift))
            self.assertFalse(e.wait().success)
            e.bodies[KEEPER].set(e.start[KEEPER] @ pose(y=shift))
            e.fingers[LID] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
            e.loads.clear()
            self.assertFalse(e.wait().success)
            e.loads[LID, BOX] = 1.
            self.assertTrue(e.wait().success)
            lower(e, 4.)
            self.assertFalse(e.tick().success)

    def test_a_shifted_box_cannot_be_recovered_by_replacing_it(self):
        e = Episode("seat_box_latch", 1)
        e.bodies[BOX].set(e.start[BOX] @ pose(x=9.))
        self.assertEqual(e.tick().failure, "box_moved")
        e.bodies[BOX].set(e.start[BOX])
        self.assertEqual(e.tick().failure, "box_moved")

    def test_the_buttons_pull_only_near_closure(self):
        self.assertGreater(magnetic_force(.1), 5.)
        self.assertLess(magnetic_force(12.), .02)
        self.assertEqual({layout(s).variant for s in seeds_for("seat_box_latch")}, set(range(6)))
