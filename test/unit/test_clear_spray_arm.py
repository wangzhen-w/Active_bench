"""A blade hidden under the flatware insert obstructs a passive spray bar."""

from importlib.util import find_spec
from itertools import product
import unittest
from unittest.mock import Mock

import numpy as np

from tasks.definitions.clear_spray_arm import BLADE_RADIUS_MM, BOWLS, TOOLS, layout, sweep_clearance
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.layouts.factors import assert_factors
from test.physics.fixtures import Episode, pose

NAME = "clear_spray_arm"
USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class SweepTests(unittest.TestCase):
    def test_fingertips_follow_the_settled_handle_orientation(self):
        from test.demos.driver import Pilot

        task = load_task(NAME, check_assets=False)
        task._clasp = task._free = np.eye(4)
        task._outside = 1
        arm = Mock(spec=Pilot)
        arm.rotation, arm.vertical = Pilot.rotation, Pilot.vertical
        arm.tcp.return_value = np.eye(4)
        first, settled = pose(yaw=2.7), pose(yaw=-2.4, tilt=.8)
        first[:3, 3], settled[:3, 3] = [30., 71., 112.], [30.5, 71., 112.]
        arm.fixture.side_effect = (first, settled, np.eye(4))
        task._transfer(arm, "L", "Medium")
        for call, clasp, height in zip(arm.move.call_args_list[:2], (first, settled), (90., 0.), strict=True):
            rot = call.kwargs["rot"]
            # Close square to the two flats, within the distal part of the finger pad.
            np.testing.assert_allclose(rot[:, 1], clasp[:3, 1], atol=1e-8)
            offset = rot.T @ (clasp[:3, 3] + [0., 0., height] - call.args[1])
            np.testing.assert_allclose(offset[:2], 0., atol=1e-8)
            self.assertTrue(6. < offset[2] < 10.)

    def test_paired_layouts_only_swap_the_lower_blades(self):
        cfg = load_task(NAME, check_assets=False).config
        assert_factors(self, map(layout, seeds_for(NAME)),
                       (-1, 1), (-1, 1), ("Medium", "Long"), (-8, 8), (206, 212, 218, 224))
        self.assertEqual(cfg.table, "robot_island")
        for seed in seeds_for(NAME):
            self.assertIn(seed ^ 1, seeds_for(NAME))
            a, b = layout(seed), layout(seed ^ 1)
            self.assertEqual(a, (-b[0], *b[1:]))

    @USD
    def test_the_part_above_the_slot_is_identical_on_all_three_lengths(self):
        from pxr import UsdGeom, UsdShade

        e = Episode(NAME)
        tools = [e.task.objects[key] for key in TOOLS]
        materials = [e.task.config.objects[key].entry.parent / "material" for key in TOOLS]
        for texture in ("basecolor_Grip.png", "basecolor_Apricot.png", "normal.png", "roughness.png"):
            self.assertEqual(len({(folder / texture).read_bytes() for folder in materials}), 1)
        for name in ("Guard", "Handle", "Ring", "Stem"):
            parts = [p.GetChild("Visuals").GetChild(name) for p in tools]
            for other in parts[1:]:
                attributes = ["points", "faceVertexIndices"]
                if name != "Stem":
                    attributes.append("primvars:st")
                for attr in attributes:
                    a, b = (mesh.GetAttribute(attr) for mesh in (parts[0], other))
                    self.assertTrue(a and b)
                    np.testing.assert_array_equal(a.Get(), b.Get())
                self.assertEqual(UsdGeom.Xformable(parts[0]).GetLocalTransformation(),
                                 UsdGeom.Xformable(other).GetLocalTransformation())
                materials = [UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial()[0] for p in (parts[0], other)]
                self.assertEqual(*[m.GetPrim().GetName() for m in materials])

    @USD
    def test_real_slots_pass_the_paddle_but_support_the_shoulder(self):
        from pxr import UsdGeom

        e = Episode(NAME, 2)
        rack = e.task.objects["Washer"].GetChild("Rack")
        bounds = UsdGeom.BBoxCache(0, [UsdGeom.Tokens.guide, UsdGeom.Tokens.default_])

        def extent(body, group, name):
            part = body.GetChild(group).GetChild(name)
            box = bounds.ComputeRelativeBound(part, body).ComputeAlignedBox()
            return np.array([box.GetMin(), box.GetMax()])*1000.

        left, right = [extent(rack, "Collision", part) for part in ("Rail0", "Rail1")]
        np.testing.assert_allclose([left[1, 2], right[1, 2]], 0., atol=.001)
        for name in TOOLS:
            tool = e.task.objects[name]
            guard = extent(tool, "Collision", "Guard")
            visible = extent(tool, "Visuals", "Guard")
            np.testing.assert_allclose(guard, visible, atol=.001)
            self.assertAlmostEqual(guard[0, 2], 0., places=3)
            # Include placement jitter and the small yaw of the handle.
            self.assertLess(guard[0, 0], left[1, 0]-5.)
            self.assertGreater(guard[1, 0], right[0, 0]+5.)
            paddle = extent(tool, "Collision", "Paddle")
            self.assertGreater(paddle[0, 0], left[1, 0]+3.)
            self.assertLess(paddle[1, 0], right[0, 0]-3.)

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

    def test_a_longer_blade_at_the_end_is_safe_but_leaning_inward_can_obstruct_the_rotor(self):
        depths = np.array([92., 42., 109., 109.])
        tools = np.stack([pose(-96, y, 72, tilt=tilt)
                          for y, tilt in ((-62, 0), (62, 0), (169, 0), (169, -16))])
        margins = sweep_clearance(tools, depths, 160., 10.)
        self.assertLess(margins[0], 0.)
        self.assertAlmostEqual(margins[1], 20.)
        self.assertGreater(margins[2], 15.)
        self.assertLess(margins[3], 0.)
        for yaw in range(0, 360, 23):
            rotated = sweep_clearance(pose(yaw=yaw) @ tools, depths, 160., 10.)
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
        self.assertEqual(joint.GetBody0Rel().GetTargets(), [root.GetChild("Rack").GetPath()])
        self.assertEqual(joint.GetBody1Rel().GetTargets(), [root.GetChild("Spray").GetPath()])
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
        for name, depth in zip(TOOLS, e.task._depths, strict=True):
            grip = vertices(name, "Grip")
            lower, upper = (vertices(name, key) for key in ("LowerRim", "UpperRim"))
            self.assertAlmostEqual(lower[:, 2].max(), grip[:, 2].min(), places=3)
            self.assertAlmostEqual(upper[:, 2].min(), grip[:, 2].max(), places=3)
            barrel = (grip - e.start[name][:3, 3]*1000) @ e.start[name][:3, :3]
            for edge in product((-4., 4.), (-12., 12.), (5.3, 84.7)):
                self.assertLess(np.linalg.norm(barrel - edge, axis=1).min(), .001, edge)
            paddle = vertices(name, "Paddle")
            tip = paddle - e.start[name][:3, 3]*1000
            self.assertAlmostEqual(-tip[:, 2].min(), depth, places=3)
            self.assertLess(np.linalg.norm(tip[:, :2], axis=1).max(), BLADE_RADIUS_MM)
            points = paddle - center
            radial = np.linalg.norm(points[:, :2], axis=1)
            if name == "Short":
                self.assertGreater(points[:, 2].min(), high)
            elif name == "Medium":
                self.assertLess(radial.max(), radius)
                self.assertLess(points[:, 2].min(), low)
                self.assertGreater(points[:, 2].max(), high)
            else:
                self.assertGreater(radial.min(), radius)

    @USD
    def test_only_the_lowered_view_separates_the_paired_paddles(self):
        from manifold3d import Manifold, Mesh64
        from pxr import Usd, UsdGeom

        from env.camera.config import load_config
        from env.environment import Environment
        from tasks.core.sightlines import bounds_in_link, sightlines
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        def triangles(part):
            mesh = UsdGeom.Mesh(part)
            points = np.asarray(mesh.GetPointsAttr().Get())
            faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get(), dtype=np.uint64).reshape(-1, 3)
            world = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(part)).T
            return points @ world[:3, :3].T + world[:3, 3], faces

        def shield(body, name):
            part = body.GetChild("Visuals").GetChild(name)
            return Manifold(Mesh64(*triangles(part)))

        sensor = load_config().cameras["cam_head"]
        half = np.asarray(sensor.resolution)/2
        focal = half/np.tan(np.radians(sensor.fov)/2)
        camera = offline_chains()["C"]
        lens = camera.fk(load_views(NAME)["under basket"]["q"][-1])
        lens[2, 3] += TABLE_HEIGHT
        lens[:3, 3] *= .001
        env = Environment()
        cfg = load_task(NAME).config
        scene = env.compose(Usd.Stage.CreateInMemory(), limits=cfg.scene_limits)
        front = np.array(env.cameras.get_camera(scene, "cam_head").GetCamera(0).frustum.GetPosition())
        wrists = [env.cameras.get_camera(scene, f"cam_{side}_wrist").GetCamera(0).frustum
                  for side in ("left", "right")]
        for seed in seeds_for(NAME)[::2]:
            first, second = Episode(NAME, seed), Episode(NAME, seed+1)
            blocked = layout(seed)[2]
            for name, frame in first.start.items():
                # Everything except the two hidden paddle lengths stays in place.
                other = {"Short": blocked, blocked: "Short"}.get(name, name)
                np.testing.assert_allclose(frame, second.start[other], atol=1e-8)
            tips = []
            for e in (first, second):
                rack = e.task.objects["Washer"].GetChild("Rack")
                insert = shield(rack, "Insert")
                tray = e.start["Washer/Rack"]
                rotor = e.task.objects["Washer"].GetChild("Spray")
                solids = [(tray, bounds_in_link(rack)), (e.start["Washer/Spray"], bounds_in_link(rotor))]
                bounds = UsdGeom.BBoxCache(0, [UsdGeom.Tokens.default_])
                for name in ("Short", blocked):
                    tool = e.task.objects[name]
                    paddle = tool.GetChild("Visuals").GetChild("Paddle")
                    box = bounds.ComputeWorldBound(paddle)
                    self.assertFalse(any(wrist.Intersects(box) for wrist in wrists), (seed, name))
                    # Test the actual drain holes and slots. A collider box could cover a gap.
                    points, faces = triangles(paddle)
                    samples = np.concatenate((points, points[faces].mean(axis=1)))
                    guard = shield(tool, "Guard")
                    self.assertTrue(all(insert.ray_cast(front, p) or guard.ray_cast(front, p)
                                        for p in samples), (seed, name))
                    # Both blades must reveal the bottom edge, including its centre.
                    edge = points[np.isclose(points[:, 2], points[:, 2].min(), atol=1e-7)]
                    tip = edge.mean(axis=0)
                    self.assertTrue(sightlines(tip[None], lens[None, :3, 3], solids).all(), (seed, name))
                    self.assertGreaterEqual(sightlines(edge, lens[None, :3, 3], solids).mean(), .5)
                    tips.append(tip)
            local = (tips-lens[:3, 3]) @ lens[:3, :3]
            pixels = local[:, :2]*focal/-local[:, 2:]
            self.assertTrue((local[:, 2] < 0.).all())
            self.assertTrue((abs(pixels) < half*.9).all())
            # Compare the short and blocking tip at each of the two positions.
            self.assertTrue((np.abs(pixels[:2, 1]-pixels[3:1:-1, 1]) > 30.).all())


@USD
class LoadingTests(unittest.TestCase):
    @staticmethod
    def prepared(seed=2):
        e = Episode(NAME, seed)
        for name in TOOLS+BOWLS:
            e.loads[name, "Washer/Rack"] = 1.
        return e

    @staticmethod
    def slide(e, opening=0):
        tray = e.start["Washer/Case"] @ e.task._rack_home @ pose(x=-opening)
        delta = tray @ np.linalg.inv(e.start["Washer/Rack"])
        for name in ("Washer/Rack", "Washer/Spray", *TOOLS, *BOWLS):
            e.bodies[name].set(delta @ e.start[name])
        return tray

    def test_blind_push_and_moving_the_wrong_item_fail(self):
        e = self.prepared()
        self.slide(e)
        for yaw in (4, 9, 15, 18):
            body = e.bodies["Washer/Spray"]
            body.set(e.start["Washer/Case"] @ e.task._rack_home @
                     np.linalg.solve(e.start["Washer/Rack"], e.start["Washer/Spray"]) @ pose(yaw=yaw))
            self.assertFalse(e.tick().metrics["free"])
        self.assertFalse(e.wait().success)
        for name in ("Short", "Long", "BowlA"):
            e = self.prepared()
            e.hold(name, height=120)
            e.bodies[name].set(e.start[name])
            e.hold("Medium", height=120)
            tray = self.slide(e)
            e.bodies["Medium"].set(tray @ e.task._free)
            outcome = e.wait()
            self.assertTrue(outcome.metrics["free"])
            self.assertEqual(outcome.failure, "other_item_moved")
            self.assertFalse(outcome.success)

    def test_tipping_a_neighbour_at_the_shoulder_counts_as_moving_it(self):
        e = self.prepared()
        e.bodies["Long"].set(e.start["Long"] @ pose(tilt=8))
        self.assertEqual(e.tick().failure, "other_item_moved")

    def test_clearance_alone_cannot_replace_a_grasp_and_a_supported_release(self):
        e = self.prepared()
        target = self.slide(e) @ e.task._free
        e.bodies["Medium"].set(target)
        self.assertFalse(e.wait().success)
        e = self.prepared()
        e.hold("Medium", height=120)
        at_start = e.start["Washer/Rack"] @ e.task._free
        e.bodies["Medium"].set(at_start)
        self.assertFalse(e.wait().success)
        target = self.slide(e) @ e.task._free
        e.bodies["Medium"].set(target @ pose(y=-16))
        self.assertTrue(e.tick().metrics["free"])
        self.assertFalse(e.wait().success)
        e.bodies["Medium"].set(target)
        self.assertTrue(e.wait().success)
        e.loads.clear()
        self.assertTrue(e.wait().success)  # Sleeping loads stop reporting forces.
        e.fingers["Medium"] = 2
        self.assertFalse(e.tick().metrics["supported"])
        e.fingers.clear()
        self.assertFalse(e.wait().success)
        e.loads["Medium", "Washer/Rack"] = 1.
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        e.fingers["Washer/Spray"] = 1
        self.assertFalse(e.tick().success)

    def test_relocating_only_the_obstructing_blade_succeeds_in_every_layout(self):
        for seed in seeds_for(NAME):
            e = self.prepared(seed)
            target = layout(seed)[2]
            self.assertTrue(e.task.outcome.metrics["stored"])
            self.assertFalse(e.task.outcome.metrics["free"])
            e.hold(target, height=120)
            tray = self.slide(e)
            e.bodies[target].set(tray @ e.task._free)
            outcome = e.wait()
            self.assertTrue(outcome.success, (seed, outcome))
            self.assertGreater(outcome.metrics["clearance_mm"], 12.)
