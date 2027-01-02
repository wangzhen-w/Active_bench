"""Locating weeps on real fittings, retaining wet marks and closing the correct branch."""

import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.definitions import isolate_leak as drip
from tasks.registry import load_task
from test.layouts.bank import seeds_for


class IrrigationTests(unittest.TestCase):
    def stage(self):
        try:
            from pxr import Usd
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for USD checks")
        return Usd.Stage.CreateInMemory()

    def test_same_initial_scene_and_instruction_for_either_failure(self):
        task = load_task("isolate_leak")
        starts = set()
        for side in (0, 1):
            stage = self.stage()
            with patch.object(drip, "leaking_side", return_value=side):
                task.setup(stage, seed=7)
            self.assertEqual(task.leak, side)
            self.assertEqual(task.paper.mesh.ComputeVisibility(), "invisible")
            self.assertFalse(task.paper.spots)
            starts.add((task.instruction, stage.GetRootLayer().ExportToString()))
        self.assertEqual(len(starts), 1)
        bank = [task.layout_key(s) for s in seeds_for("isolate_leak")]
        self.assertEqual({(k.setting, k.variant) for k in bank},
                         {((a, b), i) for a in (-11., 11.) for b in (-11., 11.) for i in range(2)})

    def test_loaded_contact_must_be_on_both_the_seam_and_the_paper(self):
        # Move the whole setup, then press on an unmarked part of the sponge.
        pad = np.eye(4)
        pad[:3, 3] = [1.3, .64, .87]
        pad[:3, :3] = Rotation.from_euler("zyx", [-33., 4., 8.], degrees=True).as_matrix()
        seam = pad.copy()
        seam[:3, 3] = (pad @ [0., .054, .026, 1.])[:3]
        pts = np.array([[.103, .054, .026], [0., .054, .026], [0., -.054, .026], [0., .054, .004]])
        sites = pts @ pad[:3, :3].T + pad[:3, 3]
        self.assertIsNone(drip.sample_wick(sites, np.array([1., .01, .3, 1.]), pad, seam, .022))
        loads = np.array([1., .3, .3, 1.])
        xy = drip.sample_wick(sites, loads, pad, seam, .022)
        np.testing.assert_allclose(xy, [0., .054], atol=1e-9)
        seam[:3, 3] = sites[-1]
        self.assertIsNone(drip.sample_wick(sites, loads, pad, seam, .022))

    def test_paper_carries_the_wet_area_away_from_the_fitting(self):
        task = load_task("isolate_leak")
        stage = self.stage()
        task.setup(stage, seed=4)
        paper = task.paper
        xy = np.array([.002, -.054])
        paper.wick(xy, 0.)
        self.assertFalse(paper.spots)
        radii = []
        for amount in (.04, .4, 0.):
            paper.wick(xy, amount)
            paper.update()
            pts = np.asarray(paper.mesh.GetPointsAttr().Get())
            self.assertGreater(pts[:, 2].min(), .026)
            self.assertLess(pts[:, 1].max(), -.035)
            radii.append(np.ptp(pts[:, 1]))
        self.assertGreater(radii[1], radii[0])
        self.assertEqual(radii[1], radii[2])
        self.assertEqual(paper.mesh.ComputeVisibility(), "inherited")
        uv = np.asarray(paper.uv.Get())
        self.assertEqual(uv.shape, (len(pts), 2))
        self.assertTrue(((0. <= uv) & (uv <= 1.)).all())
        faces = np.asarray(paper.mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        origin, a, b = pts[faces].transpose(1, 0, 2)
        self.assertTrue((np.cross(a-origin, b-origin)[:, 2] > 0.).all())

    def test_flow_tracks_handle_angle_and_drops_stop_after_closure(self):
        values = drip.discharge(np.cos(np.deg2rad([0., 35., 65., 84., 90.])))
        self.assertEqual(values[0], 1.)
        self.assertEqual(values[-1], 0.)
        self.assertTrue((np.diff(values) < 0.).all())
        task = load_task("isolate_leak")
        stage = self.stage()
        task.setup(stage, seed=0)
        static, running = task.drops
        emitted = False
        for _ in range(250):
            static.step(0., .004)
            running.step(1., .004)
            emitted |= running.age is not None
            self.assertIsNone(static.age)
        self.assertTrue(emitted)
        self.assertEqual(static.charge, .3)

    def test_fit_requires_the_whole_pad_and_grip_to_rest_in_the_tray(self):
        pose = np.eye(4)
        self.assertTrue(drip.in_tray(pose))
        for point in ((-.015, 0., 0.), (.015, 0., .005), (0., .015, 0.)):
            pose[:3, 3] = point
            self.assertFalse(drip.in_tray(pose))
        pose[:3, 3] = 0.
        pose[:3, :3] = Rotation.from_euler("x", 10., degrees=True).as_matrix()
        self.assertFalse(drip.in_tray(pose))
