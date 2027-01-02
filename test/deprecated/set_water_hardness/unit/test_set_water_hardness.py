"""Tests of local reagent uptake, display controls and paired hidden water samples."""

from unittest.mock import patch
import unittest

import numpy as np

from tasks.definitions import set_water_hardness as coffee
from tasks.registry import load_task
from test.layouts.bank import seeds_for


class HardnessTests(unittest.TestCase):
    def test_only_wetted_paper_develops_after_removal(self):
        points = [[-.00138, 0., .008+i*.012] for i in range(4)]

        def advance(strip, height, ticks, hardness, offset=0.):
            where = np.eye(4)
            where[:3, 3] = (offset, 0., height)
            for _ in range(ticks):
                strip.step(where, .070, hardness, .004)
            return sum(c[0] > c[1] for c in strip.colours)

        for level in coffee.LEVELS:
            strip = coffee.Reagent(points)
            self.assertEqual(advance(strip, .015, 1000, level, offset=.065), 0)
            self.assertEqual(advance(strip, .015, 110, level), 0)
            self.assertEqual(advance(strip, .090, 900, level), 0)
            self.assertEqual(advance(strip, .015, 260, level), 0)
            self.assertEqual(advance(strip, .090, 35, level), 0)
            self.assertEqual(advance(strip, .090, 1000, level), level)
        strip = coffee.Reagent(points)
        advance(strip, .044, 270, 4)
        self.assertEqual(advance(strip, .090, 1000, 4), 2)

    def test_button_must_be_depressed_and_released(self):
        panel = coffee.Panel(4)
        plus, ok = coffee.KEYS
        self.assertIsNone(panel.saved)
        for travel, touched in ((.0, True), (1.5, True), (2.2, False)):
            self.assertFalse(panel.update(plus, travel, touched, 1.65))
        self.assertTrue(panel.update(plus, 2., True, 1.65))
        for travel in (2.1, 1.1, 1.9, 2.2):
            self.assertFalse(panel.update(plus, travel, True, 1.65))
        self.assertEqual(panel.level, 1)
        self.assertTrue(panel.update(ok, 2., True, 1.65))
        self.assertEqual(panel.saved, 1)
        panel.update(plus, .1, False, 1.65)
        self.assertTrue(panel.update(plus, 1.9, True, 1.65))
        self.assertEqual(panel.level, 2)
        self.assertIsNone(panel.saved)

    def test_every_hardness_has_the_same_initial_appearance(self):
        try:
            from pxr import Usd
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for USD checks")
        task = load_task("set_water_hardness")
        scenes = set()
        for level in coffee.LEVELS:
            stage = Usd.Stage.CreateInMemory()
            with patch.object(coffee, "mineral_content", return_value=level):
                task.setup(stage, seed=11)
            self.assertEqual(task.hardness, level)
            self.assertEqual(task.panel.level, 1)
            self.assertTrue(all(pad.Get()[0] < pad.Get()[1] for pad in task.pads))
            scenes.add((task.instruction, stage.GetRootLayer().ExportToString()))
            task.panel.update(coffee.KEYS[1], 2., True, 1.65)
            task._show_display()
            self.assertGreater(task.status.Get()[1], .9)
        self.assertEqual(len(scenes), 1)
        layouts = [task.layout_key(s) for s in seeds_for("set_water_hardness")]
        self.assertEqual({v.variant for v in layouts}, set(coffee.LEVELS))
        self.assertEqual({(v.variant-v.setting) % 4 for v in layouts}, set(range(4)))
