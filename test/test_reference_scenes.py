"""Assemble the evaluation backgrounds with the installed robot and sensors offline."""

import unittest

import numpy as np

from env.environment import Environment
from scripts.episode_plan import REFERENCE_SCENES
from tasks.registry import load_task


# Deliberate changes to the reference scenes also require updating docs/scenes.md.
PROFILES = {
    None: ("maker_workshop", "rectangular_table", "white_oak", "overcast", "bench_key"),
    1: ("maker_workshop", "rectangular_table", "white_oak", "sunny", "inspection_bars"),
    24: ("inspection_lab", "rectangular_table", "basalt_laminate", "cloudy", "bench_key"),
    49: ("pantry_studio", "rectangular_table", "walnut", "overcast", "softbox"),
}


def reference_stage(scene_seed, limits=None):
    from pxr import Usd

    return Environment().compose(
        Usd.Stage.CreateInMemory(), mode="clean" if scene_seed is None else "random",
        seed=scene_seed, limits=limits,
    )


class ReferenceScenes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from pxr import PhysxSchema, Usd  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Run via bash scripts/usd_python.sh for offline joint state checks")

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

    def test_daylight_groups_change_only_the_dome(self):
        from test.render_scene_views import DAYLIGHT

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
        lamps = load_task("set_audio_mix").config.cue.lamps
        card = load_task("build_card_house").config.cue.lamps
        stage = reference_stage(49)
        ordinary = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
        self.assertEqual(ordinary.pop("lamps"), "softbox")
        self.assertEqual(len(ordinary.pop("rect_lights")), 5)
        for allowed, name, rectangles, disks in ((lamps, "inspection_bars", 7, 0), (card, "card_spot", 5, 1)):
            with self.subTest(fixture=name):
                stage = reference_stage(49, {"lamps": allowed})
                info = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
                self.assertEqual(info.pop("lamps"), name)
                self.assertEqual(len(info.pop("rect_lights")), rectangles)
                self.assertEqual(len(info.pop("disk_lights", {})), disks)
                self.assertEqual(ordinary, info)
