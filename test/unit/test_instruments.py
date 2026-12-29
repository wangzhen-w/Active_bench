"""Counterbalanced readings, released-state scoring and instrument asset integrity."""

from collections import Counter
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation
import torch

from tasks.core.contact_sensors import ContactState
from tasks.definitions import balance_scale
from tasks.registry import load_task
from test.layouts.bank import seeds_for

LAYOUTS = ("balance_scale",)


def pose(x=0, y=0, z=0, *, pitch=0, yaw=0, roll=0):
    matrix = np.eye(4)
    matrix[:3, :3] = Rotation.from_euler("xyz", [roll, pitch, yaw], degrees=True).as_matrix()
    matrix[:3, 3] = np.array((x, y, z))*.001
    return matrix


def contact(*, touch=False, pinch=False, support=()):
    return ContactState(np.asarray(support), touch or pinch, pinch, not (touch or pinch))


class InstrumentTests(unittest.TestCase):

    def rig(self, name):
        task = load_task(name)
        self.base = pose(-123, 72, 765, yaw=42)
        self.relative = {k: pose() for k in task.links}
        self.forces = {k: contact() for k in task.links}
        objects = {}
        for k in task.links:
            velocity = SimpleNamespace(root_lin_vel_w=torch.zeros(1, 3), root_ang_vel_w=torch.zeros(1, 3))
            objects[f"/World/{task.config.device}/{k}"] = SimpleNamespace(name=k, data=velocity)
        sim = SimpleNamespace(physics_steps=0, settings=SimpleNamespace(dt=.004, decimation=1),
                              scene=SimpleNamespace(rigid_objects=objects))
        self.enterContext(patch("tasks.core.instrument_task.body_pose", side_effect=lambda b: self.base @ self.relative[b.name]))

        def view(_, path, *supports):
            return SimpleNamespace(read=lambda threshold: self.forces[path.split("/")[-1]])

        self.enterContext(patch("tasks.core.instrument_task.Contacts", side_effect=view))
        task.reset(sim)
        self.task = task
        return task

    def advance(self, steps=1):
        for _ in range(steps):
            self.task.sim.physics_steps += 1
            result = self.task.evaluate()
        return result

    def scale(self):
        task = self.rig("balance_scale")
        task.mass_g = 42.
        task.seat = np.array([-.125, 0., .0102])
        self.tilt_scale(0.)
        self.forces["Tin"] = contact(support=[[0, 0, .00981*task.mass_g]])
        return task

    def tilt_scale(self, angle):
        self.relative["Beam"] = pose(pitch=angle)
        self.relative["Tin"] = self.relative["Beam"] @ pose(*(self.task.seat*1000))

    def test_tin_must_remain_seated_and_supported_after_release(self):
        self.scale()
        self.forces["Poise"] = contact(touch=True)
        self.advance()
        self.forces["Poise"] = contact()
        self.forces["Tin"] = contact(support=[[0, 0, 0.]])
        self.assertTrue(self.advance(210).success)
        self.relative["Tin"] = self.relative["Tin"] @ pose(z=1.)
        self.assertFalse(self.advance().metrics["tin_supported"])
        self.tilt_scale(0.)
        self.assertFalse(self.advance(210).success)
        self.forces["Tin"] = contact(touch=True, support=[[0, 0, .42]])
        self.assertFalse(self.advance(210).success)
        self.forces["Tin"] = contact(support=[[0, 0, -.42]])
        self.assertFalse(self.advance(210).success)
        self.forces["Tin"] = contact(support=[[0, 0, .42]])
        self.assertTrue(self.advance(210).success)
        self.relative["Tin"] = self.relative["Tin"] @ pose(x=4.)
        self.assertFalse(self.advance().success)

    def test_scale_needs_poise_contact_release_and_uninterrupted_rest(self):
        task = self.scale()
        self.assertFalse(self.advance(210).success)
        self.forces["Poise"] = contact(touch=True)
        self.assertTrue(self.advance().metrics["operated"])
        self.forces["Poise"] = contact()
        self.forces["Beam"] = contact(touch=True)
        self.assertFalse(self.advance(210).success)
        self.forces["Beam"] = contact()
        self.tilt_scale(-.8)
        self.assertFalse(self.advance().success)
        self.tilt_scale(.2)
        self.assertFalse(self.advance(150).success)
        task.bodies["Beam"].data.root_ang_vel_w[0, 1] = .08
        self.assertEqual(self.advance().metrics["stable_seconds"], 0.)
        task.bodies["Beam"].data.root_ang_vel_w.zero_()
        self.assertFalse(self.advance(180).success)
        self.assertTrue(self.advance(10).success)
        self.relative["Frame"] = pose(yaw=5)
        self.assertEqual(self.advance().failure, "instrument_moved")
        self.relative["Frame"] = pose()
        self.assertFalse(self.advance(210).success)
        self.assertEqual(self.advance().failure, "instrument_moved")


class InstrumentGeometryTests(unittest.TestCase):
    def setUp(self):
        try:
            import pxr.Usd  # noqa: F401 - probe the optional USD bindings
        except ImportError:
            self.skipTest("Run via bash scripts/usd_python.sh for USD checks")


    def test_engraved_rule_matches_the_gravity_moment_of_the_assembly(self):
        from pxr import Usd, UsdPhysics

        task = load_task("balance_scale")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        device = task.device
        arm = UsdPhysics.MassAPI(device.GetChild("Beam"))
        poise = UsdPhysics.MassAPI(device.GetChild("Poise"))
        arm_moment = arm.GetMassAttr().Get()*arm.GetCenterOfMassAttr().Get()[0]*1e6
        poise_mass = poise.GetMassAttr().Get()*1000.
        load_x = device.GetChild("Tin").GetAttribute("xformOp:translate").Get()[0]*1000
        visuals = device.GetChild("Beam").GetChild("Visuals")
        marks = self.surface(visuals.GetChild("Graduations"))
        pan = self.surface(visuals.GetChild("Pan"))
        self.assertGreater(pan.extents[0], .12)
        self.assertGreater(pan.extents[2], .01)
        vertices = marks.vertices * 1000
        along = np.r_[0., np.sin(np.radians(35)), np.cos(np.radians(35))]
        top = vertices[vertices @ along > (vertices @ along).max() - .01]
        # All 51 tick centres, independent of the font contours below them.
        centres = np.unique(top[:, 0].round(3)).reshape(-1, 2).mean(axis=1)
        actual = -(poise_mass * centres + arm_moment) / load_x
        np.testing.assert_allclose(actual, np.arange(0, 101, 2), atol=.002)
        for seed in seeds_for("balance_scale"):
            fill, start = balance_scale.layout(seed)
            task.setup(Usd.Stage.CreateInMemory(), seed=seed)
            with self.subTest(seed=seed):
                self.assertLessEqual(centres[0], start)
                self.assertLessEqual(start, centres[-1])
                # Two 2 g divisions leave a visible initial imbalance.
                reading = -(poise_mass * start + arm_moment) / load_x
                self.assertGreaterEqual(abs(reading-task.mass_g), 4.)

    @staticmethod
    def surface(part):
        from pxr import UsdGeom
        import trimesh

        mesh = UsdGeom.Mesh(part)
        faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        return trimesh.Trimesh(np.asarray(mesh.GetPointsAttr().Get(), float), faces, process=False)

    def test_mechanical_clearance_at_limits(self):
        """The joint solver filters linked bodies, so test the actual meshes independently."""
        from pxr import Usd, UsdPhysics
        import trimesh

        for name in LAYOUTS:
            task = load_task(name)
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seeds_for(name)[0])
            shapes = {}
            for item in task.device.GetChildren():
                if item.HasAPI(UsdPhysics.RigidBodyAPI):
                    parts = [self.surface(p) for p in item.GetChild("Visuals").GetChildren()]
                    shapes[item.GetPath()] = trimesh.util.concatenate(parts).apply_scale(1000.)
            for item in task.device.GetChildren():
                if item.IsA(UsdPhysics.PrismaticJoint):
                    joint = UsdPhysics.PrismaticJoint(item)
                    linear = True
                elif item.IsA(UsdPhysics.RevoluteJoint):
                    joint = UsdPhysics.RevoluteJoint(item)
                    linear = False
                else:
                    continue
                parent, = joint.GetBody0Rel().GetTargets()
                child, = joint.GetBody1Rel().GetTargets()
                axis = joint.GetAxisAttr().Get()
                start = 1000*np.asarray(joint.GetLocalPos0Attr().Get())
                for value in (joint.GetLowerLimitAttr().Get(), joint.GetUpperLimitAttr().Get()):
                    with self.subTest(name=name, joint=item.GetName(), limit=value):
                        transform = np.eye(4)
                        transform[:3, 3] = start
                        if linear:
                            transform["XYZ".index(axis), 3] += 1000*value
                        else:
                            transform[:3, :3] = Rotation.from_euler(axis, value, degrees=True).as_matrix()
                        moved = shapes[child].copy().apply_transform(transform)
                        interference = trimesh.boolean.intersection([shapes[parent], moved], engine="manifold")
                        self.assertLess(abs(interference.volume), .01)  # cubic mm

    def test_actual_mass_distribution_and_contact_materials(self):
        from pxr import Usd, UsdGeom, UsdPhysics, UsdShade
        import trimesh
        import yaml

        for name in LAYOUTS:
            task = load_task(name)
            root = task.config.objects[task.config.device].entry.parent
            paths = sorted(root.glob("*/object.usda"))
            for path in paths:
                stage = Usd.Stage.Open(str(path))
                link = stage.GetDefaultPrim()
                info = yaml.safe_load((path.parent / "properties.yaml").read_text())
                variants = link.GetVariantSets().GetNames()
                cases = [None] if not variants else link.GetVariantSet(variants[0]).GetVariantNames()
                for option in cases:
                    if option is not None:
                        link.GetVariantSet(variants[0]).SetVariantSelection(option)
                    with self.subTest(asset=path.parent.name, option=option):
                        pieces = []
                        for part in link.GetChild("Visuals").GetChildren():
                            shape = self.surface(part)
                            self.assertTrue(shape.is_volume, part.GetPath())
                            mat = UsdShade.MaterialBindingAPI(part).ComputeBoundMaterial()[0]
                            shape.density = info["materials"][mat.GetPrim().GetName()]["density_kg_m3"]
                            pieces.append(shape)
                        # Test every marking variant. Text must not intersect
                        # the bezel or add a second layer of mass to an inlay.
                        merged = trimesh.boolean.union(pieces, engine="manifold")
                        np.testing.assert_allclose(merged.volume, sum(p.volume for p in pieces), rtol=1e-6)
                        mass = UsdPhysics.MassAPI(link)
                        total = sum(p.mass for p in pieces)
                        com = sum(p.mass*p.center_mass for p in pieces)/total
                        np.testing.assert_allclose(total, mass.GetMassAttr().Get(), rtol=1e-6)
                        np.testing.assert_allclose(com, mass.GetCenterOfMassAttr().Get(), atol=5e-8)
                        origin = np.eye(4)
                        origin[:3, 3] = com
                        tensor = sum(p.moment_inertia_frame(origin) for p in pieces)
                        q = mass.GetPrincipalAxesAttr().Get()
                        rot = Rotation.from_quat([*q.GetImaginary(), q.GetReal()]).as_matrix()
                        engine = rot @ np.diag(mass.GetDiagonalInertiaAttr().Get()) @ rot.T
                        np.testing.assert_allclose(tensor, engine, atol=tensor.max()*2e-6)
                shapes = link.GetChild("Collision").GetChildren()
                self.assertGreater(len(shapes), 0)
                for shape in shapes:
                    self.assertTrue(shape.HasAPI(UsdPhysics.CollisionAPI))
                    mat = UsdShade.MaterialBindingAPI(shape).ComputeBoundMaterial("physics")[0]
                    contact_api = UsdPhysics.MaterialAPI(mat.GetPrim())
                    self.assertGreater(contact_api.GetDynamicFrictionAttr().Get(), 0)
                    self.assertGreaterEqual(contact_api.GetStaticFrictionAttr().Get(),
                                            contact_api.GetDynamicFrictionAttr().Get())
                for part in stage.Traverse():
                    texture = part.GetAttribute("inputs:file")
                    if texture:
                        self.assertTrue(texture.Get().resolvedPath, texture.GetPath())
