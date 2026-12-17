"""Offline checks of camera-arm riser fitting, mounting planes and planning geometry."""

import unittest

import numpy as np

from env.paths import ASSETS
from env.robot.robot import RobotAssembly, _create_pedestal, _support_height
from env.scene.composition import load_room


class PedestalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from pxr import Usd  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Run via bash scripts/usd_python.sh for USD checks")

    def check_fit(self, world, arm, xy, width, bottom, top):
        from pxr import Usd, UsdGeom, UsdPhysics, UsdShade
        from env.motion.planning.robot_model import collision_meshes, collision_prims

        target, = arm.GetRelationship("activeBench:pedestal").GetTargets()
        proxy = world.GetStage().GetPrimAtPath(target)
        pedestal = world.GetChild("RobotPedestals").GetChild(arm.GetName())
        self.assertEqual(list(collision_prims(pedestal)), [proxy])
        self.assertTrue(proxy.IsA(UsdGeom.Cube))
        self.assertEqual(UsdGeom.Imageable(proxy).ComputeVisibility(), "invisible")
        self.assertFalse(pedestal.HasAPI(UsdPhysics.RigidBodyAPI))
        self.assertFalse(proxy.HasAPI(UsdPhysics.RigidBodyAPI))
        # Check the same geometry and transform used to build the planning obstacle.
        box, = collision_meshes(proxy)
        cache = UsdGeom.XformCache()
        xform = cache.ComputeRelativeTransform(proxy, world)[0]
        box.apply_transform(np.asarray(xform).T)
        centre = [*xy, (bottom + top) / 2]
        size = [width, width, top - bottom]
        np.testing.assert_allclose(box.bounds.mean(axis=0), centre, atol=1e-7)
        np.testing.assert_allclose(box.extents, size, atol=1e-7)
        # Inspect actual rendered vertices, including the ends of all fasteners.
        surfaces = {}
        for prim in Usd.PrimRange(pedestal):
            mesh = UsdGeom.Mesh(prim)
            if mesh:
                self.assertNotEqual(mesh.ComputeVisibility(), "invisible")
                matrix = np.asarray(cache.ComputeRelativeTransform(prim, world)[0])
                points = np.asarray(mesh.GetPointsAttr().Get())
                surfaces[prim.GetName()] = points @ matrix[:3, :3] + matrix[3, :3]
        vertices = np.vstack(list(surfaces.values()))
        np.testing.assert_allclose([vertices.min(axis=0), vertices.max(axis=0)], box.bounds, atol=1e-8)
        self.assertAlmostEqual(surfaces["FootPlate"][:, 2].min(), bottom, delta=1e-7)
        self.assertAlmostEqual(surfaces["TopPlate"][:, 2].max(), top, delta=1e-7)
        contact = UsdShade.MaterialBindingAPI(proxy).ComputeBoundMaterial("physics")[0]
        finish = UsdShade.MaterialBindingAPI(pedestal.GetChild("Column")).ComputeBoundMaterial()[0]
        self.assertEqual(contact.GetPath(), finish.GetPath())
        self.assertTrue(contact.GetPrim().HasAPI(UsdPhysics.MaterialAPI))
        library = ASSETS / "material" / "satin_metal" / "material.usda"
        self.assertIn(str(library), [spec.layer.realPath for spec in contact.GetPrim().GetPrimStack()])

    def test_installed_camera_arm(self):
        from pxr import Usd, UsdPhysics

        stage = load_room(Usd.Stage.CreateInMemory())
        world = stage.GetDefaultPrim()
        tables = world.GetVariantSet("table")
        assembly = RobotAssembly()
        # The fixed bases and all mount transforms are independent of the moving joints.
        for spec in assembly.instances.values():
            spec.joint_positions = None
        for name in tables.GetVariantNames():
            with self.subTest(table=name):
                tables.SetVariantSelection(name)
                assembly.create(world)
                arm = world.GetChild("camera_arm")
                self.check_fit(world, arm, (-.45925, 0), .12, .765, 1.015)
                fixed = UsdPhysics.FixedJoint(arm.GetChild("WorldFixedJoint"))
                self.assertEqual(fixed.GetBody1Rel().GetTargets(),
                                 arm.GetRelationship("activeBench:fixedBase").GetTargets())
                self.assertFalse(world.GetChild("left_arm").GetRelationship("activeBench:pedestal"))

    def test_custom_footprint_and_support_limits(self):
        from pxr import Usd, UsdGeom, UsdPhysics

        stage = Usd.Stage.CreateInMemory()
        world = UsdGeom.Xform.Define(stage, "/Rig")
        world.AddRotateZOp().Set(35)
        plane = UsdGeom.Cube.Define(stage, "/Rig/Support")
        plane.CreateSizeAttr(1.)
        plane.AddTranslateOp().Set((0., 0., -.5))
        UsdPhysics.CollisionAPI.Apply(plane.GetPrim())
        arm = UsdGeom.Xform.Define(stage, "/Rig/Inspection").GetPrim()
        base = UsdGeom.Xform.Define(stage, "/Rig/Inspection/Base")
        offset = base.AddTranslateOp()
        base.AddRotateZOp().Set(90)
        arm.CreateRelationship("activeBench:fixedBase").SetTargets([base.GetPath()])
        foot = UsdGeom.Cube.Define(stage, "/Rig/Inspection/Base/Foot")
        foot.CreateSizeAttr(1.)
        foot.AddTranslateOp().Set((.03, .02, .05))
        foot.AddScaleOp().Set((.142, .071, .1))
        # Invisible collision geometry must not enlarge the foot or change its elevation.
        UsdGeom.Cube.Define(stage, "/Rig/Inspection/Base/Guide").CreateVisibilityAttr("invisible")
        world = world.GetPrim()
        offset.Set((0., 0., 0.))
        _create_pedestal(world, arm)
        self.assertFalse(arm.GetRelationship("activeBench:pedestal"))
        offset.Set((.48, 0., .36))
        with self.assertRaisesRegex(ValueError, "one level surface"):
            _create_pedestal(world, arm)
        offset.Set((.21, -.12, .36))
        _create_pedestal(world, arm)
        self.check_fit(world, arm, (.19, -.09), .17, 0., .36)
        self.assertAlmostEqual(_support_height(world, np.array([[.19, -.09]]), 1.), .36, delta=1e-7)
