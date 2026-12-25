"""Check the two real manipulator configurations without starting Kit."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import numpy as np
import yaml

from env.camera.observation import _camera_pose
from env.environment import Environment
from env.motion.control import action_space
from env.robot.config import ARM_MODELS, DEFAULT_ROBOT_CONFIG, load_config, profile_path
from env.robot.robot import RobotAssembly


class ProfileTests(unittest.TestCase):
    def test_changing_the_head_keeps_both_manipulators(self):
        self.assertEqual(DEFAULT_ROBOT_CONFIG, profile_path("camera_arm", "x5"))
        for model in ARM_MODELS:
            moving = load_config(profile_path("camera_arm", model))
            fixed = load_config(profile_path("fixed_camera", model))
            arm = moving.robots.pop("camera_arm")
            self.assertEqual(arm.type, "piper")
            self.assertFalse(arm.gripper)
            self.assertIsNone(moving.fixed_camera)
            self.assertEqual(fixed.robots, moving.robots)
            self.assertEqual(fixed.fixed_camera.model, arm.camera_mounts["wrist"].model)
            self.assertEqual((fixed.fixed_camera.height, fixed.fixed_camera.pitch_down), (.60, 60))
            for side in ("left", "right"):
                spec = fixed.robots[side + "_arm"]
                self.assertEqual(spec.type, model)
                self.assertTrue(spec.gripper)
                self.assertEqual(spec.camera_mounts["wrist"].channel, f"cam_{side}_wrist")

    def test_invalid_head_choices(self):
        with self.assertRaisesRegex(ValueError, "Unknown robot profile"):
            profile_path("humanoid")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.yaml"
            data = yaml.safe_load(profile_path("fixed_camera").read_text())
            data["robots"]["camera_arm"] = {"type": "piper"}
            path.write_text(yaml.safe_dump(data))
            with self.assertRaisesRegex(ValueError, "no camera_arm"):
                RobotAssembly(path)
            del data["robots"]["camera_arm"]
            data["fixed_camera"]["pitch_down"] = 90
            path.write_text(yaml.safe_dump(data))
            with self.assertRaisesRegex(ValueError, "pitch_down"):
                RobotAssembly(path)
            data["fixed_camera"]["pitch_down"] = 60
            data["robots"]["left_arm"]["camera_mounts"]["wrist"]["channel"] = "cam_head"
            path.write_text(yaml.safe_dump(data))
            with self.assertRaisesRegex(ValueError, "cam_head.*already assigned"):
                RobotAssembly(path)


class RigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from pxr import Usd  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_fixed_stand_has_three_sensors_and_only_two_articulations(self):
        from pxr import Usd, UsdGeom, UsdPhysics
        from env.motion.planning.robot_model import collision_prims

        for model in ARM_MODELS:
            env = Environment(robot_config=profile_path("fixed_camera", model))
            stage = env.compose(Usd.Stage.CreateInMemory())
            world = stage.GetDefaultPrim()
            bodies = {p.GetName() for p in stage.Traverse() if p.HasAPI(UsdPhysics.ArticulationRootAPI)}
            self.assertEqual(bodies, {"left_arm", "right_arm"})
            self.assertFalse(world.GetChild("camera_arm"))
            self.assertFalse(world.GetChild("RobotPedestals"))
            stand = world.GetChild("CameraStand")
            self.assertTrue(stand)
            self.assertFalse(any(p.HasAPI(UsdPhysics.RigidBodyAPI) for p in Usd.PrimRange(stand)))
            shapes = {shape.GetName() for shape in collision_prims(stand)}
            self.assertTrue({"FootCollision", "Collision", "PlateCollision", "Housing"} <= shapes)
            self.assertEqual(env.robots.camera_models, env.cameras.models)
            arms = {k: env.create_motion(world, k) for k in bodies}
            self.assertEqual({k: v.shape for k, v in action_space(arms).items()},
                             {"left_arm": (7,), "right_arm": (7,)})
            self.assertEqual({p.GetName() for p in stage.Traverse() if p.IsA(UsdGeom.Camera)},
                             {"cam_head", "cam_left_wrist", "cam_right_wrist"})
            for side in ("left", "right"):
                name = f"{side}_arm"
                lens = env.cameras.get_camera(stage, f"cam_{side}_wrist").GetPrim()
                link = world.GetChild(name).GetChild("link6")
                self.assertTrue(lens.GetPath().HasPrefix(link.GetPath()))
                pose = np.array(UsdGeom.Xformable(link).ComputeLocalToWorldTransform(0)).T.copy()

                def live(link_name):
                    self.assertEqual(link_name, "link6")
                    return pose

                arm = SimpleNamespace(model=arms[name].model, link_pose=live)
                current = _camera_pose(lens, {name: arm})
                original = current()
                expected = np.asarray(UsdGeom.Xformable(lens).ComputeLocalToWorldTransform(0)).T
                np.testing.assert_allclose(original, expected @ np.diag([1, -1, -1, 1]), atol=1e-7)
                pose[0, 3] += .025
                np.testing.assert_allclose(current()[:3, 3] - original[:3, 3], [.025, 0, 0], atol=1e-7)

    def test_mast_adjustment_and_replacing_the_rig(self):
        from pxr import Usd, UsdGeom

        stage = Usd.Stage.CreateInMemory()
        moving = Environment()
        moving.compose(stage, limits={"table": ["robot_island"]})
        world = stage.GetDefaultPrim()
        fixed = Environment(robot_config=profile_path("fixed_camera"))
        spec = fixed.robots.profile.fixed_camera
        for height, angle in ((spec.height, spec.pitch_down), (.7, 55.)):
            spec.height, spec.pitch_down = height, angle
            fixed.robots.create(world)
            fixed.mount_cameras(stage)
            self.assertFalse(world.GetChild("camera_arm"))
            head = fixed.cameras.get_camera(stage, "cam_head")
            matrix = np.asarray(head.ComputeLocalToWorldTransform(0)).T
            theta = np.radians(angle)
            np.testing.assert_allclose(matrix[:3, 3], [-.45, 0, .765 + height], atol=1e-7)
            np.testing.assert_allclose(-matrix[:3, 2], [np.cos(theta), 0, -np.sin(theta)], atol=1e-7)
            np.testing.assert_allclose(matrix[:3, 0], [0, -1, 0], atol=1e-7)
            cache = UsdGeom.BBoxCache(0, ["default", "render", "guide"], False, True)

            def bounds(path):
                shape = stage.GetPrimAtPath("/World/CameraStand/" + path)
                return cache.ComputeRelativeBound(shape, world).ComputeAlignedRange()

            foot, post, cap = map(bounds, ("FootCollision", "Post/Collision", "Head/CapCollision"))
            self.assertAlmostEqual(foot.GetMin()[2], .765, places=6)
            self.assertAlmostEqual(foot.GetMax()[2], post.GetMin()[2], places=6)
            self.assertAlmostEqual(post.GetMax()[2], cap.GetMin()[2], places=6)

            # Require 1 mm of clearance along the tilted bracket's local Z axis.
            mount = stage.GetPrimAtPath("/World/CameraStand/Head")
            pivot = mount.GetChild("Pivot")
            top = cache.ComputeRelativeBound(mount.GetChild("CapCollision"), pivot).ComputeAlignedRange()
            for part in Usd.PrimRange(pivot):
                if part.IsA(UsdGeom.Gprim):
                    extent = cache.ComputeRelativeBound(part, pivot).ComputeAlignedRange()
                    self.assertGreater(extent.GetMin()[2] - top.GetMax()[2], .001, part.GetPath())
        moving.robots.create(world)
        moving.mount_cameras(stage)
        self.assertFalse(world.GetChild("CameraStand"))
        self.assertTrue(moving.cameras.get_camera(stage, "cam_head").GetPath().HasPrefix("/World/camera_arm"))

    def test_camera_stand_rejects_overhanging_foot(self):
        from pxr import Usd

        env = Environment(robot_config=profile_path("fixed_camera"))
        # At 60° the post sits 51 mm behind the camera. Moving it 60 mm farther
        # back puts the 32 mm half-foot over the island's 136 mm rear edge.
        env.robots.profile.fixed_camera.pitch_down = 60
        for arm in env.robots.instances.values():
            x, y, z = arm.position
            arm.position = (x - .060, y, z)
        with self.assertRaisesRegex(ValueError, "level surface"):
            env.compose(Usd.Stage.CreateInMemory(), limits={"table": ["robot_island"]})
