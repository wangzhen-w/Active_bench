"""Separate supporting reactions at the four physical feet."""

from importlib.util import find_spec
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

from tasks.definitions.steady_chopping_board import SteadyChoppingBoard, covers_foot, layout, reactions
from tasks.registry import load_task
from test.physics.fixtures import Episode, pose


class Supports(TestCase):
    def test_multiple_points_on_one_pad_count_once_as_a_support(self):
        pads = np.array([[-.069, -.094], [-.069, .094], [.046, -.094], [.046, .094]])
        contacts = [[-.071, -.091, .0032], [-.068, -.093, .003], [.046, -.094, .0], [.045, .094, .0],
                    [-.069, .094, .02], [0., 0., 0.]]
        forces = [1.3, 1.1, 2.9, 2.1, 7., 8.]
        np.testing.assert_allclose(reactions(contacts, pads, forces), [2.4, 0., 2.9, 2.1])
        self.assertEqual({layout(i).variant for i in range(30)}, {0, 1})

    def test_the_pad_can_rest_anywhere_on_the_flat_part(self):
        limits = load_task("steady_chopping_board", check_assets=False).config.success
        for x in (0., 12., 20.):
            self.assertTrue(covers_foot(pose(x=x, z=3.2), limits))
        for missed in (pose(x=-14., z=3.2), pose(y=9., z=3.2), pose(x=39., z=3.2), pose(z=0.)):
            self.assertFalse(covers_foot(missed, limits))

    @skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
    def test_sliding_the_shim_in_is_enough_but_three_live_feet_are_not(self):
        reset = SteadyChoppingBoard._reset

        def bind(task, sim):
            view = SimpleNamespace(create_rigid_contact_view=lambda *a, **kw: None)
            sim.context = SimpleNamespace(physics_sim_view=view)
            reset(task, sim)

        table, packing = np.zeros(4), np.zeros(4)
        with patch.object(SteadyChoppingBoard, "_reset", bind), patch.object(
                SteadyChoppingBoard, "_loads", return_value=(table, packing)):
            e = Episode("steady_chopping_board")
            k = e.task._short
            foot = e.start["Board"] @ e.task._feet[k]
            e.bodies["Shim"].set(foot @ pose(x=-50.))
            e.loads["Shim", "Table/tabletop"] = 2.
            table[:] = 2.
            table[k] = 0.
            self.assertFalse(e.wait().success)
            packing[k] = 1.2
            self.assertTrue(e.wait().success)
            packing[k] = 0.
            table[:] = 0.
            self.assertTrue(e.wait().success, "a stationary sleeping assembly can keep its support")
            table[:] = 2.
            table[k] = 0.
            self.assertFalse(e.wait().success, "reports from three pads invalidate old support")
            table[:] = 0.
            self.assertFalse(e.wait().success)
