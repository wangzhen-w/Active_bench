"""Run with a Python environment providing pxr, numpy and PyYAML."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics

from env.robot_manager.camera_assembly import CAMERA_ASSETS, mount_frame
from env.robot_manager import camera_assembly as assembly
from env.robot_manager.robot_manager import ROOT, RobotManager

MASSES = {'d405': .058, 'd435': .075, 'd455': .116, 'gemini_345lg': .223,
          'zed_2': .164, 'zed_mini': .0629, 'logitech_c920': .162}


def read_properties(prim):
    api = UsdPhysics.MassAPI(prim)
    rotation = np.asarray(Gf.Matrix3d(api.GetPrincipalAxesAttr().Get())).T
    return (api.GetMassAttr().Get(), np.asarray(api.GetCenterOfMassAttr().Get()),
            rotation @ np.diag(api.GetDiagonalInertiaAttr().Get()) @ rotation.T)


def second_moment(center):
    return np.dot(center, center) * np.eye(3) - np.outer(center, center)


def independent_sum(parts):
    total = sum(p[0] for p in parts)
    center = sum(m * c for m, c, _ in parts) / total
    origin_inertia = sum(i + m * second_moment(c) for m, c, i in parts)
    return total, center, origin_inertia - total * second_moment(center)


def transformed_particles(properties, relative):
    """Use an equivalent six-point cloud, including the mounts' slight shear."""
    mass, center, inertia = properties
    covariance = (np.trace(inertia) * np.eye(3) / 2 - inertia) / mass
    variances, axes = np.linalg.eigh(covariance)
    offsets = (axes * np.sqrt(3 * variances)).T
    points = np.concatenate([center + offsets, center - offsets])
    points = np.column_stack([points, np.ones(6)]) @ relative
    center = points[:, :3].mean(axis=0)
    inertia = sum(mass / 6 * second_moment(point[:3] - center) for point in points)
    return mass, center, inertia


def make_robot(model='piper', gripper=False):
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
    world = UsdGeom.Xform.Define(stage, '/World').GetPrim()
    stage.SetDefaultPrim(world)
    robot = UsdGeom.Xform.Define(stage, '/World/Arm')
    robot.GetPrim().GetReferences().AddReference(str(ROOT / 'assets' / 'robot' / model / 'robot.usda'))
    variant = robot.GetPrim().GetVariantSet('gripper')
    if variant.GetVariantNames():
        variant.SetVariantSelection('enabled' if gripper else 'disabled')
    # The expected local payload must be independent of world placement.
    robot.ClearXformOpOrder()
    robot.AddTranslateOp().Set((1.2, -.7, 2.3))
    robot.AddRotateXYZOp().Set((23, -37, 51))
    targets = robot.GetPrim().GetRelationship('activeBench:mount:wrist').GetTargets()
    world.CreateRelationship('activeBench:cameraMount:wrist').SetTargets(targets)
    return stage, world, mount_frame(world, 'wrist')


def mounted_expected(frame, unloaded, model, bracket=True):
    link = frame.GetParent()
    stage = frame.GetStage()
    parts = [unloaded]
    body = stage.GetPrimAtPath(frame.GetPath().AppendPath(f'CameraHousings/{model}'))
    asset_stage = Usd.Stage.Open(str(CAMERA_ASSETS / model / f'{model}.usdc'))
    camera = read_properties(asset_stage.GetDefaultPrim())
    inv_link = UsdGeom.Xformable(link).ComputeLocalToWorldTransform(0).GetInverse()
    relative = np.asarray(UsdGeom.Xformable(body).ComputeLocalToWorldTransform(0) * inv_link)
    parts.append(transformed_particles(camera, relative))
    if bracket:
        bracket_root = stage.GetPrimAtPath(frame.GetPath().AppendChild('Bracket'))
        candidates = [p for p in bracket_root.GetChildren()
                      if UsdGeom.Imageable(p).ComputeVisibility() != 'invisible']
        assert len(candidates) == 1
        parts.append(read_properties(candidates[0]))  # Bracket is already authored in link coordinates.
    return independent_sum(parts)


class CameraPayloadTests(unittest.TestCase):
    def assert_properties(self, actual, expected):
        np.testing.assert_allclose(actual[0], expected[0], rtol=3e-7, atol=1e-9)
        np.testing.assert_allclose(actual[1], expected[1], rtol=5e-6, atol=2e-8)
        np.testing.assert_allclose(actual[2], expected[2], rtol=8e-6, atol=2e-9)

    def test_asset_physics_and_provenance(self):
        for model, mass in MASSES.items():
            with self.subTest(model=model):
                stage = Usd.Stage.Open(str(CAMERA_ASSETS / model / f'{model}.usdc'))
                root = stage.GetDefaultPrim()
                self.assertEqual(UsdGeom.GetStageMetersPerUnit(stage), 1)
                self.assertEqual(UsdPhysics.GetStageKilogramsPerUnit(stage), 1)
                self.assertTrue(root.HasAPI(UsdPhysics.MassAPI))
                m, center, inertia = read_properties(root)
                self.assertAlmostEqual(m, mass, places=7)
                diagonal = np.linalg.eigvalsh(inertia)
                self.assertTrue(np.isfinite(center).all())
                self.assertTrue(np.isfinite(inertia).all())
                self.assertGreater(diagonal[0], 0)
                self.assertLessEqual(diagonal[2], diagonal[0] + diagonal[1] + 1e-10)
                metadata = root.GetCustomDataByKey('activeBench:massProperties')
                self.assertEqual(metadata['massStatus'], 'manufacturer_nominal')
                self.assertEqual(metadata['centerOfMassStatus'], 'geometry_estimate_not_measured')
                self.assertEqual(metadata['inertiaStatus'], 'geometry_estimate_not_measured')
                self.assertTrue(metadata['massSource'].startswith('https://'))
                self.assertEqual(len(metadata['geometrySHA256']), 64)
                bounds = np.asarray(metadata['geometryBoundsM']).reshape(2, 3)
                self.assertTrue(np.all(center >= bounds[0]))
                self.assertTrue(np.all(center <= bounds[1]))
                self.assertTrue(all(not p.HasAPI(UsdPhysics.RigidBodyAPI) for p in stage.Traverse()))
                self.assertTrue(all(not p.HasAPI(UsdPhysics.MaterialAPI) for p in stage.Traverse()))
                colliders = [p for p in stage.Traverse() if p.HasAPI(UsdPhysics.CollisionAPI)]
                self.assertTrue(colliders, 'A mounted housing must participate in contacts.')
                self.assertTrue(all(UsdPhysics.CollisionAPI(p).GetCollisionEnabledAttr().Get()
                                    for p in colliders))
                editable = Usd.Stage.Open(str(CAMERA_ASSETS / model / f'{model}.usda'))
                self.assertTrue(editable.GetRootLayer().ExportToString() == stage.GetRootLayer().ExportToString(),
                                f'{model}: regenerate usdc after editing usda')
                np.testing.assert_allclose(inertia, np.asarray(metadata['inertiaTensorKgM2']).reshape(3, 3),
                                           atol=2e-11, rtol=2e-6)

    def test_rotation_translation_and_scale_against_particles(self):
        points = np.array([[0, 0, 0], [.2, -.1, .4], [-.3, .5, .15], [.12, -.09, -.18]])
        masses = np.array([.12, .05, .08, .17])
        def integrate(points):
            center = np.average(points, axis=0, weights=masses)
            inertia = sum(m * second_moment(p - center) for m, p in zip(masses, points))
            return sum(masses), center, inertia
        matrix = Gf.Matrix4d(1).SetScale(Gf.Vec3d(1.1, .8, 1.3))
        matrix *= Gf.Matrix4d(1).SetRotate(Gf.Rotation(Gf.Vec3d(1, 2, 3), 53))
        matrix.SetTranslateOnly(Gf.Vec3d(.6, -.4, .2))
        transformed = np.array([matrix.Transform(Gf.Vec3d(*p)) for p in points])
        self.assert_properties(assembly.transform_mass_properties(integrate(points), matrix), integrate(transformed))

    def test_all_cameras_on_all_mount_types(self):
        for robot, gripper in [('piper', False), ('piper', True), ('x5', True), ('franka_panda', True)]:
            for model in MASSES:
                with self.subTest(robot=robot, gripper=gripper, camera=model):
                    stage, world, frame = make_robot(robot, gripper)
                    unloaded = read_properties(frame.GetParent())
                    assembly.assemble_camera_housings(world, {'wrist': model})
                    self.assert_properties(read_properties(frame.GetParent()), mounted_expected(frame, unloaded, model))

    def test_camera_without_bracket_and_removal(self):
        stage, world, frame = make_robot()
        unloaded = read_properties(frame.GetParent())
        assembly.assemble_camera_housings(world, {'wrist': 'd405'}, brackets=set())
        self.assert_properties(read_properties(frame.GetParent()), mounted_expected(frame, unloaded, 'd405', False))
        self.assertAlmostEqual(read_properties(frame.GetParent())[0] - unloaded[0], .058, places=7)
        assembly.assemble_camera_housings(world, {})
        self.assert_properties(read_properties(frame.GetParent()), unloaded)

    def test_switch_repeat_flatten_and_remove(self):
        stage, world, frame = make_robot('piper', True)
        unloaded = read_properties(frame.GetParent())
        for model in ['d405', 'd405', 'zed_mini']:
            assembly.assemble_camera_housings(world, {'wrist': model})
            self.assert_properties(read_properties(frame.GetParent()), mounted_expected(frame, unloaded, model))
        stage = Usd.Stage.Open(stage.Flatten())
        world = stage.GetDefaultPrim()
        frame = mount_frame(world, 'wrist')
        # Baked camera values can be stale; installation must read the current asset.
        baked_body = stage.GetPrimAtPath(frame.GetPath().AppendPath('CameraHousings/zed_mini'))
        UsdPhysics.MassAPI(baked_body).CreateMassAttr().Set(99)
        for model in ['zed_mini', 'd455', 'd455']:
            assembly.assemble_camera_housings(world, {'wrist': model})
            self.assert_properties(read_properties(frame.GetParent()), mounted_expected(frame, unloaded, model))
        assembly.assemble_camera_housings(world, {})
        self.assert_properties(read_properties(frame.GetParent()), unloaded)
        stage = Usd.Stage.Open(stage.Flatten())
        world = stage.GetDefaultPrim()
        frame = mount_frame(world, 'wrist')
        assembly.assemble_camera_housings(world, {'wrist': 'gemini_345lg'})
        self.assert_properties(read_properties(frame.GetParent()), mounted_expected(frame, unloaded, 'gemini_345lg'))

    def test_multiple_cameras_share_one_link(self):
        stage, world, frame = make_robot()
        unloaded = read_properties(frame.GetParent())
        other = UsdGeom.Xform.Define(stage, frame.GetParent().GetPath().AppendChild('OtherMount')).GetPrim()
        other.CreateAttribute('activeBench:robotModel', Sdf.ValueTypeNames.String).Set('piper')
        world.CreateRelationship('activeBench:cameraMount:other').SetTargets([other.GetPath()])
        assembly.assemble_camera_housings(world, {'wrist': 'd405', 'other': 'zed_mini'}, brackets=set())
        a = mounted_expected(frame, unloaded, 'd405', False)
        # Recover the independent second camera as a payload in the same parent frame.
        b = mounted_expected(other, (0, np.zeros(3), np.zeros((3, 3))), 'zed_mini', False)
        self.assert_properties(read_properties(frame.GetParent()), independent_sum([a, b]))

    def test_missing_properties_fail_before_editing(self):
        with tempfile.TemporaryDirectory() as directory:
            asset = Path(directory) / 'd405'
            asset.mkdir()
            usd = Usd.Stage.CreateNew(str(asset / 'd405.usdc'))
            usd.SetDefaultPrim(UsdGeom.Xform.Define(usd, '/Body').GetPrim())
            usd.GetRootLayer().Save()
            stage, world, frame = make_robot()
            # Retain the real bracket lookup while substituting an incomplete housing asset.
            original = assembly._bracket_spec
            def bracket(*args):
                with patch.object(assembly, 'CAMERA_ASSETS', CAMERA_ASSETS):
                    return original(*args)
            before = stage.GetRootLayer().ExportToString()
            with patch.object(assembly, 'CAMERA_ASSETS', Path(directory)), patch.object(assembly, '_bracket_spec', bracket):
                with self.assertRaisesRegex(ValueError, 'must define mass'):
                    assembly.assemble_camera_housings(world, {'wrist': 'd405'})
            self.assertEqual(before, stage.GetRootLayer().ExportToString())

    def test_default_profile_payloads(self):
        stage = Usd.Stage.CreateInMemory()
        UsdGeom.SetStageMetersPerUnit(stage, 1)
        world = UsdGeom.Xform.Define(stage, '/World').GetPrim()
        stage.SetDefaultPrim(world)
        table = UsdGeom.Cube.Define(stage, '/World/Table')
        table.CreateSizeAttr(1)
        table.AddTranslateOp().Set((0, 0, .3825))
        table.AddScaleOp().Set((2, 2, .765))
        UsdPhysics.CollisionAPI.Apply(table.GetPrim())
        RobotManager().create(world)
        models = {'cam_head': 'gemini_345lg', 'cam_left_wrist': 'd405', 'cam_right_wrist': 'd405'}
        unloaded = {name: read_properties(mount_frame(world, name).GetParent()) for name in models}
        assembly.assemble_camera_housings(world, models)
        for name, model in models.items():
            with self.subTest(channel=name):
                frame = mount_frame(world, name)
                self.assert_properties(read_properties(frame.GetParent()), mounted_expected(frame, unloaded[name], model))


if __name__ == '__main__':
    unittest.main()
