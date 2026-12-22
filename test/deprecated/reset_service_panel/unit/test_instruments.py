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
from tasks.registry import load_task
from tasks.definitions import balance_scale, reset_service_panel, set_timer_dial
from test.layouts.bank import seeds_for

LAYOUTS = {
    "balance_scale": (balance_scale.layout, (18, 57, 96), (28, 104)),
    "set_timer_dial": (set_timer_dial.layout, (30, 60, 120), (-6, 63)),
    "reset_service_panel": (reset_service_panel.layout, (1, 2, 3), (-14, 14)),
}


def pose(x=0, y=0, z=0, *, pitch=0, yaw=0, roll=0):
    matrix = np.eye(4)
    matrix[:3, :3] = Rotation.from_euler("xyz", [roll, pitch, yaw], degrees=True).as_matrix()
    matrix[:3, 3] = np.array((x, y, z))*.001
    return matrix


def contact(*, touch=False, pinch=False, support=()):
    return ContactState(np.asarray(support), touch or pinch, pinch, not (touch or pinch))


class InstrumentTests(unittest.TestCase):
    def test_same_initial_control_positions_cover_every_answer(self):
        for name, (layout, answers, starts) in LAYOUTS.items():
            with self.subTest(name=name):
                cfg = load_task(name).config
                self.assertEqual(Counter(layout(s) for s in seeds_for(name)), Counter(product(answers, starts)))
                with self.assertRaisesRegex(ValueError, "single"):
                    type(cfg).model_validate(cfg.model_dump() | {"objects": {"Unrelated": cfg.objects[cfg.device]}})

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

    def test_scale_needs_poise_contact_release_and_uninterrupted_rest(self):
        task = self.rig("balance_scale")
        task.charge_g = 18
        self.assertFalse(self.advance(210).success)
        self.forces["Poise"] = contact(touch=True)
        self.assertTrue(self.advance().metrics["operated"])
        self.forces["Poise"] = contact()
        self.forces["Beam"] = contact(touch=True)
        self.assertFalse(self.advance(210).success)
        self.forces["Beam"] = contact()
        self.relative["Beam"] = pose(pitch=-.8)
        self.assertFalse(self.advance().success)
        self.relative["Beam"] = pose(pitch=.2)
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

    def test_timer_reading_depends_on_the_scale_and_the_actual_knob_angle(self):
        task = self.rig("set_timer_dial")
        task.range_min = 30
        self.forces["Knob"] = contact(touch=True)
        self.advance()
        self.forces["Knob"] = contact()
        for span, angle in ((30, 36), (60, -36), (120, -72)):
            task.range_min = span
            self.relative["Knob"] = pose(pitch=angle+3.)
            self.assertFalse(self.advance(140).success)
            self.relative["Knob"] = pose(pitch=angle)
            result = self.advance(140)
            self.assertTrue(result.success)
            self.assertAlmostEqual(result.metrics["reading_min"], 20.)

    def test_key_hold_is_continuous_and_must_be_released(self):
        task = self.rig("reset_service_panel")
        task.channel, task._rest = 2, .07
        for k in reset_service_panel.KEYS:
            self.relative[k] = pose(z=70)
        self.relative["Key2"] = pose(z=67)
        self.assertFalse(self.advance(150).metrics["operated"])
        self.forces["Key2"] = contact(touch=True)
        for _ in range(3):
            self.relative["Key2"] = pose(z=67)
            self.assertFalse(self.advance(80).success)
            self.relative["Key2"] = pose(z=70)
            self.forces["Key2"] = contact()
            self.assertFalse(self.advance(100).success)
            self.forces["Key2"] = contact(touch=True)
        self.relative["Key2"] = pose(z=67)
        self.assertFalse(self.advance(150).success)
        self.forces["Key2"] = contact()
        self.assertFalse(self.advance(100).success)  # Still physically depressed.
        self.relative["Key2"] = pose(z=70)
        self.assertTrue(self.advance(100).success)

    def test_wrong_or_simultaneous_channel_is_irreversible(self):
        task = self.rig("reset_service_panel")
        task.channel, task._rest = 1, .07
        self.relative.update(Key1=pose(z=67), Key2=pose(z=70), Key3=pose(z=67))
        self.forces["Key1"] = contact(touch=True)
        self.assertEqual(self.advance().failure, "wrong_channel")
        self.relative["Key3"] = pose(z=70)
        self.advance(150)
        self.forces["Key1"] = contact()
        self.relative["Key1"] = pose(z=70)
        result = self.advance(110)
        self.assertFalse(result.success)
        self.assertEqual(result.failure, "wrong_channel")


class InstrumentGeometryTests(unittest.TestCase):
    def setUp(self):
        try:
            import pxr.Usd  # noqa: F401 - probe the optional USD bindings
        except ImportError:
            self.skipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_every_stage_has_the_intended_joint_frames_and_layout(self):
        from pxr import Usd, UsdGeom, UsdPhysics

        for name, (layout, _, _) in LAYOUTS.items():
            task = load_task(name)
            for seed in seeds_for(name):
                with self.subTest(name=name, seed=seed):
                    stage = Usd.Stage.CreateInMemory()
                    task.setup(stage, seed=seed)
                    answer, start = layout(seed)
                    self.assertEqual(task.instruction, task.config.instruction)
                    frame = task.device.GetChild("Frame")
                    for k in task.links:
                        self.assertTrue(task.device.GetChild(k).HasAPI(UsdPhysics.RigidBodyAPI))
                    if name == "balance_scale":
                        weight = UsdPhysics.MassAPI(task.device.GetChild("Load"))
                        self.assertAlmostEqual(1000*weight.GetMassAttr().Get(), answer, places=4)
                    elif name == "set_timer_dial":
                        self.assertEqual(frame.GetVariantSet("range").GetVariantSelection(), str(answer))
                        self.assertEqual(task.device.GetChild("Knob").GetAttribute("xformOp:rotateXYZ").Get()[1], start)
                    else:
                        self.assertEqual(frame.GetVariantSet("channel").GetVariantSelection(), str(answer))
                        yaw = task.config.objects["Console"].yaw
                        self.assertEqual(task.device.GetAttribute("xformOp:rotateXYZ").Get()[2], yaw+start)
                    for item in task.device.GetChildren():
                        if not item.IsA(UsdPhysics.PrismaticJoint):
                            continue
                        joint = UsdPhysics.PrismaticJoint(item)
                        parent, = joint.GetBody0Rel().GetTargets()
                        child, = joint.GetBody1Rel().GetTargets()
                        a = UsdGeom.Xformable(stage.GetPrimAtPath(parent)).GetLocalTransformation()
                        b = UsdGeom.Xformable(stage.GetPrimAtPath(child)).GetLocalTransformation()
                        pivot = a.Transform(joint.GetLocalPos0Attr().Get())
                        np.testing.assert_allclose(pivot, b.ExtractTranslation(), atol=2e-8)
                        lo, hi = joint.GetLowerLimitAttr().Get(), joint.GetUpperLimitAttr().Get()
                        if name == "reset_service_panel":
                            np.testing.assert_allclose([lo, hi], [-.0043, 0.], atol=1e-7)
                        else:
                            self.assertAlmostEqual(pivot[0]*1000, start, places=4)
                            extent = (26, 105)
                            np.testing.assert_allclose(start+1000*np.array([lo, hi]), extent, atol=.0001)

    @staticmethod
    def surface(part):
        import trimesh
        from pxr import UsdGeom

        mesh = UsdGeom.Mesh(part)
        faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        return trimesh.Trimesh(np.asarray(mesh.GetPointsAttr().Get(), float), faces, process=False)

    def test_mechanical_clearance_at_limits(self):
        """The joint solver filters linked bodies, so test the actual meshes independently."""
        import trimesh
        from pxr import Usd, UsdPhysics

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
        import trimesh
        import yaml
        from pxr import Usd, UsdPhysics, UsdShade

        for name in LAYOUTS:
            task = load_task(name)
            root = next(iter(task.config.objects.values())).entry.parent
            for path in sorted(root.glob("*/object.usda")):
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
