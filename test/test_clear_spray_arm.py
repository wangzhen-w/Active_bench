"""The upper spray bar must clear a full revolution after the loaded rack comes home."""

from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.definitions.clear_spray_arm import BOWLS, GRIP_RADIUS_MM, TOOLS, layout, sweep_clearance
from tasks.registry import load_task
from test.fixtures import Episode, pose

NAME = "clear_spray_arm"
USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class SweepTests(unittest.TestCase):
    def test_independent_vacancy_and_initial_angle(self):
        cfg = load_task(NAME).config
        self.assertCountEqual(map(layout, cfg.evaluation_seeds), product((-1, 1), repeat=3))
        self.assertEqual(cfg.table, "robot_island")

    def test_the_tallest_item_is_safe_but_leaning_inward_can_block_the_tip(self):
        heights = np.array([186., 169., 247., 186.])
        tools = np.stack([pose(-105, y, -188, tilt=tilt)
                          for y, tilt in ((-72, 0), (72, 0), (172, 0), (172, 9.7))])
        margins = sweep_clearance(tools, heights, 160., 10.)
        self.assertLess(margins[0], 0.)
        self.assertAlmostEqual(margins[1], 9.)
        self.assertGreater(margins[2], 25.)
        self.assertLess(margins[3], 3.)
        # A different park angle cannot make a blocked sweep safe.
        for yaw in range(0, 360, 23):
            rotated = sweep_clearance(pose(yaw=yaw) @ tools, heights, 160., 10.)
            np.testing.assert_allclose(rotated, margins, atol=1e-6)

    @USD
    def test_passive_joints_and_swept_volume_match_collision_meshes(self):
        from pxr import UsdGeom, UsdPhysics

        e = Episode(NAME, 2)
        root = e.task.objects["Washer"]
        joint = UsdPhysics.RevoluteJoint(root.GetChild("Spindle"))
        self.assertEqual(joint.GetAxisAttr().Get(), "Z")
        self.assertFalse(joint.GetLowerLimitAttr().HasAuthoredValueOpinion())
        self.assertFalse(joint.GetUpperLimitAttr().HasAuthoredValueOpinion())
        self.assertFalse(joint.GetPrim().HasAPI(UsdPhysics.DriveAPI, "angular"))
        rail = UsdPhysics.PrismaticJoint(root.GetChild("Rails"))
        self.assertLess(rail.GetLowerLimitAttr().Get(), -.22)

        cache = UsdGeom.XformCache()

        def vertices(body, part):
            mesh = UsdGeom.Mesh.Get(e.stage, f"/World/{body}/Collision/{part}")
            world = np.asarray(cache.GetLocalToWorldTransform(mesh.GetPrim()))
            points = np.asarray(mesh.GetPointsAttr().Get())
            return (points @ world[:3, :3] + world[3, :3]) * 1000

        center = e.start["Washer/Spray"][:3, 3] * 1000
        wing = vertices("Washer/Spray", "Spray") - center
        radius = np.linalg.norm(wing[:, :2], axis=1).max()
        low, high = wing[:, 2].min(), wing[:, 2].max()
        self.assertAlmostEqual(radius, e.task._radius, places=3)
        np.testing.assert_allclose([low, high], [-e.task._half_height, e.task._half_height], atol=.001)
        for name, height in zip(TOOLS, e.task._heights, strict=True):
            grip = vertices(name, "Grip")
            local = grip - e.start[name][:3, 3] * 1000
            self.assertAlmostEqual(local[:, 2].max(), height, places=3)
            self.assertLess(np.linalg.norm(local[:, :2], axis=1).max(), GRIP_RADIUS_MM)
            points = grip - center
            radial = np.linalg.norm(points[:, :2], axis=1)
            inside = (radial < radius) & (points[:, 2] > low) & (points[:, 2] < high)
            self.assertEqual(inside.any(), name == "Spatula")
            if name == "Scraper":
                self.assertGreater(radial.min(), radius)
            if name == "Jar":
                self.assertLess(points[:, 2].max(), low)

    @USD
    def test_lowering_the_head_reveals_the_hub_and_separates_the_two_grip_heights(self):
        from pxr import UsdGeom

        from env.camera.config import load_config
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        sensor = load_config().cameras["cam_head"]
        focal = np.array(sensor.resolution) / (2*np.tan(np.radians(sensor.fov)/2))
        camera = offline_chains()["C"]
        views = load_views(NAME)
        self.assertEqual(views["compare handles"]["q"], views["compare handles left"]["q"])
        for seed in load_task(NAME).config.evaluation_seeds:
            e = Episode(NAME, seed)
            self.assertFalse(e.task.outcome.metrics["free"])
            self.assertTrue(e.task.outcome.metrics["stored"])
            roof = e.stage.GetPrimAtPath("/World/Washer/Case/Collision/Roof")
            bounds = UsdGeom.BBoxCache(0, [UsdGeom.Tokens.default_, UsdGeom.Tokens.guide])
            x, _, bottom = bounds.ComputeWorldBound(roof).ComputeAlignedBox().GetMin()
            # Compare the two possible heights at the very same inner pocket. The
            # visible neck and accent ring are identical on the matched utensils.
            tips = np.tile(e.start["Spatula"][:3, 3], (2, 1))
            tips[:, 2] += e.task._heights[:2]/1000
            hub = e.start["Washer/Spray"][:3, 3]
            suffix = "" if layout(seed)[0] < 0 else " left"
            for tag in ("", "compare handles", "spray height"):
                lens = camera.fk(views[tag+suffix]["q"][-1] if tag else camera.home)
                eye = (lens[:3, 3] + [0., 0., TABLE_HEIGHT]) / 1000
                local = (tips-eye) @ lens[:3, :3]
                pixels = local[:, :2] * focal / -local[:, 2:]
                separation = np.linalg.norm(pixels[0]-pixels[1])
                if tag:
                    self.assertGreater(separation, 15.)
                    self.assertTrue((np.abs(pixels) < np.array(sensor.resolution)*.45).all())
                else:
                    self.assertLess(separation, 6.)
                if tag != "compare handles":
                    z = eye[2] + (hub[2]-eye[2]) * (x-eye[0]) / (hub[0]-eye[0])
                    self.assertEqual(z < bottom, bool(tag))


@USD
class LoadingTests(unittest.TestCase):
    @staticmethod
    def prepared(seed=2):
        e = Episode(NAME, seed)
        for name in TOOLS+BOWLS:
            e.loads[name, "Washer/Rack"] = 1.
        return e

    def test_a_partial_spin_or_a_rack_left_out_is_insufficient(self):
        e = self.prepared()
        for yaw in (4, 9, 15, 18):
            e.bodies["Washer/Spray"].set(e.start["Washer/Spray"] @ pose(yaw=yaw))
            self.assertFalse(e.tick().success)
        self.assertFalse(e.wait().success)
        for name in ("Washer/Rack", *TOOLS, *BOWLS):
            e.bodies[name].set(pose(x=-220) @ e.start[name])
        outcome = e.wait()
        self.assertTrue(outcome.metrics["stored"])
        self.assertTrue(outcome.metrics["free"])
        self.assertFalse(outcome.success)

    def test_relocation_must_keep_everything_loaded_and_supported(self):
        e = self.prepared()
        e.bodies["Spatula"].set(e.start["Washer/Rack"] @ e.task._free)
        del e.loads["Spatula", "Washer/Rack"]
        self.assertFalse(e.wait().success)
        e.loads["Spatula", "Washer/Rack"] = 1.
        e.fingers["Spatula"] = 2
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertFalse(e.tick().success)
        e.loads.clear()  # Retain the last real load when resting bodies go to sleep.
        self.assertTrue(e.wait().success)
        e.fingers["Washer/Spray"] = 1
        self.assertFalse(e.tick().success)
        e.fingers.clear()
        e.bodies["BowlA"].set(pose(y=500))
        self.assertFalse(e.wait().success)
        e.bodies["BowlA"].set(e.start["BowlA"])
        e.loads["BowlA", "Washer/Rack"] = 1.
        e.bodies["Spatula"].set(pose(z=-300))
        self.assertFalse(e.wait().success)

    def test_all_clear_layouts_allow_either_order_in_the_outer_slots(self):
        for seed in load_task(NAME).config.evaluation_seeds:
            e = self.prepared(seed)
            e.bodies["Scraper"].set(e.start["Washer/Rack"] @ e.task._free)
            self.assertFalse(e.tick().metrics["free"])
            e.bodies["Spatula"].set(e.start["Scraper"])
            self.assertTrue(e.wait().success)
