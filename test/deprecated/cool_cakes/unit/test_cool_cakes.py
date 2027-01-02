"""Wet centres, residue on withdrawn testers and support by a real cooling rack."""

import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.definitions import cool_cakes as cakes
from tasks.registry import load_task
from test.layouts.bank import seeds_for


class BakeryTests(unittest.TestCase):
    def stage(self):
        try:
            from pxr import Usd
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for USD checks")
        return Usd.Stage.CreateInMemory()

    def test_crust_and_tins_give_no_information_about_the_centres(self):
        task = load_task("cool_cakes")
        states = {(False, True), (True, False), (True, True)}
        appearances = set()
        for pair in states:
            stage = self.stage()
            with patch.object(cakes, "centres", return_value=pair):
                task.setup(stage, seed=5)
            self.assertEqual(task.ready, pair)
            self.assertTrue(all(b.mesh.ComputeVisibility() == "invisible" for b in task.batter.values()))
            appearances.add((task.instruction, stage.GetRootLayer().ExportToString()))
        self.assertEqual(len(appearances), 1)
        self.assertEqual({task.layout_key(s).variant for s in seeds_for("cool_cakes")}, states)

    def test_depth_and_placement_determine_the_length_of_the_coating(self):
        task = load_task("cool_cakes")
        stage = self.stage()
        task.setup(stage, seed=5)
        a, b = task.batter.values()
        where = np.eye(4)
        for point in ((0., 0., .047), (0., .025, .02), (.035, 0., .027)):
            where[:3, 3] = point
            a.coat(where, .1)
            self.assertFalse(a.coated())
        where[:3, 3] = [0., 0., .037]
        a.coat(where, .12)
        where[:3, 3] = [0., 0., .025]
        b.coat(where, .12)
        self.assertTrue(a.coated() and b.coated())
        self.assertGreater(np.count_nonzero(b.cover), np.count_nonzero(a.cover))
        self.assertFalse(b.cover[12:].any())
        # Withdrawing the tool does not erase batter already on the lower shaft.
        before = b.cover.copy()
        where[2, 3] = .1
        b.coat(where, .1)
        b.update()
        self.assertEqual(b.mesh.ComputeVisibility(), "inherited")
        np.testing.assert_array_equal(before, b.cover)
        pts = np.asarray(b.mesh.GetPointsAttr().Get())
        visible = np.linalg.norm(pts[:, :2], axis=1) > .0018
        self.assertTrue(visible.any())
        self.assertLess(pts[visible, 2].max(), .022)

    def test_overhang_hovering_and_a_tipped_tin_do_not_count(self):
        pose = np.eye(4)
        self.assertTrue(cakes.on_surface(pose, "Tray"))
        self.assertTrue(cakes.on_surface(pose, "Rack"))
        pose[1, 3] = .039
        self.assertTrue(cakes.on_surface(pose, "Tray"))
        self.assertFalse(cakes.on_surface(pose, "Rack"))
        pose[1, 3], pose[2, 3] = 0., .005
        self.assertFalse(cakes.on_surface(pose, "Rack"))
        pose[2, 3] = 0.
        pose[:3, :3] = Rotation.from_euler("x", 10., degrees=True).as_matrix()
        self.assertFalse(cakes.on_surface(pose, "Tray"))
