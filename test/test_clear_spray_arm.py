"""The upper spray bar must clear a full revolution after the loaded rack comes home."""

from importlib.util import find_spec
from itertools import product
import unittest
from unittest.mock import Mock

import numpy as np

from tasks.definitions.clear_spray_arm import BOWLS, GRIP_RADIUS_MM, TOOLS, layout, sweep_clearance
from tasks.registry import load_task
from test.fixtures import Episode, pose

NAME = "clear_spray_arm"
USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class SweepTests(unittest.TestCase):
    def test_fingertips_follow_the_settled_handle_orientation(self):
        from test.demos.driver import Pilot

        task = load_task(NAME, check_assets=False)
        task._clasp = task._free = np.eye(4)
        arm = Mock(spec=Pilot)
        arm.rotation, arm.vertical = Pilot.rotation, Pilot.vertical
        arm.tcp.return_value = np.eye(4)
        first, settled = pose(yaw=2.7), pose(yaw=-2.4, tilt=.8)
        first[:3, 3], settled[:3, 3] = [30., 71., 112.], [30.5, 71., 112.]
        arm.fixture.side_effect = (first, settled, np.eye(4))
        task._transfer(arm, "L")
        for call, clasp, height in zip(arm.move.call_args_list[:2], (first, settled), (90., 0.), strict=True):
            rot = call.kwargs["rot"]
            # Close square to the two flats, within the distal part of the finger pad.
            np.testing.assert_allclose(rot[:, 1], clasp[:3, 1], atol=1e-8)
            offset = rot.T @ (clasp[:3, 3] + [0., 0., height] - call.args[1])
            np.testing.assert_allclose(offset[:2], 0., atol=1e-8)
            self.assertTrue(6. < offset[2] < 10.)

    def test_independent_vacancy_and_initial_angle(self):
        cfg = load_task(NAME).config
        self.assertCountEqual(map(layout, cfg.evaluation_seeds),
                              product((-1, 1), (-1, 1), (-9, -3, 3, 9), (72, 76, 80, 84)))
        self.assertEqual(cfg.table, "robot_island")

    @USD
    def test_resting_edge_is_inside_the_silicone_and_meets_the_upper_hull(self):
        from pxr import UsdGeom
        from scipy.spatial import ConvexHull

        e = Episode(NAME, 2)
        tool = e.task.objects["Spatula"]
        bounds = UsdGeom.BBoxCache(0, [UsdGeom.Tokens.guide, UsdGeom.Tokens.default_])
        hit = tool.GetChild("Collision")
        patch = bounds.ComputeRelativeBound(hit.GetChild("Lip"), tool).ComputeAlignedBox()
        low, high = np.array(patch.GetMin()), np.array(patch.GetMax())
        visible = tool.GetChild("Visuals").GetChild("Paddle")
        blade = np.asarray(UsdGeom.Mesh(visible).GetPointsAttr().Get())
        upper = np.asarray(UsdGeom.Mesh(hit.GetChild("Paddle")).GetPointsAttr().Get())
        self.assertAlmostEqual(low[2], blade[:, 2].min())
        self.assertAlmostEqual(high[2], upper[:, 2].min())
        # All four corners of the load-bearing patch must be on the visible sole.
        base = blade[np.isclose(blade[:, 2], low[2]), :2]
        planes = ConvexHull(base).equations
        corners = np.array(list(product(*zip(low[:2], high[:2]))))
        self.assertLessEqual((corners @ planes[:, :2].T + planes[:, 2]).max(), 1.e-7)
        self.assertTrue(np.all(high[:2]-low[:2] >= .85*np.ptp(base, axis=0)))

    @USD
    def test_finger_can_enter_either_open_handle_and_the_rack_fits_inside(self):
        from pxr import UsdGeom, UsdPhysics

        e = Episode(NAME, 2)
        root = e.task.objects["Washer"]
        rack = root.GetChild("Rack")
        cache = UsdGeom.XformCache()
        bounds = UsdGeom.BBoxCache(0, [UsdGeom.Tokens.guide])
        dx = -1000*(e.start["Washer/Rack"][0, 3]-e.task._rack_home[0, 3])
        self.assertAlmostEqual(dx, layout(2)[-1], places=4)
        for index in range(2):
            handle = rack.GetChild("Handle"+str(index))
            centre = np.array(cache.GetLocalToWorldTransform(handle))[3, :3]*1000
            centre[1] += np.sign(centre[1])*14
            for collider in rack.GetChild("Collision").GetChildren():
                self.assertTrue(collider.HasAPI(UsdPhysics.CollisionAPI))
                box = bounds.ComputeWorldBound(collider).ComputeAlignedBox()
                lo, hi = np.array(box.GetMin())*1000, np.array(box.GetMax())*1000
                # A vertical finger with a 15 × 22 mm cross-section can pass
                # between the grip, the side brackets and the front of the rack.
                overlap = (hi[:2] > centre[:2]+[12, -11]) & (lo[:2] < centre[:2]+[27, 11])
                self.assertFalse(overlap.all(), collider.GetPath())
                self.assertGreater(lo[0]+dx, 42)
                self.assertLess(hi[0]+dx, 416.5)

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
    def test_a_gentle_start_keeps_the_rotor_awake(self):
        from pxr import UsdPhysics

        e = Episode(NAME, 2)
        rotor = e.task.objects["Washer"].GetChild("Spray")
        mass = UsdPhysics.MassAPI(rotor)
        inertia = mass.GetDiagonalInertiaAttr().Get()[2]
        # At 0.1 rad/s the tip moves 16 mm/s, well below a normal hand push.
        energy_per_kg = .5 * inertia * .1**2 / mass.GetMassAttr().Get()
        threshold = rotor.GetAttribute("physxRigidBody:sleepThreshold")
        self.assertTrue(threshold.HasAuthoredValueOpinion())
        self.assertLess(threshold.Get(), energy_per_kg)
        self.assertGreater(rotor.GetAttribute("physxRigidBody:angularDamping").Get(), 0)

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

        spray = e.start["Washer/Spray"]
        center = spray[:3, 3] * 1000
        blades = root.GetChild("Spray").GetChild("Collision")
        wing = np.concatenate([vertices("Washer/Spray", part.GetName()) for part in blades.GetChildren()
                               if part.GetName().startswith("Spray")]) - center
        # The flat faces meet the radiused tips where a finger nudges the rotor.
        local = wing @ spray[:3, :3]
        for edge in product((-147.2, 147.2), (-13., 13.), (-8., 8.)):
            self.assertLess(np.linalg.norm(local - edge, axis=1).min(), .001, edge)
        np.testing.assert_allclose([local[:, 0].min(), local[:, 0].max()], [-160., 160.], atol=.001)
        radius = np.linalg.norm(wing[:, :2], axis=1).max()
        low, high = wing[:, 2].min(), wing[:, 2].max()
        self.assertAlmostEqual(radius, e.task._radius, places=3)
        np.testing.assert_allclose([low, high], [-e.task._half_height, e.task._half_height], atol=.001)
        for name, height in zip(TOOLS, e.task._heights, strict=True):
            grip = vertices(name, "Grip")
            if name == "Spatula":
                # The flat barrel must reach the bevels without a ledge or an open seam.
                lower, upper = (vertices(name, key) for key in ("LowerRim", "UpperRim"))
                self.assertAlmostEqual(lower[:, 2].max(), grip[:, 2].min(), places=3)
                self.assertAlmostEqual(upper[:, 2].min(), grip[:, 2].max(), places=3)
                barrel = (grip - e.start[name][:3, 3]*1000) @ e.start[name][:3, :3]
                for edge in product((-4., 4.), (-12., 12.), (103.3, height-1.3)):
                    self.assertLess(np.linalg.norm(barrel - edge, axis=1).min(), .001, edge)
                grip = np.vstack((lower, grip, upper))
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
        loads = set()
        for seed in load_task(NAME).config.evaluation_seeds:
            e = Episode(NAME, seed)
            self.assertFalse(e.task.outcome.metrics["free"])
            self.assertTrue(e.task.outcome.metrics["stored"])
            loads.add(tuple(e.start[name][1, 3] for name in BOWLS))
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
        self.assertEqual(len(loads), len(load_task(NAME).config.evaluation_seeds))


@USD
class LoadingTests(unittest.TestCase):
    @staticmethod
    def prepared(seed=2):
        e = Episode(NAME, seed)
        for name in TOOLS+BOWLS:
            e.loads[name, "Washer/Rack"] = 1.
        return e

    @staticmethod
    def slide(e, opening):
        tray = e.start["Washer/Case"] @ e.task._rack_home @ pose(x=-opening)
        delta = tray @ np.linalg.inv(e.start["Washer/Rack"])
        for name in ("Washer/Rack", *TOOLS, *BOWLS):
            e.bodies[name].set(delta @ e.start[name])
        return tray

    def test_a_partial_spin_or_a_rack_left_out_is_insufficient(self):
        e = self.prepared()
        for yaw in (4, 9, 15, 18):
            e.bodies["Washer/Spray"].set(e.start["Washer/Spray"] @ pose(yaw=yaw))
            self.assertFalse(e.tick().success)
        self.assertFalse(e.wait().success)
        self.slide(e, 220)
        outcome = e.wait()
        self.assertTrue(outcome.metrics["stored"])
        self.assertTrue(outcome.metrics["free"])
        self.assertFalse(outcome.success)

    def test_relocation_must_keep_everything_loaded_and_supported(self):
        e = self.prepared()
        tray = self.slide(e, 0)
        e.bodies["Spatula"].set(tray @ e.task._free)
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
        e.bodies["BowlA"].set(tray @ np.linalg.solve(e.start["Washer/Rack"], e.start["BowlA"]))
        e.loads["BowlA", "Washer/Rack"] = 1.
        e.bodies["Spatula"].set(pose(z=-300))
        self.assertFalse(e.wait().success)

    def test_regrasp_requires_fresh_support_for_that_utensil(self):
        e = self.prepared()
        tray = self.slide(e, 0)
        target = tray @ e.task._free
        e.bodies["Spatula"].set(target)
        self.assertTrue(e.wait().success)
        # Other items sleep while the gripper takes the spatula's weight.
        e.loads.clear()
        e.fingers["Spatula"] = 2
        e.bodies["Spatula"].set(target @ pose(z=1.))
        picked = e.tick()
        self.assertTrue(picked.metrics["stored"])
        self.assertFalse(picked.metrics["supported"])
        e.fingers.clear()
        self.assertFalse(e.wait().success)
        e.bodies["Spatula"].set(target)
        e.loads["Spatula", "Washer/Rack"] = 1.
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)

    def test_all_clear_layouts_allow_either_order_in_the_outer_slots(self):
        for seed in load_task(NAME).config.evaluation_seeds:
            e = self.prepared(seed)
            tray = self.slide(e, 0)
            e.bodies["Scraper"].set(tray @ e.task._free)
            self.assertFalse(e.tick().metrics["free"])
            e.bodies["Spatula"].set(tray @ np.linalg.solve(e.start["Washer/Rack"], e.start["Scraper"]))
            self.assertTrue(e.wait().success)
