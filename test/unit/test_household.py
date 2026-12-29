"""Check decision pairs, sparse physical scoring and gripper contact isolation without a policy."""

from collections import Counter
from importlib.util import find_spec
from itertools import product
import unittest
from unittest.mock import Mock

import numpy as np
import torch

from tasks.core.contact_sensors import Contacts
from tasks.definitions import fit_clevis_pin
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class LayoutTests(unittest.TestCase):
    def test_every_answer_is_paired_with_every_start(self):
        seeds = seeds_for("fit_clevis_pin")
        cases = [fit_clevis_pin.layout(seed) for seed in seeds]
        self.assertEqual({(offset, np.sign(start)) for offset, start in cases},
                         set(product((-9, 0, 9), (-1, 1))))
        self.assertGreater(min(abs(offset + start) for offset, start in cases), 16.)
        self.assertLess(max(abs(start) for _, start in cases), 30.)
        self.assertEqual(len(set(cases)), len(seeds))


    def test_distant_arm_links_cannot_form_a_grasp(self):
        sensor = Contacts.__new__(Contacts)
        sensor._view = Mock()
        sensor._dt, sensor._count, sensor._pairs = .004, 1, [(1, 2), (4, 5)]
        force = torch.zeros((1, 7, 3))
        sensor._view.get_contact_force_matrix.return_value = force
        force[0, 0, 2] = 1.
        saved = sensor.read(.02)
        self.assertTrue(saved.released)
        force.zero_()
        self.assertEqual(saved.support[0, 2], 1.)  # Later PhysX updates cannot mutate this sample.
        force[0, 1, 1] = 1.  # Camera or arm link.
        single = sensor.read(.02)
        self.assertFalse(single.released or single.touched or single.pinched)
        force[0, [2, 5], 0] = 1.
        self.assertTrue(sensor.read(.02).touched)
        self.assertFalse(sensor.read(.02).pinched)
        force[0, 3, 0] = -1.
        self.assertTrue(sensor.read(.02).pinched)


@USD
class ScoringTests(unittest.TestCase):
    def test_clevis_requires_contact_on_both_controls_and_a_protruding_pin(self):
        for seed in seeds_for("fit_clevis_pin"):
            e = Episode("fit_clevis_pin", seed)
            dx, _ = fit_clevis_pin.layout(seed)
            base = e.start["Clevis/Frame"]
            axis_z = 1000 * np.linalg.solve(base, e.start["Clevis/Pin"])[2, 3]
            e.bodies["Clevis/Lug"].set(base @ pose(-dx, 0, axis_z))
            e.fingers["Clevis/Lug"] = 1
            self.assertTrue(e.tick().metrics["slid"])
            e.fingers.clear()
            e.bodies["Clevis/Pin"].set(base @ pose(0, 36, axis_z))
            self.assertFalse(e.wait().success)
            e.fingers["Clevis/Pin"] = 1
            e.bodies["Clevis/Pin"].set(base @ pose(0, 31, axis_z))
            self.assertTrue(e.tick().metrics["pressed"])
            e.fingers.clear()
            self.assertFalse(e.wait().success)
            e.bodies["Clevis/Pin"].set(base @ pose(0, 36, axis_z))
            self.assertTrue(e.wait().success)
