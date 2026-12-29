"""Outcome checks on explicit USD poses, separate from the live robot runs."""

from importlib.util import find_spec
import unittest

import numpy as np

from tasks.core.sightlines import sightlines
from tasks.definitions import align_dual_monitors, photograph_homework
from test.layouts.bank import seeds_for
from test.layouts.factors import assert_factors
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with scripts/usd_python.sh")


class WorkspaceLayouts(unittest.TestCase):
    def test_monitor_misalignment_spans_all_three_axes(self):
        settings = list(map(align_dual_monitors.layout, seeds_for("align_dual_monitors")))
        assert_factors(self, settings,
                       (-22, -16, 16, 22), (-18, -11, 11, 18), (-8, -4, 4, 8), (-7, 7), (-5, 5))


    def test_clipboard_offset_and_skew_vary_independently(self):
        cases = list(map(photograph_homework.layout, seeds_for("photograph_homework")))
        assert_factors(self, cases, (-69, -48), (-20, 20), (-10, 10))
        self.assertEqual(len({photograph_homework.stand(s) for s in seeds_for("photograph_homework")}), len(cases))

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
    def test_slider_stops_and_counterbalance_keep_their_world_positions(self):
        from pxr import UsdPhysics

        reference = {}
        for seed in seeds_for("align_dual_monitors"):
            e = Episode("align_dual_monitors", seed)
            for name, axis in (("Height", 2), ("Depth", 0)):
                prim = e.task.device.GetChild(name)
                joint = UsdPhysics.PrismaticJoint(prim)
                drive = UsdPhysics.DriveAPI(prim, "linear")
                origin = joint.GetLocalPos0Attr().Get()[axis]
                stops = origin + np.array([joint.GetLowerLimitAttr().Get(), joint.GetUpperLimitAttr().Get()])
                force = drive.GetStiffnessAttr().Get() * (origin + drive.GetTargetPositionAttr().Get())
                self.assertLess(stops[0], origin)
                self.assertGreater(stops[1], origin)
                np.testing.assert_allclose([*stops, force], reference.setdefault(name, [*stops, force]), atol=2e-6)

    def test_each_head_view_magnifies_the_corresponding_alignment_error(self):
        from env.camera.config import load_config
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        sensor = load_config().cameras["cam_head"]
        half = np.array(sensor.resolution)/2
        focal = half/np.tan(np.radians(sensor.fov)/2)
        head = offline_chains()["C"]
        views = load_views("align_dual_monitors")

        def pixels(eye, points):
            rays = (points - eye[:3, 3]) @ eye[:3, :3]
            self.assertTrue(np.all(rays[:, 2] < 0.))
            return focal*rays[:, :2]/-rays[:, 2:]

        # Compare the image displacement of a 10 mm error at either top inner corner.
        home = head.fk(head.home)
        for seed in seeds_for("align_dual_monitors"):
            e = Episode("align_dual_monitors", seed)
            points = np.array([(e.start["Stand/"+side] @ e.task._glass @ [0., offset, .088, 1.])[:3]
                               for side, offset in (("Left", -.146), ("Right", .146))])*1000
            points[:, 2] -= TABLE_HEIGHT
            for tag, error, gain in (("inner edges", [0, 0, 10], 4), ("depth", [10, 0, 0], 2)):
                view = head.fk(views[tag]["q"][-1])
                baseline = np.linalg.norm(pixels(home, points+error)-pixels(home, points), axis=1)
                magnified = np.linalg.norm(pixels(view, points+error)-pixels(view, points), axis=1)
                self.assertTrue((abs(pixels(view, points)) < half*.5).all())
                self.assertTrue((magnified > gain*baseline).all())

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

    def test_only_an_exposure_with_the_entire_upright_page_scores(self):
        for seed in (0, 1):
            with self.subTest(seed=seed):
                e = Episode("photograph_homework", seed)
                cropped = self.press(e)
                self.assertFalse(cropped.success)
                self.assertFalse(cropped.metrics["corners_in_frame"])
                # The optical centre and board origin have the same table coordinates when aligned.
                aligned = e.start["Phone"]
                for delta in (pose(yaw=4.), pose(yaw=180.), pose(y=9.)):
                    e.bodies["Board"].set(aligned @ delta)
                    off = self.press(e)
                    self.assertTrue(off.metrics["corners_in_frame"])
                    self.assertFalse(off.success)
                e.bodies["Board"].set(aligned)
                self.point(e, 32)
                shaded = self.press(e)
                self.assertFalse(shaded.success)
                self.assertTrue(shaded.metrics["corners_in_frame"])
                self.assertLess(shaded.metrics["minimum_visible_light"], .8)
                e.bodies["Lamp/Boom"].set(e.start["Lamp/Boom"])
                self.assertFalse(e.wait().success, "Moving a lamp cannot repair an old exposure")
                clear = self.press(e)
                self.assertTrue(clear.success)
                self.assertEqual(clear.metrics["shots"], 6)
                self.assertGreater(clear.metrics["page_fraction"], .7)
                self.assertGreater(clear.metrics["weakest_illumination"], .4)
                self.assertLess(clear.metrics["skew_deg"], .01)
                self.assertLess(clear.metrics["centre_mm"], .01)

    def test_camera_is_over_the_screen_for_framing_and_review(self):
        from env.camera.config import load_config
        from test.checks.check_reading_views import vertices
        from test.demos.kinematics import offline_chains
        from test.demos.views import load_views

        sensor = load_config().cameras["cam_head"]
        half = np.asarray(sensor.resolution) / 2
        focal = half / np.tan(np.radians(sensor.fov) / 2)
        head = offline_chains()["C"]
        name = "photograph_homework"
        for seed in seeds_for(name):
            with self.subTest(seed=seed):
                e = Episode(name, seed)
                live = vertices(e.stage, "Phone/Visuals/LiveView")
                thumbnail = vertices(e.stage, "Phone/Visuals/LastExposure")
                plan = load_views(name, seed, head)
                # Leave room around the display, keeping the live view legible
                # and the exposure thumbnail visible while composing and reviewing.
                for tag in ("viewfinder", "review"):
                    lens = head.fk(plan[tag]["q"][-1])
                    self.assertLess(np.degrees(np.arccos(lens[2, 2])), 3.)
                    points = np.vstack((live, thumbnail))
                    rays = (points - lens[:3, 3]) @ lens[:3, :3]
                    self.assertTrue(np.all(rays[:, 2] < -55.))
                    pixels = focal * rays[:, :2] / -rays[:, 2:]
                    self.assertTrue(np.all(abs(pixels) < half))
                    self.assertTrue(np.all(np.ptp(pixels[:len(live)], axis=0) >= (165, 225)))

    def test_tiny_or_occluded_image_fails(self):
        e = Episode("photograph_homework", 0)
        self.point(e, -32)
        e.bodies["Board"].set(e.start["Phone"])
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
