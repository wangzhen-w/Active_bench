"""Stationary reset windows for loose prizes, beads and articulated cables."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.core.settling import motion_mm, settle_bodies


class SettlingTests(unittest.TestCase):
    def test_rotation_of_an_off_centre_object_counts_even_without_translation(self):
        start = np.repeat(np.eye(4)[None], 2, axis=0)
        current = start.copy()
        current[:, :3, :3] = Rotation.from_euler("z", 60., degrees=True).as_matrix()
        current[:, 0, 3] = .001
        np.testing.assert_allclose(motion_mm(start, current, np.array([80., 0.])), [81., 1.])

    def simulate(self, positions_mm):
        sim = SimpleNamespace(scene=SimpleNamespace(rigid_objects={"still": 0, "moving": 1}),
                              settings=SimpleNamespace(render_interval=2, decimation=1),
                              control_dt=.02, step=Mock(), render=Mock())

        def pose(index):
            transform = np.eye(4)
            if index:
                transform[1, 3] = positions_mm[sim.step.call_count // 2] * .001
            return transform

        lookup = patch("tasks.core.settling.body_pose", pose)
        lookup.start()
        self.addCleanup(lookup.stop)
        return sim

    def test_slow_slide_restarts_the_entire_quiet_window(self):
        # Individual displacements are below tolerance, but the combined
        # distance is visible. Wait two more frames after the last slide.
        sim = self.simulate([0., .05, .10, .15, .20, .20, .20])
        settle_bodies(sim, 4, {"still": 10., "moving": 1.})
        self.assertEqual(sim.step.call_count, 12)
        self.assertEqual(sim.render.call_count, 2)
        self.assertTrue(all(call.kwargs == {"render": False} for call in sim.step.call_args_list))

    def test_timeout_identifies_a_body_that_keeps_moving(self):
        sim = self.simulate([0., 2., 4., 6.])
        with self.assertRaisesRegex(RuntimeError, "moving did not settle"):
            settle_bodies(sim, 4, {"still": 10., "moving": 1.}, timeout_s=.12)
        sim.render.assert_not_called()
