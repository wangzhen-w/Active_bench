"""Continuous round jackets follow the measured link transforms at render time."""

from types import SimpleNamespace
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from env.simulation.config import SimulationSettings
from env.simulation.runtime import SimulationRuntime
from tasks.core.cable_surface import _frames, _pivots


class CableSurfaceTests(unittest.TestCase):
    def test_pivots_follow_the_last_body_in_both_link_directions(self):
        poses = np.array([[.1, .2, .3, 0., 0., 0., 1.],
                          [.114, .2, .3, *Rotation.from_euler("z", 30., degrees=True).as_quat()]])
        for direction in (1, -1):
            length = .014 * direction
            points = _pivots(poses, np.array([length, 0., 0.]))
            np.testing.assert_allclose(points[:2], poses[:, :3])
            np.testing.assert_allclose(points[2], [.114+length*np.sqrt(.75), .2+length*.5, .3])

    def test_round_bends_have_continuous_normals_and_exact_endpoints(self):
        # The reference can point along the first link when a plug turns over.
        pivots = np.array([[0., 0., 0.], [10., 0., 0.], [20., 0., 0.], [28., 6., 0.], [36., 6., 6.]])
        centre, normal, side = _frames(pivots, np.array([1., 0., 0.]))
        np.testing.assert_array_equal(centre[[0, -1]], pivots[[0, -1]])
        np.testing.assert_allclose(np.linalg.norm(normal, axis=1), 1.)
        np.testing.assert_allclose(np.linalg.norm(side, axis=1), 1.)
        np.testing.assert_allclose((normal*side).sum(axis=1), 0., atol=1e-14)
        self.assertTrue(np.all((normal[1:]*normal[:-1]).sum(axis=1) > .9))
        self.assertTrue(np.all((side[1:]*side[:-1]).sum(axis=1) > .9))
        # Every straight half link joins the two neighbouring arcs exactly.
        np.testing.assert_allclose(centre[1:-1:5], (pivots[1:]+pivots[:-1])*.5)

    def test_surface_uses_current_physics_state_for_each_exposure(self):
        frames = []
        context = SimpleNamespace(current_time=0., render=lambda: frames.append(("draw", runtime.physics_steps)))
        runtime = SimulationRuntime(SimulationSettings(), context, None)
        runtime.add_visual_update(lambda: frames.append(("skin", runtime.physics_steps)))
        for tick in (5, 10, 10):
            runtime.physics_steps = tick
            runtime.render()
        self.assertEqual(frames, [(event, tick) for tick in (5, 10, 10) for event in ("skin", "draw")])
