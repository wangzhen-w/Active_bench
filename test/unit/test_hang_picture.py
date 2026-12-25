"""Two physically independent supports and hidden offsets on a freestanding picture wall."""

from importlib.util import find_spec
import unittest

import numpy as np

from tasks.definitions.hang_picture import layout
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.layouts.factors import assert_factors
from test.physics.fixtures import Episode, pose


class PictureLayouts(unittest.TestCase):
    def test_factorial_offsets(self):
        spec = load_task("hang_picture", check_assets=False).config
        self.assertEqual(spec.table, "robot_island")
        assert_factors(self, map(layout, seeds_for("hang_picture")),
                       (-14, 14), ("Left", "Right"), (-12, 12), (-9, 9), "ABCD")



@unittest.skipUnless(find_spec("pxr"), "Run with scripts/usd_python.sh")
class HangerTests(unittest.TestCase):
    def test_frame_and_retaining_strips_follow_the_visible_bevels(self):
        from pxr import UsdGeom, UsdPhysics

        stage = Episode("hang_picture").stage
        for base, part in (("Picture", "Stile"), ("Picture", "Rail"), ("Wall/Frame", "Strip")):
            for index in range(2):
                with self.subTest(part=part, index=index):
                    root = stage.GetPrimAtPath("/World/" + base)
                    name = part + str(index)
                    contact = root.GetChild("Collision").GetChild(name)
                    self.assertTrue(contact.IsA(UsdGeom.Mesh))
                    self.assertEqual(UsdPhysics.MeshCollisionAPI(contact).GetApproximationAttr().Get(),
                                     "convexHull")
                    wood = root.GetChild("Visuals").GetChild(name)
                    a, b = (UsdGeom.Mesh(prim) for prim in (contact, wood))
                    np.testing.assert_allclose(a.GetLocalTransformation(), b.GetLocalTransformation())
                    np.testing.assert_allclose(a.GetPointsAttr().Get(), b.GetPointsAttr().Get())

    def test_looking_over_the_frame_reveals_both_bridges(self):
        from env.camera.config import load_config
        from tasks.core.sightlines import bounds_in_link, sightlines
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        sensor = load_config().cameras["cam_head"]
        half = np.asarray(sensor.resolution)/2
        focal = half/np.tan(np.radians(sensor.fov)/2)
        head = offline_chains()["C"]
        poses = load_views("hang_picture")
        front = head.fk(head.home)
        above = head.fk(poses["bridges"]["q"][-1])
        for lens in (front, above):
            lens[2, 3] += TABLE_HEIGHT
            lens[:3, 3] *= .001
        origins, fittings = [], []
        for seed in seeds_for("hang_picture"):
            e = Episode("hang_picture", seed)
            frame = e.start["Picture"]
            hook = e.start["Wall/LeftHook"]
            origins.append([frame[1, 3], hook[1, 3], hook[2, 3]])
            fittings.append([(e.start[f"Wall/{side}Hook"] @ seat)[:3, 3]
                             for side, seat in zip(e.task.sides, e.task._seats)]
                            + [(frame @ mount)[:3, 3] for mount in (*e.task._bridges, *e.task._pulls)])
            occluder = [(frame, bounds_in_link(e.task.objects["Picture"]))]
            # Look just above the top face of each 10 mm steel bridge.
            points = np.array([(frame @ bridge @ [0., y, .0101, 1.])[:3]
                               for bridge in e.task._bridges for y in (-.012, .012)])
            self.assertFalse(sightlines(points, front[None, :3, 3], occluder).any())
            self.assertTrue(sightlines(points, above[None, :3, 3], occluder).all())
            rays = (points - above[:3, 3]) @ above[:3, :3]
            pixels = focal*rays[:, :2]/-rays[:, 2:]
            self.assertTrue((rays[:, 2] < 0).all())
            self.assertTrue((abs(pixels) < half*.5).all())
            self.assertTrue((np.linalg.norm(pixels[1::2] - pixels[::2], axis=1) > 20).all())
        positions = 1000*np.array(origins)
        a, b = np.triu_indices(len(positions), 1)
        self.assertGreater(np.abs(positions[a]-positions[b]).max(axis=1).min(), .099)
        # Identical ledge and hook settings can hide different grips or hangers.
        # Even the smallest 18 mm pitch loses at most 3 mm of jitter at each end.
        hardware = 1000*np.asarray(fittings)
        shifts = np.linalg.norm(hardware[a] - hardware[b], axis=2)
        self.assertGreaterEqual(shifts.max(axis=1).min(), 18. - 2*3. - .001)

    def test_each_pull_has_two_real_bearing_surfaces_and_moves_with_the_picture(self):
        from pxr import UsdGeom, UsdPhysics

        cases = {layout(seed)[-1]: seed for seed in seeds_for("hang_picture")}
        centres = []
        for key, seed in sorted(cases.items()):
            e = Episode("hang_picture", seed)
            picture = e.task.objects["Picture"]
            grips = picture.GetChild("Grips")
            height = e.task._pulls[0][2, 3]
            self.assertAlmostEqual(height, e.task._pulls[1][2, 3])
            centres.append(UsdPhysics.MassAPI(picture).GetCenterOfMassAttr().Get()[2])
            cache = UsdGeom.XformCache()
            for side, sign, pull in zip(("Left", "Right"), (1, -1), e.task._pulls):
                np.testing.assert_allclose(pull[:2, 3], [0, .206*sign])
                for label, dz in (("Top", .00825), ("Bottom", -.00825)):
                    pad = grips.GetChild("Collision").GetChild(side+label)
                    mesh = grips.GetChild("Visuals").GetChild(side+label)
                    self.assertTrue(pad.HasAPI(UsdPhysics.CollisionAPI))
                    self.assertTrue(mesh.IsA(UsdGeom.Mesh))
                    centre = np.asarray(cache.ComputeRelativeTransform(pad, picture)[0])[3, :3]
                    np.testing.assert_allclose(centre, pull[:3, 3]+[0, 0, dz], atol=1e-7)
                    shape = np.array(UsdGeom.Mesh(mesh).GetPointsAttr().Get())
                    self.assertAlmostEqual(np.ptp(shape[:, 2]), .0015, places=6)
        self.assertEqual(len(centres), 4)
        self.assertTrue(np.all(np.diff(centres) > 0.))

    def target(self, e):
        return e.start["Wall/LeftHook"] @ e.task._seats[0] @ np.linalg.inv(e.task._bridges[0])

    def test_same_front_different_mount_on_the_same_hook_pair(self):
        from pxr import UsdGeom

        a, b = Episode("hang_picture", 0), Episode("hang_picture", 53)
        cue = a.task.config.cue
        self.assertTrue(cue.require_all)
        for path in cue.paths:
            self.assertTrue(UsdGeom.Mesh(a.stage.GetPrimAtPath(path)))
        np.testing.assert_array_equal(a.start["Wall/Frame"], b.start["Wall/Frame"])
        np.testing.assert_array_equal(a.task._pulls, b.task._pulls)
        for index, side in enumerate(("Left", "Right")):
            np.testing.assert_allclose(self.target(a) @ a.task._bridges[index],
                                       a.start["Wall/"+side+"Hook"] @ a.task._seats[index], atol=1e-7)
        # Place either hanger pattern onto B's actual anchors, accounting for
        # the independent height and lateral position of the two screws.
        wrong = b.start["Wall/LeftHook"] @ b.task._seats[0] @ np.linalg.inv(a.task._bridges[0])
        self.assertAlmostEqual(abs(wrong[1, 3]-self.target(b)[1, 3]), .024, places=6)
        b.hold("Picture")
        b.loads["Picture", "Wall/LeftHook"] = b.loads["Picture", "Wall/RightHook"] = 2.2
        b.bodies["Picture"].set(wrong)
        self.assertFalse(b.wait().success)
        b.bodies["Picture"].set(self.target(b))
        self.assertTrue(b.wait().success)

    def test_level_is_not_sufficient_when_only_one_side_is_supported(self):
        e = Episode("hang_picture")
        e.hold("Picture")
        e.bodies["Picture"].set(self.target(e))
        e.loads["Picture", "Wall/LeftHook"] = 4.54
        self.assertFalse(e.wait().success)
        e.loads.clear()
        e.loads["Picture", "Wall/RightHook"] = 4.54
        self.assertFalse(e.wait().success)
        e.fingers["Picture"] = 1
        e.loads["Picture", "Wall/LeftHook"] = e.loads["Picture", "Wall/RightHook"] = 2.27
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertFalse(e.tick().success)
        e.loads.clear()
        asleep = e.wait()
        self.assertTrue(asleep.success)
        self.assertAlmostEqual(asleep.metrics["left_support_n"], 2.27)
        e.bodies["Picture"].set(self.target(e) @ pose(x=-14))
        self.assertFalse(e.tick().success)
        e.bodies["Picture"].set(self.target(e))
        self.assertFalse(e.wait().success)

    def test_one_loaded_hook_cancels_an_earlier_two_hook_rest(self):
        e = Episode("hang_picture", 0)
        e.hold("Picture")
        target = self.target(e)
        e.bodies["Picture"].set(target)
        e.loads["Picture", "Wall/LeftHook"] = e.loads["Picture", "Wall/RightHook"] = 2.27
        self.assertTrue(e.wait().success)

        # Roll around the right saddle. The left bridge rises by about 1 mm,
        # still within the throat, and the right hook takes the entire load.
        pivot = e.task._bridges[1]
        e.bodies["Picture"].set(target @ pivot @ pose(tilt=.25) @ np.linalg.inv(pivot))
        e.loads.clear()
        e.loads["Picture", "Wall/RightHook"] = 4.54
        result = e.tick()
        self.assertTrue(result.metrics["seated"])
        self.assertFalse(result.success)
        self.assertFalse(result.metrics["both_supported"])
        self.assertEqual(result.metrics["stable_s"], 0.)
        self.assertEqual(result.metrics["left_support_n"], 0.)
        e.loads.clear()
        self.assertFalse(e.wait().success)
        e.bodies["Picture"].set(target)
        e.loads["Picture", "Wall/LeftHook"] = e.loads["Picture", "Wall/RightHook"] = 2.27
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)

    def test_both_bridges_must_stay_between_the_lips(self):
        e = Episode("hang_picture", 6)
        e.hold("Picture")
        e.loads["Picture", "Wall/LeftHook"] = e.loads["Picture", "Wall/RightHook"] = 2.27
        for error in (pose(z=7), pose(x=-11), pose(y=12), pose(yaw=5), pose(tilt=4)):
            e.bodies["Picture"].set(self.target(e) @ error)
            self.assertFalse(e.wait().success)
        e.bodies["Picture"].set(self.target(e))
        self.assertTrue(e.wait().success)

    def test_dropped_frame_and_displaced_partition_fail_immediately(self):
        for name, delta, failure in (("Picture", pose(z=-240), "dropped_picture"),
                                     ("Wall/Frame", pose(x=12), "wall_moved")):
            e = Episode("hang_picture")
            e.bodies[name].set(e.start[name] @ delta)
            self.assertEqual(e.tick().failure, failure)
            e.bodies[name].set(e.start[name])
            self.assertEqual(e.tick().failure, failure)
