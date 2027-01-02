"""Counterfactual refills and the physical traces that count as circling a date."""

from itertools import permutations
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from tasks.definitions import circle_date
from tasks.registry import load_task
from test.layouts.bank import seeds_for


class CalendarTests(unittest.TestCase):
    def test_same_public_scene_supports_every_ink_assignment(self):
        try:
            from pxr import Usd
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for USD checks")
        task = load_task("circle_date")
        scenes = set()
        for order in permutations(circle_date.COLOURS):
            stage = Usd.Stage.CreateInMemory()
            with patch.object(circle_date, "refills", return_value=order):
                task.setup(stage, seed=8)
            self.assertEqual(task.refills, order)
            self.assertFalse(any(i.sites for page in task.paper.values() for i in page.values()))
            scenes.add((task.instruction, stage.GetRootLayer().ExportToString()))
        self.assertEqual(len(scenes), 1)
        layouts = [task.layout_key(s) for s in seeds_for("circle_date")]
        self.assertEqual({layout.variant.index(layout.setting[1]) for layout in layouts}, {0, 1, 2})
        self.assertEqual({layout.setting[1] for layout in layouts}, set(circle_date.COLOURS))

    def test_an_arc_dots_and_a_single_mark_leave_a_gap(self):
        t = np.linspace(0, 2*np.pi, 80, endpoint=False)
        targets = np.column_stack((np.sin(t), np.cos(t)))*14.7
        self.assertEqual(circle_date.ring_gap_mm(targets), 0.)
        for missing in (targets[:1], targets[:40], targets[:70], targets[::8], []):
            self.assertGreater(circle_date.ring_gap_mm(missing), 1.)

    def test_only_loaded_point_contacts_leave_ink_even_on_the_wrong_page(self):
        try:
            from pxr import Usd
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for USD checks")
        stage = Usd.Stage.CreateInMemory()
        task = load_task("circle_date")
        task.setup(stage, seed=8)
        task.ring, task.failure = [], None
        task.bodies = {name: np.eye(4) for name in circle_date.SHEETS}
        task.sim = SimpleNamespace(settings=SimpleNamespace(dt=.004))

        class Array(np.ndarray):
            def cpu(self):
                return self

            def numpy(self):
                return np.asarray(self)

        def ink(j, colour, dr=.015, force=.3, clearance=0.):
            where = task.day[:3, 3] + [dr, 0., 0.] if j else np.array([0., 0., .016])
            pen = np.eye(4)
            pen[:3, 3] = where+[0, 0, clearance]
            count = np.array([[1-j, j]]).view(Array)
            sensor = SimpleNamespace(get_contact_data=lambda dt: (
                np.array([[force]]), where[None].view(Array), None, None, count, np.zeros_like(count)))
            with patch.object(circle_date, "body_pose", side_effect=lambda body: body):
                task._write(pen, colour, sensor)

        ink(1, "red", force=.001)
        ink(1, "red", clearance=-.006)
        self.assertFalse(task.ring)
        ink(0, "red")
        self.assertFalse(task.ring)
        self.assertIsNone(task.failure)
        red = task.paper["Notes"]["red"]
        red.update()
        self.assertEqual(red.mesh.ComputeVisibility(), "inherited")
        self.assertAlmostEqual(np.mean(np.asarray(red.mesh.GetPointsAttr().Get())[:, 2]), red.height)
        ink(1, "blue")
        self.assertIsNone(task.failure)
        ink(1, "red")
        self.assertEqual(task.failure, "wrong_ink")
        task.failure = None
        for radius in (0., .046):
            ink(1, "blue", dr=radius)
            self.assertEqual(task.failure, "marked_outside_ring")
            task.failure = None
