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
from tasks.definitions import balance_scale, set_timer_dial
from tasks.registry import load_task
from test.layouts.bank import seeds_for

LAYOUTS = {
    "balance_scale": (balance_scale, (5, 10, 20, 50), (5, 10, 20, 50), (40, 79, 107, 120)),
    "set_timer_dial": (set_timer_dial, (30, 60, 120), (-18, 18)),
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
        for name, (module, *options) in LAYOUTS.items():
            with self.subTest(name=name):
                task = load_task(name)
                cfg = task.config
                seeds = seeds_for(name)
                self.assertEqual(len({module.placement(s) for s in seeds}), len(seeds))
                counts = Counter(module.layout(s) for s in seeds)
                self.assertEqual(set(counts), set(product(*options)))
                if name == "balance_scale":
                    self.assertEqual(set(counts.values()), {1})
                    # Swapping the two weights leaves the moment about the pivot unchanged.
                    self.assertEqual({front + rear for front, rear, _ in counts},
                                     {10, 15, 20, 25, 30, 40, 55, 60, 70, 100})
                    self.assertEqual(len({task.instruction_for(s) for s in seeds}), 1)
                elif name == "set_timer_dial":
                    combos = Counter((*module.layout(s), module.target_min(s)) for s in seeds)
                    for span, start in counts:
                        for mark in (1, 2, 4, 5):
                            self.assertGreaterEqual(combos[span, start, span*mark//6], 2)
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

    def scale(self):
        task = self.rig("balance_scale")
        task.weights_g = {"Weight": 20, "RearWeight": 10}
        task.seats = {"Weight": np.array([-.125, -.017, .0102]),
                      "RearWeight": np.array([-.125, .017, .0102])}
        self.tilt_scale(0.)
        for name, grams in task.weights_g.items():
            self.forces[name] = contact(support=[[0, 0, .00981*grams]])
        return task

    def tilt_scale(self, angle):
        self.relative["Beam"] = pose(pitch=angle)
        for name, seat in self.task.seats.items():
            self.relative[name] = self.relative["Beam"] @ pose(*(seat*1000))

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

    def test_scale_cannot_be_balanced_by_removing_or_steadying_either_weight(self):
        task = self.scale()
        self.forces["Poise"] = contact(touch=True)
        metrics = self.advance().metrics
        self.assertEqual((metrics["weight_g"], metrics["rear_weight_g"], metrics["total_g"]), (20, 10, 30))
        self.forces["Poise"] = contact()
        # Each weight can sleep independently once its support has been observed.
        for name in task.weights_g:
            self.forces[name] = contact(support=[[0, 0, 0]])
        self.assertTrue(self.advance(210).success)
        for name, key in (("Weight", "weight_supported"), ("RearWeight", "rear_weight_supported")):
            seat = self.relative[name]
            support = [[0, 0, .00981*task.weights_g[name]]]
            for misplaced in (pose(x=3), pose(z=.3), pose(roll=5)):
                with self.subTest(weight=name, offset=misplaced):
                    self.relative[name] = seat @ misplaced
                    self.assertFalse(self.advance().metrics[key])
                    self.relative[name] = seat
                    self.assertFalse(self.advance(210).success)
                    self.forces[name] = contact(touch=True, support=support)
                    self.assertFalse(self.advance(210).success)
                    self.forces[name] = contact(support=[[0, 0, .02]])
                    self.assertFalse(self.advance(210).success)
                    self.forces[name] = contact(support=support)
                    self.assertTrue(self.advance(210).success)
                    self.forces[name] = contact(support=[[0, 0, 0]])
        task.reset(task.sim)
        metrics = self.advance().metrics
        self.assertFalse(metrics["weight_supported"])
        self.assertFalse(metrics["rear_weight_supported"])

    def test_timer_reading_depends_on_the_scale_and_the_actual_knob_angle(self):
        task = self.rig("set_timer_dial")
        task.range_min, task.target_min = 30, 20
        self.forces["Knob"] = contact(touch=True)
        self.advance()
        self.forces["Knob"] = contact()
        for span, mark in product((30, 60, 120), (1, 2, 4, 5)):
            task.range_min, task.target_min = span, span*mark//6
            angle = 36*(mark-3)
            self.relative["Knob"] = pose(pitch=angle+3.)
            self.assertFalse(self.advance(140).success)
            self.relative["Knob"] = pose(pitch=angle)
            result = self.advance(140)
            self.assertTrue(result.success)
            self.assertAlmostEqual(result.metrics["reading_min"], task.target_min)


class InstrumentGeometryTests(unittest.TestCase):
    def setUp(self):
        try:
            import pxr.Usd  # noqa: F401 - probe the optional USD bindings
        except ImportError:
            self.skipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_plunger_contact_faces_match_the_visible_thumb(self):
        from pxr import Usd, UsdGeom, UsdPhysics
        from scipy.spatial import ConvexHull

        task = load_task("set_dosing_volume")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        slider = task.device.GetChild("Plunger")
        collision = slider.GetChild("Collision")
        visible = UsdGeom.Mesh(slider.GetChild("Visuals").GetChild("Thumb"))
        points = np.asarray(visible.GetPointsAttr().Get()) * 1000
        surfaces = ConvexHull(points).equations
        core = np.asarray(UsdGeom.Mesh(collision.GetChild("Thumb")).GetPointsAttr().Get()) * 1000
        corners = np.array(list(product((-1., 1.), repeat=3)))
        for sign, name in ((1, "PushA"), (-1, "PushB")):
            pad = UsdGeom.Cube(collision.GetChild(name))
            self.assertTrue(pad.GetPrim().HasAPI(UsdPhysics.CollisionAPI))
            transform = np.asarray(pad.GetLocalTransformation()).T
            vertices = corners * (pad.GetSizeAttr().Get() / 2)
            verts = (vertices @ transform[:3, :3].T + transform[:3, 3]) * 1000
            self.assertLess((verts @ surfaces[:, :3].T + surfaces[:, 3]).max(), .001)
            face = sign * verts[:, 0]
            self.assertAlmostEqual(face.max(), 11., delta=.001)
            self.assertAlmostEqual(face.min(), (sign * core[:, 0]).max(), delta=.001)

    def test_every_stage_has_the_intended_joint_frames_and_layout(self):
        from pxr import Usd, UsdGeom, UsdPhysics

        for name, (module, *_) in LAYOUTS.items():
            task = load_task(name)
            for seed in seeds_for(name):
                with self.subTest(name=name, seed=seed):
                    stage = Usd.Stage.CreateInMemory()
                    task.setup(stage, seed=seed)
                    *answers, start = module.layout(seed)
                    self.assertEqual(task.instruction, task.instruction_for(seed))
                    self.assertNotIn("{", task.instruction)
                    frame = task.device.GetChild("Frame")
                    for k in task.links:
                        self.assertTrue(task.device.GetChild(k).HasAPI(UsdPhysics.RigidBodyAPI))
                    if name == "balance_scale":
                        weights = ("Weight", "RearWeight")
                        for key, variant, grams in zip(weights, ("weight", "rear_weight"), answers, strict=True):
                            item = task.device.GetChild(key)
                            self.assertEqual(task.device.GetVariantSet(variant).GetVariantSelection(), f"{grams}g")
                            self.assertTrue(item.GetPrimAtPath("Visuals/Stamp"))
                            mass = UsdPhysics.MassAPI(item)
                            self.assertAlmostEqual(1000*mass.GetMassAttr().Get(), grams, places=4)
                            transform = UsdGeom.Xformable(item).GetLocalTransformation()
                            centre = transform.Transform(mass.GetCenterOfMassAttr().Get())
                            np.testing.assert_allclose(centre[:2], task.seats[key][:2], atol=1e-6)
                        # Both weights rest freely on the pan.
                        for child in task.device.GetChildren():
                            if child.IsA(UsdPhysics.Joint):
                                joint = UsdPhysics.Joint(child)
                                for rel in (joint.GetBody0Rel(), joint.GetBody1Rel()):
                                    for key in weights:
                                        self.assertNotIn(task.device.GetChild(key).GetPath(), rel.GetTargets())
                    elif name == "set_timer_dial":
                        self.assertEqual(frame.GetVariantSet("range").GetVariantSelection(), str(answers[0]))
                        self.assertEqual(task.device.GetChild("Knob").GetAttribute("xformOp:rotateXYZ").Get()[1], start)
                        self.assertIn(f" {module.target_min(seed)} minutes", task.instruction)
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
                        self.assertAlmostEqual(pivot[0]*1000, start, places=4)
                        np.testing.assert_allclose(start+1000*np.array([lo, hi]), (31, 148), atol=.0001)

    def test_both_weight_seats_lie_on_the_bare_pan(self):
        from pxr import Usd, UsdGeom
        import trimesh

        task = load_task("balance_scale")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        beam = task.device.GetChild("Beam")
        seats = np.stack(list(task.seats.values()))
        cache = UsdGeom.XformCache()
        for group, support in (("Visuals", "Pan"), ("Collision", "PanFloor")):
            parts = {}
            for prim in Usd.PrimRange(beam.GetChild(group)):
                if prim.IsA(UsdGeom.Mesh):
                    transform = cache.ComputeRelativeTransform(prim, beam)[0]
                    parts[prim.GetName()] = self.surface(prim).apply_transform(np.asarray(transform).T)
            # The metal surface itself must support each weight. Also cast against
            # the whole beam so an extra layer above that surface fails the test.
            for mesh in (parts[support], trimesh.util.concatenate(list(parts.values()))):
                hits, indices, _ = mesh.ray.intersects_location(
                    seats + [0, 0, .05], [[0, 0, -1]] * len(seats), multiple_hits=False)
                np.testing.assert_allclose(hits[np.argsort(indices)], seats, atol=1e-7)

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
        load_x = device.GetChild("Weight").GetAttribute("xformOp:translate").Get()[0]*1000
        rear_x = device.GetChild("RearWeight").GetAttribute("xformOp:translate").Get()[0]*1000
        self.assertAlmostEqual(rear_x, load_x)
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
            front, rear, start = balance_scale.layout(seed)
            with self.subTest(seed=seed):
                self.assertLessEqual(centres[0], start)
                self.assertLessEqual(start, centres[-1])
                # Two 2 g divisions leave a visible initial imbalance.
                reading = -(poise_mass * start + arm_moment) / load_x
                self.assertGreaterEqual(abs(reading-(front+rear)), 4.)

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
            if name == "balance_scale":
                paths.extend(sorted((root.parent / "calibration_weight").glob("*/object.usda")))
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
                        if path.parent.parent.name == "calibration_weight":
                            # The contact model must follow the foot and fit
                            # inside the recessed neck at every nominal mass.
                            hulls = []
                            for shape in link.GetChild("Collision").GetChildren():
                                pose = np.asarray(UsdGeom.Mesh(shape).GetLocalTransformation()).T
                                hulls.append(self.surface(shape).apply_transform(pose))
                            contact = trimesh.boolean.union(hulls, engine="manifold")
                            np.testing.assert_allclose(contact.bounds, merged.bounds, atol=1e-7)
                            self.assertGreater(contact.volume, .98 * merged.volume)
                            outside = trimesh.boolean.difference([contact, merged], engine="manifold")
                            self.assertLess(abs(outside.volume), 1e-5 * merged.volume)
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
