"""Balanced layouts, USD assemblies and scoring boundaries of the stockroom tasks."""

from collections import Counter
from importlib.util import find_spec
from itertools import product
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation
import yaml

from env.paths import ASSETS
from tasks.core.base_task import local_frame
from tasks.core.contact_sensors import ContactState
from tasks.registry import load_task
from tasks.definitions import route_parcel, shelve_tray, stamp_carton

from test.fixtures import Body, pose

TASKS = ("route_parcel", "shelve_tray", "stamp_carton")
USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class LayoutTests(unittest.TestCase):
    def test_cartesian_evaluation_sets(self):
        orientations = (0, 90, 180, 270)
        stamp = load_task("stamp_carton")
        combinations = product(orientations, ("left", "right"), (-13, 13))
        self.assertCountEqual([stamp_carton.layout(s) for s in stamp.config.evaluation_seeds], combinations)
        for module, a, b in (
            (route_parcel, route_parcel.LETTERS, route_parcel.ORDERS),
            (shelve_tray, (0, 1, 2), (-22, 0, 22)),
        ):
            task = load_task(module.__name__.split(".")[-1])
            actual = Counter(module.layout(seed) for seed in task.config.evaluation_seeds)
            self.assertEqual(actual, Counter(product(a, b)))

    def test_require_the_right_parts_and_physical_limits(self):
        for name in TASKS:
            task = load_task(name)
            data = task.config.model_dump()
            next(iter(data["objects"].values()))["asset"] = "wrong_part"
            with self.assertRaisesRegex(ValueError, "Expected objects"):
                task.Config.model_validate(data)
            data = task.config.model_dump()
            data["success"]["lift_mm"] = 0
            with self.assertRaises(ValueError):
                task.Config.model_validate(data)


class Bench:
    """Feed individual physics states to the scorer without simulating an arm."""

    def __init__(self, name, seed=0):
        from pxr import Usd, UsdGeom

        self.stage = Usd.Stage.CreateInMemory()
        self.task = task = load_task(name)
        task.setup(self.stage, seed=seed)
        self.start = {key: np.asarray(UsdGeom.Xformable(prim).GetLocalTransformation()).T
                      for key, prim in task.objects.items()}
        self.bodies = {key: Body(frame) for key, frame in self.start.items()}
        scene = SimpleNamespace(rigid_objects={"/World/"+key: body for key, body in self.bodies.items()})
        self.sim = SimpleNamespace(scene=scene, physics_steps=0, control_dt=.004,
                                   settings=SimpleNamespace(dt=.004, decimation=1))
        module = "tasks.definitions.stamp_carton" if name == "stamp_carton" else "tasks.core.transfer_task"
        with patch(module + ".Contacts", return_value=self):
            task.reset(self.sim)
        if name == "stamp_carton":
            self.item = self.bodies["Stamp"]
            self.goal = self.start["Carton"] @ task._target @ np.linalg.inv(task._die)
        else:
            self.item = self.bodies[task.item]
            frame = {"route_parcel": "_bin", "shelve_tray": "_bay"}[name]
            self.goal = self.start[task.station] @ getattr(task, frame)

    def read(self, threshold_n):
        return self.contact

    def tick(self, *, fingers=0, support=0., repeat=1):
        self.contact = ContactState(np.array([[0., 0., support]]), fingers > 0, fingers == 2, fingers == 0)
        for _ in range(repeat):
            self.sim.physics_steps += 1
            result = self.task.evaluate()
        return result

    def lift(self):
        self.item.set(pose(z=65) @ self.goal)
        return self.tick(fingers=2)


@USD
class ScoringTests(unittest.TestCase):
    def test_every_seed_has_a_consistent_solution_in_the_local_frame(self):
        for name in TASKS:
            for seed in load_task(name).config.evaluation_seeds:
                with self.subTest(task=name, seed=seed):
                    bench = Bench(name, seed)
                    task = bench.task
                    self.assertEqual(task.instruction, task.config.instruction)
                    self.assertFalse(bench.tick().success)
                    self.assertTrue(bench.lift().metrics["lifted"])
                    if name == "stamp_carton":
                        bench.item.set(bench.goal)
                        self.assertFalse(bench.tick(fingers=2, support=1.7, repeat=26).success)
                        bench.item.set(pose(z=30) @ bench.goal)
                        result = bench.tick(fingers=2)
                    else:
                        if name == "shelve_tray":
                            bench.item.set(bench.goal @ pose(x=75, z=8))
                            self.assertTrue(bench.tick(fingers=2).metrics["entered"])
                        bench.item.set(bench.goal)
                        self.assertFalse(bench.tick(fingers=2, support=.55).success)
                        self.assertFalse(bench.tick(support=.55).success)
                        result = bench.tick(repeat=125)
                    self.assertTrue(result.success, result)
                    json.dumps(result.metrics, allow_nan=False)

    def test_support_must_be_upward_and_release_uninterrupted(self):
        bench = Bench("route_parcel")
        bench.item.set(pose(z=60) @ bench.goal)
        self.assertFalse(bench.tick(fingers=1).metrics["lifted"])
        bench.lift()
        bench.item.set(bench.goal)
        self.assertFalse(bench.tick(support=-.35).metrics["supported"])
        self.assertFalse(bench.tick(support=.35, repeat=70).success)
        self.assertFalse(bench.tick(fingers=1, support=.35).metrics["supported"])
        self.assertFalse(bench.tick(repeat=70).success)
        bench.item.data.root_ang_vel_w[0, 2] = .22
        self.assertEqual(bench.tick(support=.35).metrics["stable_seconds"], 0)
        bench.item.data.root_ang_vel_w.zero_()
        self.assertFalse(bench.tick(repeat=125).success)
        self.assertTrue(bench.tick().success)

    def test_wrong_bin_overhang_height_and_upside_down(self):
        parcel = Bench("route_parcel")
        parcel.lift()
        for delta in (pose(x=16), pose(y=-96), pose(y=21), pose(tilt=10), pose(z=2)):
            parcel.item.set(parcel.goal @ delta)
            self.assertFalse(parcel.tick(support=.5).metrics["seated"])
        parcel.item.set(parcel.goal @ pose(yaw=90))
        self.assertTrue(parcel.tick(support=.5).metrics["seated"])

    def test_tray_must_enter_the_vacant_opening_and_seat_fully(self):
        bench = Bench("shelve_tray")
        bench.lift()
        for delta in (pose(x=72, z=47), pose(x=72, y=11), pose(x=72, yaw=180), pose()):
            bench.item.set(bench.goal @ delta)
            self.assertFalse(bench.tick(fingers=2).metrics["entered"])
        bench.item.set(bench.goal @ pose(x=72, z=9))
        self.assertTrue(bench.tick(fingers=2).metrics["entered"])
        for delta in (pose(x=15), pose(z=47), pose(yaw=180), pose(y=13), pose(tilt=9)):
            bench.item.set(bench.goal @ delta)
            self.assertFalse(bench.tick(support=.6).metrics["seated"])

    def test_displacing_a_station_latches_failure(self):
        for name in ("route_parcel", "shelve_tray"):
            bench = Bench(name)
            station = bench.task.station
            bench.bodies[station].set(bench.start[station] @ pose(yaw=50))
            self.assertEqual(bench.tick().failure, "station_moved")
            bench.bodies[station].set(bench.start[station])
            self.assertEqual(bench.tick().failure, "station_moved")

    def test_bad_stamp_is_not_recoverable_and_light_contacts_do_not_print(self):
        for delta in (pose(yaw=90), pose(yaw=180), pose(x=11), pose(tilt=5), pose(z=4)):
            bench = Bench("stamp_carton", 39)
            bench.lift()
            target = bench.start["Carton"] @ bench.task._target
            bench.item.set(target @ delta @ np.linalg.inv(bench.task._die))
            self.assertIsNone(bench.tick(fingers=2, support=.72).failure)
            self.assertEqual(bench.tick(fingers=2, support=1.7).failure, "bad_impression")
            bench.item.set(bench.goal)
            self.assertFalse(bench.tick(fingers=2, support=1.7, repeat=30).success)
            bench.item.set(pose(z=30) @ bench.goal)
            self.assertFalse(bench.tick(fingers=2).success)

    def test_ink_stays_on_carton_at_the_actual_first_contact_not_the_goal(self):
        from pxr import UsdGeom

        bench = Bench("stamp_carton", 39)
        ink = bench.stage.GetPrimAtPath("/World/Carton/Impression")
        bench.lift()
        target = bench.start["Carton"] @ bench.task._target
        bench.item.set(target @ pose(x=4, yaw=90) @ np.linalg.inv(bench.task._die))
        bench.tick(fingers=2, support=.75)
        self.assertEqual(UsdGeom.Imageable(ink).ComputeVisibility(), "invisible")
        self.assertEqual(bench.tick(fingers=2, support=2.).failure, "bad_impression")
        self.assertEqual(UsdGeom.Imageable(ink).ComputeVisibility(), "inherited")
        actual = np.asarray(UsdGeom.Xformable(ink).GetLocalTransformation()).T
        expected = bench.task._target @ pose(x=4, yaw=90)
        np.testing.assert_allclose(actual[:2], expected[:2], atol=1e-7)
        self.assertAlmostEqual(actual[2, 3], .060055, places=7)
        bench.item.set(bench.goal)
        bench.tick(fingers=2, support=1.7)
        np.testing.assert_allclose(np.asarray(UsdGeom.Xformable(ink).GetLocalTransformation()).T, actual)

    def test_multiple_taps_do_not_count_as_one_press(self):
        bench = Bench("stamp_carton")
        bench.lift()
        bench.item.set(bench.goal)
        for _ in range(3):
            self.assertIsNone(bench.tick(fingers=2, support=1.7, repeat=10).failure)
            self.assertIsNone(bench.tick(fingers=2, support=.35).failure)
        self.assertEqual(bench.lift().failure, "short_press")

    def test_small_sustained_gap_ends_an_impression(self):
        for gap, ticks in ((.5, 3), (1.9, 40)):
            with self.subTest(gap_mm=gap, ticks=ticks):
                bench = Bench("stamp_carton")
                bench.lift()
                bench.item.set(bench.goal)
                bench.tick(fingers=2, support=1.6, repeat=30)
                bench.item.set(pose(z=gap) @ bench.goal)
                result = bench.tick(fingers=2, repeat=ticks)
                self.assertTrue(result.metrics["separated"])
                self.assertFalse(result.success)
                bench.item.set(bench.goal)
                self.assertEqual(bench.tick(fingers=2, support=1.6).failure, "repeated_press")
                self.assertFalse(bench.lift().success)

    def test_stamp_ignores_chatter_and_rocking_on_one_edge(self):
        bench = Bench("stamp_carton", 21)
        bench.lift()
        bench.item.set(bench.goal)
        bench.tick(fingers=2, support=1.6, repeat=30)
        target = bench.start["Carton"] @ bench.task._target
        # Two separate 8 ms force dropouts, a tiny gap, then a tilted die with
        # the centre raised 0.45 mm but its lowest corner only 0.03 mm clear.
        for delta, ticks in ((pose(z=.5), 2), (pose(z=.5), 2), (pose(z=.1), 10),
                             (pose(z=.45, tilt=2), 10)):
            bench.item.set(target @ delta @ np.linalg.inv(bench.task._die))
            self.assertFalse(bench.tick(fingers=2, repeat=ticks).metrics["separated"])
            bench.item.set(bench.goal)
            self.assertIsNone(bench.tick(fingers=2, support=1.6).failure)
        self.assertTrue(bench.lift().success)

    def test_short_smeared_and_repeated_stamp(self):
        for reason in ("short_press", "smeared", "repeated_press"):
            bench = Bench("stamp_carton", 21)
            bench.lift()
            bench.item.set(bench.goal)
            bench.tick(fingers=2, support=1.7, repeat=5 if reason == "short_press" else 26)
            if reason == "smeared":
                bench.item.set(bench.goal @ pose(x=3))
                result = bench.tick(fingers=2, support=1.7)
            else:
                bench.item.set(pose(z=5) @ bench.goal)
                result = bench.tick(fingers=2)
                if reason == "repeated_press":
                    bench.item.set(bench.goal)
                    result = bench.tick(fingers=2, support=1.7)
            self.assertEqual(result.failure, reason)


@USD
class AssetTests(unittest.TestCase):
    def test_scored_choices_match_the_installed_parts(self):
        from pxr import Usd

        for name in TASKS:
            task = load_task(name)
            for seed in task.config.evaluation_seeds:
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                objects = task.objects
                if name == "route_parcel":
                    label = objects["Parcel"].GetVariantSet("Address").GetVariantSelection()
                    tag = local_frame(objects["Sorter"], "Tag"+label)
                    self.assertAlmostEqual(task._bin[1, 3], tag[1, 3])
                elif name == "stamp_carton":
                    die = local_frame(objects["Stamp"], "Die")
                    deg = np.degrees(np.arctan2(die[1, 0], die[0, 0]))
                    self.assertAlmostEqual(deg % 360, task.die_deg)
                    pull = local_frame(objects["Carton"], "Pull")
                    self.assertGreater(task._target[:2, 0] @ pull[:2, 3], .05)
                    self.assertAlmostEqual(task._target[2, 3], .06)
                    self.assertEqual(task.opening, objects["Carton"].GetVariantSet("Opening").GetVariantSelection())
                elif name == "shelve_tray":
                    occupied = {round(local_frame(objects["Rack"], part)[2, 3] * 1000)
                                for part in ("LowerLoad", "UpperLoad")}
                    self.assertEqual({80, 127, 174} - occupied, {round(task._bay[2, 3] * 1000)})

    def test_labels_do_not_have_a_coplanar_skin_over_the_ink(self):
        from pxr import Usd, UsdGeom
        import trimesh

        stage = Usd.Stage.Open(str(ASSETS / "object/addressed_parcel/object.usda"))
        panel = UsdGeom.Mesh(stage.GetDefaultPrim().GetChild("Visuals").GetChild("AddressSurface"))
        vertices = np.asarray(panel.GetPointsAttr().Get(), dtype=float) * 1000
        triangles = np.asarray(panel.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        mesh = trimesh.Trimesh(vertices, triangles, process=False)
        hits = mesh.ray.intersects_location([[-15, 14, 90]], [[0, 0, -1]])[0]
        self.assertTrue((hits[:, 2] <= 52.1).all())

    def test_mass_properties_and_contacts_for_every_component_layout(self):
        import trimesh
        from pxr import Usd, UsdGeom, UsdPhysics, UsdShade

        assets = {spec.asset for name in TASKS for spec in load_task(name).config.objects.values()}
        self.assertEqual(len(assets), 7)
        for asset in sorted(assets):
            folder = ASSETS / "object" / asset
            data = yaml.safe_load((folder / "properties.yaml").read_text())
            stage = Usd.Stage.Open(str(folder / "object.usda"))
            root = stage.GetDefaultPrim()
            keys = root.GetVariantSets().GetNames()
            self.assertLessEqual(len(keys), 1)
            variants = root.GetVariantSet(keys[0]) if keys else None
            for value in variants.GetVariantNames() if variants else ["default"]:
                with self.subTest(asset=asset, value=value):
                    if variants:
                        variants.SetVariantSelection(value)
                    cache = UsdGeom.XformCache()
                    colliders, pieces = 0, []
                    for prim in stage.Traverse():
                        if prim.HasAPI(UsdPhysics.CollisionAPI):
                            colliders += 1
                            mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")[0]
                            phys = UsdPhysics.MaterialAPI(mat.GetPrim())
                            self.assertGreater(phys.GetDynamicFrictionAttr().Get(), 0)
                            self.assertGreaterEqual(phys.GetStaticFrictionAttr().Get(),
                                                    phys.GetDynamicFrictionAttr().Get())
                        elif prim.IsA(UsdGeom.Mesh):
                            mesh = UsdGeom.Mesh(prim)
                            points = np.asarray(mesh.GetPointsAttr().Get(), dtype=float)
                            faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
                            solid = trimesh.Trimesh(points, faces, process=False)
                            solid.apply_transform(np.asarray(cache.GetLocalToWorldTransform(prim)).T)
                            mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
                            solid.density = data["materials"][mat.GetPrim().GetName()]["density_kg_m3"]
                            self.assertTrue(solid.is_volume)
                            pieces.append(solid)
                        if prim.GetAttribute("inputs:file"):
                            self.assertTrue(prim.GetAttribute("inputs:file").Get().resolvedPath)
                    self.assertGreater(colliders, 0)
                    mass = sum(p.mass for p in pieces)
                    centre = np.eye(4)
                    centre[:3, 3] = sum(p.mass*p.center_mass for p in pieces) / mass
                    inertia = sum(p.moment_inertia_frame(centre) for p in pieces)
                    api = UsdPhysics.MassAPI(root)
                    self.assertAlmostEqual(mass, api.GetMassAttr().Get(), delta=mass*1e-6)
                    np.testing.assert_allclose(centre[:3, 3], api.GetCenterOfMassAttr().Get(), atol=4e-8)
                    quat = api.GetPrincipalAxesAttr().Get()
                    axes = Rotation.from_quat([*quat.GetImaginary(), quat.GetReal()]).as_matrix()
                    tensor = axes @ np.diag(api.GetDiagonalInertiaAttr().Get()) @ axes.T
                    np.testing.assert_allclose(inertia, tensor, atol=inertia.max()*1.8e-6)
                    # Hollow caps, cassettes and handles legitimately have negative inner surfaces.
                    joined = trimesh.boolean.union(pieces, engine="manifold")
                    self.assertEqual(sum(p.volume > 1e-10 for p in joined.split(only_watertight=False)), 1)
                    self.assertAlmostEqual(joined.volume, sum(p.volume for p in pieces), delta=joined.volume*3e-6)
