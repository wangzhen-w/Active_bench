"""Outcome checks on explicit USD poses, separate from the live robot runs."""

from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.core.sightlines import sightlines
from tasks.definitions import align_dual_monitors, photograph_homework, steady_monitor_riser
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with scripts/usd_python.sh")


class WorkspaceLayouts(unittest.TestCase):
    def test_monitor_misalignment_spans_all_three_axes(self):
        settings = list(map(align_dual_monitors.layout, seeds_for("align_dual_monitors")))
        self.assertCountEqual((s[:3] for s in settings),
                              product((-22, -16, 16, 22), (-18, -11, 11, 18), (-8, -4, 4, 8)))
        for x, z in product((-22, -16, 16, 22), (-18, -11, 11, 18)):
            starts = [s[3:] for s in settings if s[:2] == (x, z)]
            self.assertCountEqual(starts, product((-7, 7), (-5, 5)))

    def test_riser_crosses_foot_height_and_load_with_independent_placements(self):
        seeds = seeds_for("steady_monitor_riser")
        feet = [f+str(h) for f in steady_monitor_riser.FEET for h in (5, 8)]
        self.assertCountEqual(map(steady_monitor_riser.layout, seeds), list(product(feet, (-7, 7)))*4)
        placements = [steady_monitor_riser.placement(s) for s in seeds]
        self.assertEqual(len({p[:2] for p in placements}), len(seeds))
        self.assertEqual(len({p[2:] for p in placements}), len(seeds))
        self.assertTrue(np.all(np.abs(placements) <= [12, 12, 9, 22, 4]))

    def test_clipboard_offset_and_skew_vary_independently(self):
        cases = list(map(photograph_homework.layout, seeds_for("photograph_homework")))
        self.assertEqual(set(cases), set(product((-62, -40), (-14, 14), (-8, 8))))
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
class WedgeTests(unittest.TestCase):
    def test_the_red_bead_rolls_inside_a_clear_sealed_level(self):
        from pxr import UsdGeom, UsdPhysics, UsdShade

        e = Episode("steady_monitor_riser", seed=3)
        bead = e.task.objects["Ball"]
        self.assertTrue(bead.HasAPI(UsdPhysics.RigidBodyAPI))
        self.assertFalse(UsdPhysics.RigidBodyAPI(bead).GetKinematicEnabledAttr().Get())
        sphere = UsdGeom.Sphere(bead.GetChild("Collision").GetChild("Ball"))
        radius = sphere.GetRadiusAttr().Get()*1000
        self.assertAlmostEqual(radius, 4.)
        centre = np.linalg.solve(e.start["Riser"], e.start["Ball"])[:3, 3]*1000
        # As with the monitor, spawn one contact offset above the surface.
        np.testing.assert_allclose(centre-e.task._level, [0., 0., .04], atol=.001)
        shelf = e.task.objects["Riser"]
        cap = shelf.GetChild("Collision").GetChild("Lens")
        self.assertTrue(cap.HasAPI(UsdPhysics.CollisionAPI))
        ceiling = np.min(np.asarray(UsdGeom.Mesh(cap).GetPointsAttr().Get())[:, 2])*1000
        # Enough space to roll to the rim without being pinned by the lid,
        # but no room for the bead to get over the wall of the dish.
        visual = shelf.GetChild("Visuals")
        bowl = np.asarray(UsdGeom.Mesh(visual.GetChild("LevelBowl")).GetPointsAttr().Get())*1000
        wall = np.asarray(UsdGeom.Mesh(visual.GetChild("LevelMount")).GetPointsAttr().Get())*1000
        self.assertGreater(ceiling-bowl[:, 2].max(), 2*radius)
        self.assertLess(ceiling, wall[:, 2].max())
        ring = np.asarray(UsdGeom.Mesh(visual.GetChild("Target")).GetPointsAttr().Get())*1000
        r = np.linalg.norm(ring[:, :2]-centre[:2], axis=1)
        np.testing.assert_allclose([r.min(), r.max()], [5, 7], atol=.02)
        # A cloudy lid masks the real bead even from a geometrically clear viewpoint.
        material = UsdShade.MaterialBindingAPI(visual.GetChild("Lens")).ComputeBoundMaterial()[0]
        surface = material.ComputeSurfaceSource()[0]
        self.assertLess(surface.GetInput("opacity").Get(), surface.GetInput("opacityThreshold").Get())

    def test_head_sees_the_bead_and_both_front_and_rear_gaps(self):
        from env.camera.config import load_config
        from test.demos.kinematics import offline_chains
        from test.demos.views import load_views

        lens = load_config().cameras["cam_head"]
        half = np.asarray(lens.resolution)/2
        focal = half/np.tan(np.radians(lens.fov)/2)
        head = offline_chains()["C"]
        plan = load_views("steady_monitor_riser")
        # At the level hold, the 8 mm bead should span at least 15 pixels.
        # The 4 mm strip under a raised shoe must also clear the shelf lip.
        for seed in seeds_for("steady_monitor_riser"):
            dx, dy, *_ = steady_monitor_riser.placement(seed)
            centre = np.array([-69+dx, dy, 0.])
            board = centre + np.array([[[-93, -198, 98], [93, 198, 114]]])
            for side, sign in (("L", 1), ("R", -1)):
                for phase in ("watch", "level", "insert", "check"):
                    with self.subTest(seed=seed, side=side, phase=phase):
                        eye = head.fk(plan[phase+" "+side]["q"][-1])
                        if phase in ("level", "check"):
                            points = centre + [-56, 0, 119.2] + np.array([
                                [-4, 0, 0], [4, 0, 0], [0, -20, 0], [0, 20, 0], [-20, 0, 0], [20, 0, 0]
                            ])
                            span = 15.
                        else:
                            x = 75 if phase == "insert" else -75
                            points = centre + [x, sign*167, 0] + np.array([
                                [0, 0, 1], [0, 0, 5], [0, 0, 8], [0, 0, 13], [-7, 0, 4], [7, 0, 4]
                            ])
                            span = 3.5
                        self.assertTrue(sightlines(points, eye[:3, 3][None], [(np.eye(4), board)]).all())
                        local = (points-eye[:3, 3]) @ eye[:3, :3]
                        self.assertTrue((local[:, 2] < 0).all())
                        pixels = focal*local[:, :2]/-local[:, 2:]
                        self.assertGreater(np.min(half-abs(pixels)), 90.)
                        self.assertGreater(np.linalg.norm(pixels[0]-pixels[1]), span)

    def test_a_level_shelf_can_rock_and_a_shim_can_be_too_deep(self):
        e = Episode("steady_monitor_riser", seed=2)
        e.loads["Monitor", "Riser"] = 12.
        e.loads["Wedge", "Table/tabletop"] = .35
        e.hold("Wedge")
        level = e.tick()
        self.assertAlmostEqual(level.metrics["shelf_tilt_deg"], 0.)
        self.assertAlmostEqual(level.metrics["play_mm"], 8.04, places=3)
        self.assertFalse(level.success)
        # Contact with an 8 mm gap occurs 35 mm in from the 1 mm tip.
        seated = e.start["Riser"] @ pose(x=-75-10-101+35, y=-167)
        for offset in (pose(x=-12), pose(x=12), pose(y=35)):
            e.bodies["Wedge"].set(seated @ offset)
            self.assertFalse(e.wait().success)
        e.bodies["Wedge"].set(seated)
        self.assertFalse(e.wait().success, "The taper has to bear the weight of the shelf")
        e.loads["Wedge", "Riser"] = -1.
        e.fingers["Riser"] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        e.bodies["Ball"].set(e.start["Ball"] @ pose(x=4))
        self.assertFalse(e.wait().success)
        e.bodies["Ball"].set(e.start["Ball"])
        self.assertTrue(e.wait().success)
        # A contact impulse alone can briefly perturb the reported angular
        # velocity while the shelf, indicator and load stay in place.
        e.bodies["Riser"].data.root_ang_vel_w[0, 1] = .027
        self.assertTrue(e.tick().success)
        e.bodies["Riser"].data.root_ang_vel_w.zero_()
        # Small movements can remain within all the position tolerances.
        # The entire assembly must settle for another full dwell.
        for name, change in (("Riser", pose(y=.15)), ("Monitor", pose(yaw=.05)), ("Ball", pose(x=.15))):
            e.bodies[name].set(e.start[name] @ change)
            moving = e.tick()
            self.assertFalse(moving.success)
            self.assertGreater(moving.metrics["rest_drift_mm"], .1)
            e.bodies[name].set(e.start[name])
            self.assertTrue(e.wait().success)
        # A shim that still makes contact but creeps sideways loses credit.
        e.bodies["Wedge"].set(seated @ pose(y=.15))
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        e.bodies["Wedge"].set(seated @ pose(y=.15, yaw=.2))
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        e.bodies["Monitor"].set(e.start["Monitor"] @ pose(z=-114))
        self.assertEqual(e.tick().failure, "monitor_fell")

    def test_insertion_from_the_back_also_counts(self):
        e = Episode("steady_monitor_riser", seed=3)
        e.loads["Monitor", "Riser"] = 12.
        e.loads["Wedge", "Table/tabletop"] = .35
        e.loads["Wedge", "Riser"] = -1.
        e.hold("Wedge")
        e.bodies["Wedge"].set(e.start["Riser"] @ pose(x=75+10+101-35, y=-167, yaw=180))
        self.assertTrue(e.wait().success)

    def test_wrong_diagonal_stops_rocking_but_cannot_level_the_shelf(self):
        from scipy.spatial.transform import Rotation

        e = Episode("steady_monitor_riser", seed=3)
        e.loads["Monitor", "Riser"] = 12.
        e.loads["Wedge", "Table/tabletop"] = 2.
        e.loads["Wedge", "Riser"] = -1.
        e.hold("Wedge")
        # With the back right support 8 mm shorter, the board tilts about
        # the other diagonal. Raise the centre just enough to clear the rims
        # of the three pads on the desk.
        normal = np.array([-8/150, 8/334, 1.])
        normal /= np.linalg.norm(normal)
        tilt = pose(z=10*np.linalg.norm(normal[:2]))
        tilt[:3, :3] = Rotation.align_vectors([[0., 0., 1.]], [normal])[0].as_matrix()
        shelf = e.start["Riser"]
        for obj in ("Riser", "Monitor", "Ball"):
            e.bodies[obj].set(shelf @ tilt @ np.linalg.inv(shelf) @ e.start[obj])
        # The wedge sits under the opposite front left foot. Compute the
        # tangency of the taper to the circular rim in shelf coordinates.
        x, y, z = np.array([-75., 167., 0.]) @ tilt[:3, :3].T + tilt[:3, 3]*1000
        radius = 10*np.linalg.norm(np.array([1., 0., 5.]) @ tilt[:3, :2])
        e.bodies["Wedge"].set(shelf @ pose(x=x-101+5*(z-1)-radius, y=y))
        wrong = e.wait()
        self.assertTrue(wrong.metrics["wedge_loaded"])
        self.assertLess(wrong.metrics["play_mm"], .06)
        self.assertGreater(wrong.metrics["shelf_tilt_deg"], 3.)
        self.assertLess(wrong.metrics["ball_mm"], .1)
        self.assertFalse(wrong.success, "Even a transiently centred bead cannot hide a tilted stand")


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
                for tag, minimum in (("viewfinder", (280, 360)), ("review", (165, 225))):
                    lens = head.fk(plan[tag]["q"][-1])
                    self.assertLess(np.degrees(np.arccos(lens[2, 2])), 3.)
                    points = live if tag == "viewfinder" else np.vstack((live, thumbnail))
                    rays = (points - lens[:3, 3]) @ lens[:3, :3]
                    self.assertTrue(np.all(rays[:, 2] < -55.))
                    pixels = focal * rays[:, :2] / -rays[:, 2:]
                    self.assertTrue(np.all(abs(pixels) < half))
                    self.assertTrue(np.all(np.ptp(pixels[:len(live)], axis=0) >= minimum))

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
