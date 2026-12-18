"""Outcome checks on explicit USD poses, separate from the live robot runs."""

from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.core.sightlines import sightlines
from tasks.definitions import align_dual_monitors, photograph_homework, steady_monitor_riser
from tasks.registry import load_task
from test.fixtures import Episode, pose


USD = unittest.skipUnless(find_spec("pxr"), "Run with scripts/usd_python.sh")


class WorkspaceLayouts(unittest.TestCase):
    def test_controls_cross_independently(self):
        for task, module, options in (
            ("align_dual_monitors", align_dual_monitors, ((-22, 22), (-14, 14), (-5, 5))),
            ("steady_monitor_riser", steady_monitor_riser,
             ([f+str(h) for f in steady_monitor_riser.FEET for h in (5, 8)], (-7, 7))),
            ("photograph_homework", photograph_homework, ((0, 180), (-61, -38), (-6, 6), (-5, 5))),
        ):
            with self.subTest(task=task):
                spec = load_task(task, check_assets=False).config
                self.assertCountEqual(map(module.layout, spec.evaluation_seeds), product(*options))

    def test_lens_rays_stop_at_source_and_keep_parallel_clearance(self):
        points = np.array([[0., 0., 0.], [.2, 0., 0.]])
        lights = points+[0., 0., 1.]
        box = np.array([[[-.03, -.03, -.02], [.03, .03, .02]]])
        self.assertTrue(sightlines(points, lights, [(pose(z=1040), box)]).all())
        np.testing.assert_array_equal(sightlines(points, lights, [(pose(z=500), box)]),
                                      [[False, True], [True, True]])
        np.testing.assert_array_equal(sightlines(points, lights, [(pose(x=100, z=500, yaw=45), box)]),
                                      [[True, False], [False, True]])


@USD
class MonitorTests(unittest.TestCase):
    def test_only_the_inside_edge_is_aligned(self):
        e = Episode("align_dual_monitors", seed=6)
        e.fingers["Stand/Right"] = 2
        e.tick()
        e.fingers.clear()
        target = e.start["Stand/Left"] @ pose(y=-300)
        inner = pose(x=-34, y=146)
        angled = target @ inner @ pose(yaw=3) @ np.linalg.inv(inner)
        e.bodies["Stand/Right"].set(angled)
        result = e.wait()
        self.assertFalse(result.success)
        self.assertGreater(result.metrics["flush_error_mm"], 14.)
        for wrong in (pose(x=5), pose(z=4), pose(y=4)):
            e.bodies["Stand/Right"].set(target @ wrong)
            self.assertFalse(e.wait().success)
        e.bodies["Stand/Right"].set(target)
        self.assertTrue(e.wait().success)

    def test_moving_the_left_panel_forfeits_credit(self):
        e = Episode("align_dual_monitors", seed=1)
        e.fingers["Stand/Right"] = 2
        e.bodies["Stand/Left"].set(e.start["Stand/Left"] @ pose(z=9))
        self.assertEqual(e.tick().failure, "left_screen_moved")
        e.bodies["Stand/Left"].set(e.start["Stand/Left"])
        self.assertEqual(e.tick().failure, "left_screen_moved")


@USD
class WedgeTests(unittest.TestCase):
    def test_a_level_shelf_can_rock_and_a_shim_can_be_too_deep(self):
        e = Episode("steady_monitor_riser", seed=2)
        e.loads["Monitor", "Riser"] = 12.
        e.loads["Wedge", "Table/tabletop"] = .35
        e.hold("Wedge")
        level = e.tick()
        self.assertAlmostEqual(level.metrics["shelf_tilt_deg"], 0.)
        self.assertAlmostEqual(level.metrics["play_mm"], 8.04, places=3)
        self.assertFalse(level.success)
        # Contact with an 8 mm gap occurs 49 mm in from the 1 mm tip.
        seated = e.start["Riser"] @ pose(x=-75-10-101+49, y=-167)
        for offset in (pose(x=-12), pose(x=12), pose(y=35)):
            e.bodies["Wedge"].set(seated @ offset)
            self.assertFalse(e.wait().success)
        e.bodies["Wedge"].set(seated)
        e.fingers["Riser"] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        e.bodies["Monitor"].set(e.start["Monitor"] @ pose(z=-114))
        self.assertEqual(e.tick().failure, "monitor_fell")

    def test_insertion_from_the_back_also_counts(self):
        # The live expert stabilises this seed at the diagonally opposite front foot.
        e = Episode("steady_monitor_riser", seed=3)
        e.loads["Monitor", "Riser"] = 12.
        e.loads["Wedge", "Table/tabletop"] = .35
        e.hold("Wedge")
        e.bodies["Wedge"].set(e.start["Riser"] @ pose(x=75+10+101-49, y=-167, yaw=180))
        self.assertTrue(e.wait().success)


@USD
class PhotographTests(unittest.TestCase):
    def press(self, e):
        e.bodies["Remote/Button"].set(e.start["Remote/Button"] @ pose(z=-2))
        e.fingers["Remote/Button"] = 1
        self.assertFalse(e.tick().success)
        e.fingers.clear()
        e.bodies["Remote/Button"].set(e.start["Remote/Button"])
        return e.wait()

    def point(self, e, angle):
        pose_of_lamp = e.start["Lamp/Boom"].copy()
        pose_of_lamp[:3, :3] = pose(yaw=angle)[:3, :3]
        e.bodies["Lamp/Boom"].set(pose_of_lamp)

    def test_same_framing_opposite_shadows_and_actual_press(self):
        for seed, angle in ((0, -32), (1, 32)):
            with self.subTest(seed=seed):
                e = Episode("photograph_homework", seed)
                self.point(e, angle)
                cropped = self.press(e)
                self.assertFalse(cropped.success)
                self.assertFalse(cropped.metrics["corners_in_frame"])
                e.bodies["Board"].set(e.start["Board"] @ pose(x=61))
                self.point(e, -angle)
                shaded = self.press(e)
                self.assertFalse(shaded.success)
                self.assertTrue(shaded.metrics["corners_in_frame"])
                self.assertEqual(shaded.metrics["minimum_visible_light"], 0.)
                self.point(e, angle)
                self.assertFalse(e.wait().success, "Moving a lamp cannot repair an old exposure")
                clear = self.press(e)
                self.assertTrue(clear.success)
                self.assertEqual(clear.metrics["shots"], 3)
                self.assertGreater(clear.metrics["page_fraction"], .7)
                self.assertGreater(clear.metrics["weakest_illumination"], .4)

    def test_tiny_or_occluded_image_fails(self):
        e = Episode("photograph_homework", 0)
        self.point(e, -32)
        e.bodies["Board"].set(e.start["Board"] @ pose(x=61))
        e.bodies["Phone"].set(e.start["Phone"] @ pose(z=165))
        small = self.press(e)
        self.assertTrue(small.metrics["corners_in_frame"])
        self.assertLess(small.metrics["page_fraction"], .3)
        self.assertFalse(small.success)
        e.bodies["Phone"].set(e.start["Phone"])
        e.bodies["Remote/Case"].set(e.start["Phone"] @ pose(z=70))
        e.start["Remote/Button"] = e.start["Phone"] @ pose(x=-9, z=83.4)
        blocked = self.press(e)
        self.assertFalse(blocked.metrics["writing_clear"])
        self.assertFalse(blocked.success)
