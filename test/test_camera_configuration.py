"""Check the current camera YAML schema and its authored USD optics."""

import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
from pxr import Usd, UsdGeom
import yaml

from env.camera_manager import CameraManager


class CameraConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='active-bench-camera-config-')
        self.addCleanup(self.directory.cleanup)
        self.profile = Path(self.directory.name) / 'cameras.yaml'

    def manager(self, profile):
        self.profile.write_text(yaml.safe_dump(profile))
        return CameraManager(self.profile)

    def world(self):
        stage = Usd.Stage.CreateInMemory()
        UsdGeom.SetStageMetersPerUnit(stage, 1)
        world = UsdGeom.Xform.Define(stage, '/World').GetPrim()
        stage.SetDefaultPrim(world)
        return stage, world

    def assert_optics(self, manager, stage, name, resolution, fov, clip=(.005, 10.)):
        camera = manager.get_camera(stage, name)
        self.assertEqual(manager.resolution(camera), resolution)
        focal = camera.GetFocalLengthAttr().Get()
        for aperture, degrees in zip((camera.GetHorizontalApertureAttr().Get(),
                                      camera.GetVerticalApertureAttr().Get()), fov):
            self.assertAlmostEqual(math.degrees(2 * math.atan(aperture / (2 * focal))), degrees, places=5)
        prefix = 'omni:lensdistortion:opencvPinhole:'
        expected = [resolution[i] / (2 * math.tan(math.radians(fov[i]) / 2)) for i in (0, 1)]
        actual = [camera.GetPrim().GetAttribute(prefix + key).Get() for key in ('fx', 'fy')]
        np.testing.assert_allclose(actual, expected, rtol=1e-6)
        np.testing.assert_allclose(camera.GetClippingRangeAttr().Get(), clip, rtol=1e-6)

    def test_default_and_explicit_model_values(self):
        manager = CameraManager()
        self.assertEqual(manager._optics['cam_left_wrist'].resolution, (640, 480))
        self.assertEqual(manager._optics['cam_head'].horizontal_fov, 96.)
        manager = self.manager({'cameras': {'cam_left_wrist': {'resolution': None, 'fov': None}}})
        self.assertEqual(set(manager.models), {'cam_left_wrist'})
        self.assertEqual(manager._optics['cam_left_wrist'].resolution, (1280, 720))
        self.assertEqual(manager._optics['cam_left_wrist'].horizontal_fov, 87.)

    def test_switch_model_uses_its_parameters(self):
        manager = self.manager({'exposure': {'iso': 400}, 'cameras': {'cam_left_wrist': {'type': 'd455'}}})
        optics = manager._optics['cam_left_wrist']
        self.assertEqual(optics.resolution, (1280, 800))
        self.assertEqual((optics.horizontal_fov, optics.vertical_fov), (90., 65.))
        self.assertEqual(manager.exposure['iso'], 400)
        self.assertFalse(manager.exposure['auto_exposure'])

    def test_disabled_channels_and_fixed_rgbd_camera(self):
        manager = self.manager({'cameras': {
            'cam_left_wrist': None, 'cam_right_wrist': {'enabled': False},
            'inspection': {'type': 'd405', 'pose': {'position': [0, 0, 2]}, 'outputs': ['rgb', 'depth'],
                           'resolution': [96, 64], 'fov': [75., 45.]},
        }})
        self.assertEqual(manager.models, {'inspection': 'd405'})
        self.assertEqual(manager.outputs['inspection'], ('rgb', 'depth'))
        stage, world = self.world()
        manager.create_fixed_mounts(world)
        manager.mount(stage)
        self.assert_optics(manager, stage, 'inspection', (96, 64), (75., 45.))

    def test_current_scene_can_be_reconfigured_after_flattening(self):
        profile = {'cameras': {'inspection': {'type': 'd405', 'pose': {'position': [0, 0, 2]},
                                              'resolution': [96, 64], 'fov': [75., 45.]}}}
        manager = self.manager(profile)
        stage, world = self.world()
        manager.create_fixed_mounts(world)
        manager.mount(stage)
        stage = Usd.Stage.Open(stage.Flatten())
        profile['cameras']['inspection'].update(type='d435', resolution=None, fov=None)
        manager = self.manager(profile)
        for _ in range(2):
            manager.create_fixed_mounts(stage.GetDefaultPrim())
            manager.mount(stage)
            self.assert_optics(manager, stage, 'inspection', (1280, 720), (69., 42.), (.0001, 10.))

    def test_unknown_fields_and_invalid_values_are_rejected(self):
        invalid = [
            {'cam_head': {'enabled': True}},
            {'exposure': {'auto': True}},
            {'exposure': {'auto_exposure_enabled': True}},
            {'cameras': {'cam_head': {'resolution_px': [640, 480]}}},
            {'cameras': {'cam_head': {'horizontal_fov': 80}}},
            {'cameras': {'cam_head': {'horizontal_fov_deg': 80}}},
            {'cameras': {'cam_head': {'resolution': 'model_default'}}},
            {'cameras': {'cam_head': {'type': None}}},
            {'cameras': {'cam_head': {'type': 'unregistered_sensor'}}},
        ]
        for profile in invalid:
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                self.manager(profile)

    def test_model_parameters_require_the_current_format(self):
        parameters = self.profile.with_name('camera_parameters.yaml')
        config = {'model_templates': parameters.name, 'cameras': {'inspection': {'type': 'custom'}}}
        for fields in ({'resolution': [640, 480], 'horizontal_fov': 80, 'clipping_range': [.005, 10]},
                       {'resolution': [640, 480], 'fov': [80, 60]}):
            parameters.write_text(yaml.safe_dump({'custom': fields}))
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.manager(config)
        parameters.write_text(yaml.safe_dump({'custom': {
            'resolution': [640, 480], 'fov': [80, 60], 'clipping_range': [.005, 10]}}))
        self.assertEqual(self.manager(config).models, {'inspection': 'custom'})
        config['model_templates'] = 'models.yaml'
        with self.assertRaises(FileNotFoundError):
            self.manager(config)

    def test_camera_lookup_requires_a_mount_relationship(self):
        manager = self.manager({'cameras': {'inspection': {'type': 'd405'}}})
        stage, _ = self.world()
        UsdGeom.Camera.Define(stage, '/World/inspection')
        with self.assertRaisesRegex(ValueError, 'Supply an optical frame'):
            manager.get_camera(stage, 'inspection')


if __name__ == '__main__':
    unittest.main()
