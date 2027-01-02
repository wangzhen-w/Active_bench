"""The retired game has a free ball and an independent short leg."""

import unittest

from tasks.definitions.level_pool_table import FEET, layout
from test.layouts.bank import seeds_for


class TableTests(unittest.TestCase):
    def test_layouts_cover_every_foot_and_gap(self):
        cases = [layout(seed) for seed in seeds_for("level_pool_table")]
        self.assertEqual({key for key, _ in cases}, {foot + gap for foot in FEET for gap in ("5", "8")})
        self.assertEqual({pos for _, pos in cases}, {-28, 28})
