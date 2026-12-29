"""Assemble the evaluation backgrounds with the installed robot and sensors offline."""

import unittest

import numpy as np

from tasks.registry import load_task
from test.layouts.scenes import PROFILES, REFERENCE_SCENES, reference_stage


class ReferenceScenes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from pxr import PhysxSchema, Usd  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Run via bash scripts/usd_python.sh for offline joint state checks")

    def test_native_projection_and_independent_focal_lengths(self):
        from pxr import Usd, UsdGeom
        from env.camera.camera import VirtualCameras

        stage = Usd.Stage.CreateInMemory()
        rig = VirtualCameras()
        for name in rig.models:
            lens = UsdGeom.Camera.Define(stage, "/" + name)
            rig.apply_image_settings(lens)
            self.assertIsNone(lens.GetPrim().GetAttribute("omni:lensdistortion:model").Get())
        # A custom lens can require independent fx and fy. Remounting the default
        # over an exported scene must suppress that lens in the weaker layer.
        head = UsdGeom.Camera.Get(stage, "/cam_head")
        model = "omni:lensdistortion:model"
        rig._optics["cam_head"].fov = (96., 71.)
        rig.apply_image_settings(head)
        self.assertEqual(head.GetPrim().GetAttribute(model).Get(), "opencvPinhole")
        with Usd.EditContext(stage, stage.GetSessionLayer()):
            VirtualCameras().apply_image_settings(head)
        self.assertIsNone(head.GetPrim().GetAttribute(model).Get())
        self.assertAlmostEqual(head.GetHorizontalApertureAttr().Get() / head.GetVerticalApertureAttr().Get(),
                               4 / 3, delta=2e-6)

    def test_reference_camera_rig(self):
        from pxr import PhysxSchema, UsdGeom, UsdPhysics

        self.assertEqual(tuple(PROFILES), (None, *REFERENCE_SCENES))
        cameras = {
            "cam_head": (-.26817, .003, 1.365),
            "cam_left_wrist": (-.26319, .299455, .9755),
            "cam_right_wrist": (-.26319, -.300545, .9755),
        }
        for seed, expected in PROFILES.items():
            with self.subTest(scene_seed=seed):
                stage = reference_stage(seed)
                scene = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
                self.assertEqual(scene.get("seed"), seed)
                self.assertEqual(tuple(scene[k] for k in ("room", "table", "finish", "sky", "lamps")), expected)
                axes = [p for p in stage.Traverse() if p.IsA(UsdPhysics.RevoluteJoint)]
                self.assertEqual(len(axes), 18)
                for joint in axes:
                    initial = PhysxSchema.JointStateAPI.Get(joint, "angular")
                    drive = UsdPhysics.DriveAPI.Get(joint, "angular")
                    self.assertEqual(initial.GetPositionAttr().Get(), drive.GetTargetPositionAttr().Get())
                    self.assertEqual(initial.GetVelocityAttr().Get(), 0.)
                poses = {p.GetName(): np.asarray(UsdGeom.Xformable(p).ComputeLocalToWorldTransform(0)).T
                         for p in stage.Traverse() if p.IsA(UsdGeom.Camera)}
                self.assertEqual(poses.keys(), cameras.keys())
                for key, position in cameras.items():
                    np.testing.assert_allclose(poses[key][:3, 3], position, atol=.0001)
                # A USD camera looks along local -Z. Head pose before physics settle.
                np.testing.assert_allclose(-poses["cam_head"][:3, 2], [.5, 0., -np.sqrt(.75)], atol=.0001)

    def test_daylight_groups_change_only_the_environment_light(self):
        from test.gallery.render_scene_views import DAYLIGHT

        maps = set()
        for room, (task, seeds) in DAYLIGHT.items():
            self.assertFalse(load_task(task).config.cue.lamps)
            baseline = None
            for seed, sky in zip(seeds, ("overcast", "cloudy", "sunny"), strict=True):
                with self.subTest(room=room, scene_seed=seed):
                    stage = reference_stage(seed)
                    scene = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
                    self.assertEqual(scene["room"], room)
                    self.assertEqual(scene["sky"], sky)
                    settings = tuple(scene[key] for key in ("table", "finish", "floor", "wall", "lamps"))
                    if baseline is None:
                        baseline = settings
                    self.assertEqual(settings, baseline)
                    maps.add(scene["hdri"])
        self.assertEqual(len(maps), 9)

    def test_glare_changes_only_the_fixture(self):
        lamps = load_task("pack_spare_battery").config.cue.lamps
        card = load_task("build_card_house").config.cue.lamps
        stage = reference_stage(49)
        ordinary = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
        self.assertEqual(ordinary.pop("lamps"), "softbox")
        rectangles = ordinary.pop("rect_lights")
        windows = {k: v for k, v in rectangles.items() if "/Daylight/" in k}
        self.assertEqual(len(windows), 2)
        self.assertEqual(len(rectangles), 7)
        for allowed, name, rectangles, disks in ((lamps, "inspection_bars", 9, 0), (card, "card_spot", 7, 1)):
            with self.subTest(fixture=name):
                stage = reference_stage(49, {"lamps": allowed})
                info = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
                self.assertEqual(info.pop("lamps"), name)
                positions = info.pop("rect_lights")
                self.assertEqual(len(positions), rectangles)
                self.assertEqual({k: v for k, v in positions.items() if "/Daylight/" in k}, windows)
                self.assertEqual(len(info.pop("disk_lights", {})), disks)
                self.assertEqual(ordinary, info)
