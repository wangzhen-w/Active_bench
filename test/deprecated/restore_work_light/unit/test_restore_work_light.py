"""The lamp depends on an electrical path through two correctly seated caps."""

from unittest import TestCase

import numpy as np

from tasks.core.transfer_task import in_rack
from tasks.definitions.restore_work_light import closed, layout, seated
from test.physics.fixtures import pose


class Continuity(TestCase):
    def test_two_terminals_and_no_plastic_stops(self):
        left, right = (-20., 4., -6.), (20., -4., -6.)
        self.assertTrue(closed([left, right]))
        self.assertTrue(closed([right, left, right]))
        for missing in ([], [left, left], [left, (26., 0., -6.)], [right, (-20., 0., .2)]):
            self.assertFalse(closed(missing))

    def test_cartridges_may_roll_or_swap_ends(self):
        self.assertTrue(seated(pose(tilt=37.)))
        self.assertTrue(seated(pose(yaw=180.)))
        self.assertFalse(seated(pose(yaw=90.)))
        self.assertFalse(seated(pose(y=5.)))
        self.assertFalse(seated(pose(z=3.)))
        self.assertEqual({layout(s).variant for s in range(30)}, {0, 1, 2})

    def test_spare_cartridges_can_use_any_two_seats_on_the_moving_rack(self):
        slots = np.stack([pose(y=y) for y in (-64., 0., 64.)])
        rack = pose(y=2., yaw=1.)
        parts = {"First": rack @ slots[2] @ pose(yaw=180.), "Third": rack @ slots[1]}

        def stored():
            return in_rack(rack, slots, parts, lambda _, relative: seated(relative))

        self.assertTrue(stored())
        parts["First"] = rack @ slots[1]
        self.assertFalse(stored())
        parts["First"] = rack @ slots[0] @ pose(z=6.)
        self.assertFalse(stored())
