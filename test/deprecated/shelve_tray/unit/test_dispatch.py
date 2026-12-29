"""Balanced layouts, USD assemblies and scoring boundaries of the stockroom tasks."""

from importlib.util import find_spec
from itertools import product
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.spatial.transform import Rotation
import yaml

from env.paths import ASSETS
from tasks.core.base_task import local_frame
from tasks.core.contact_sensors import ContactState
from tasks.definitions import shelve_tray, stamp_carton
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.layouts.factors import assert_factors
from test.physics.fixtures import Body, pose

TASKS = ("shelve_tray", "stamp_carton")
USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class LayoutTests(unittest.TestCase):
    def test_transfer_and_stamp_choices(self):
        orientations = (0, 90, 180, 270)
        assert_factors(self, map(stamp_carton.layout, seeds_for("stamp_carton")),
                       orientations, stamp_carton.FACES)
        assert_factors(self, map(shelve_tray.layout, seeds_for("shelve_tray")), (0, 1, 2), (-22, 0, 22))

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
            self.goal = self.start[task.station] @ task._bay

    def read(self, threshold_n):
        return self.contact

    def tick(self, *, fingers=0, support=0., pad_n=0., repeat=1):
        forces = [[0., 0., support]]
        if isinstance(self.task, stamp_carton.StampCarton):
            forces.append([0., 0., pad_n])
        self.contact = ContactState(np.array(forces), fingers > 0, fingers == 2, fingers == 0)
        for _ in range(repeat):
            self.sim.physics_steps += 1
            result = self.task.evaluate()
        return result

    def lift(self):
        self.item.set(pose(z=65) @ self.goal)
        return self.tick(fingers=2)


@USD
class ScoringTests(unittest.TestCase):
    def test_stamp_can_rest_on_ink_bed_after_clean_lift(self):
        bench = Bench("stamp_carton")
        bench.lift()
        bench.item.set(bench.goal)
        bench.tick(fingers=2, support=1.7, repeat=26)
        self.assertTrue(bench.lift().success)
        bench.item.set(bench.start["Stamp"])
        self.assertFalse(bench.tick(repeat=100).success)  # no pad reaction
        self.assertFalse(bench.tick(pad_n=.9).success)   # not stable yet
        self.assertTrue(bench.tick(pad_n=.9, repeat=90).success)
        bench.item.set(pose(x=25) @ bench.start["Stamp"])
        self.assertFalse(bench.tick(pad_n=.9, repeat=90).success)

    def test_return_cannot_replace_lift_after_press(self):
        bench = Bench("stamp_carton")
        bench.lift()
        bench.item.set(bench.goal)
        bench.tick(fingers=2, support=1.7, repeat=26)
        bench.item.set(bench.start["Stamp"])
        self.assertFalse(bench.tick(pad_n=.9, repeat=100).success)

    def test_every_seed_has_a_consistent_solution_in_the_local_frame(self):
        for name in TASKS:
            for seed in seeds_for(name):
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
                        bench.item.set(bench.goal @ pose(x=75, z=8))
                        self.assertTrue(bench.tick(fingers=2).metrics["entered"])
                        bench.item.set(bench.goal)
                        self.assertFalse(bench.tick(fingers=2, support=.55).success)
                        self.assertFalse(bench.tick(support=.55).success)
                        result = bench.tick(repeat=125)
                    self.assertTrue(result.success, result)
                    json.dumps(result.metrics, allow_nan=False)

    def test_support_must_be_upward_and_release_uninterrupted(self):
        bench = Bench("shelve_tray")
        bench.item.set(pose(z=60) @ bench.goal)
        self.assertFalse(bench.tick(fingers=1).metrics["lifted"])
        bench.lift()
        bench.item.set(bench.goal @ pose(x=75, z=8))
        self.assertTrue(bench.tick(fingers=2).metrics["entered"])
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
        bench = Bench("shelve_tray")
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

    def test_partial_print_cannot_extend_beyond_the_rounded_lid(self):
        from pxr import UsdGeom
        from scipy.spatial import ConvexHull

        for x, y, angle in ((56, 0, 0), (0, -90, -90), (54, 89, 35)):
            with self.subTest(x=x, y=y):
                bench = Bench("stamp_carton")
                bench.lift()
                die = bench.start["Carton"] @ pose(x=x, y=y, z=60, yaw=angle)
                bench.item.set(die @ np.linalg.inv(bench.task._die))
                self.assertEqual(bench.tick(fingers=2, support=2.).failure, "bad_impression")
                ink = bench.task._print
                self.assertEqual(ink.GetVisibilityAttr().Get(), "inherited")
                tf = np.asarray(ink.GetLocalTransformation()).T
                points = np.asarray(ink.GetPointsAttr().Get()) @ tf[:3, :3].T + tf[:3, 3]
                lid = UsdGeom.Mesh.Get(bench.stage, "/World/Carton/Visuals/Lid")
                shell = np.asarray(lid.GetPointsAttr().Get())
                top = shell[np.isclose(shell[:, 2], .06), :2]
                edges = ConvexHull(top).equations
                self.assertLess((points[:, :2] @ edges[:, :2].T + edges[:, 2]).max(), 1e-7)
                self.assertGreater(ConvexHull(points[:, :2]).volume, 1e-6)
                with patch("tasks.definitions.stamp_carton.Contacts", return_value=bench):
                    bench.task.reset(bench.sim)
                self.assertEqual(ink.GetVisibilityAttr().Get(), "invisible")
                self.assertEqual(list(ink.GetFaceVertexCountsAttr().Get()), [4, 3])

    @staticmethod
    def touch_only_tip(bench):
        # The tip indents the lid by 5 microns. The tail is 1.61 mm above it.
        die = np.eye(4)
        die[:3, :3] = Rotation.from_euler("y", 2.9, degrees=True).as_matrix()
        die[2, 3] = (-.005 - (stamp_carton.ARROW @ die[2, :2]).min()) / 1000
        goal = bench.start["Carton"] @ bench.task._target
        bench.item.set(goal @ die @ np.linalg.inv(bench.task._die))

    def test_tilted_tip_leaves_only_a_partial_mark_and_earns_no_dwell(self):
        bench = Bench("stamp_carton")
        bench.lift()
        self.touch_only_tip(bench)
        result = bench.tick(fingers=2, support=1.7, repeat=30)
        ink = bench.task._print
        self.assertEqual(ink.GetVisibilityAttr().Get(), "inherited")
        self.assertEqual(list(ink.GetFaceVertexCountsAttr().Get()), [3])
        self.assertGreater(np.asarray(ink.GetPointsAttr().Get())[:, 0].min(), .010)
        self.assertIsNone(result.failure)
        self.assertEqual(result.metrics["press_seconds"], 0.)
        self.assertEqual(bench.lift().failure, "short_press")

    def test_lowering_the_rest_of_the_die_completes_the_same_impression(self):
        bench = Bench("stamp_carton")
        bench.lift()
        self.touch_only_tip(bench)
        self.assertIsNone(bench.tick(fingers=2, support=1.7, repeat=3).failure)
        bench.item.set(bench.goal)
        result = bench.tick(fingers=2, support=1.7, repeat=26)
        self.assertAlmostEqual(result.metrics["press_seconds"], .104)
        self.assertEqual(list(bench.task._print.GetFaceVertexCountsAttr().Get()), [4, 3])
        self.assertTrue(bench.lift().success)

    def test_rocking_breaks_a_short_press_even_while_force_is_high(self):
        bench = Bench("stamp_carton")
        bench.lift()
        bench.item.set(bench.goal)
        bench.tick(fingers=2, support=1.7, repeat=15)
        self.touch_only_tip(bench)
        bench.tick(fingers=2, support=1.7, repeat=3)
        bench.item.set(bench.goal)
        bench.tick(fingers=2, support=1.7, repeat=15)
        self.assertEqual(bench.lift().failure, "short_press")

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
    def test_open_is_hidden_at_home_and_visible_before_the_expert_branches(self):
        from pxr import Usd
        from scipy.spatial import ConvexHull

        from env.camera.config import load_config
        from test.checks.check_reading_views import frame, vertices, visible_solid
        from test.demos.kinematics import offline_chains
        from test.demos.views import load_views

        head = offline_chains()["C"]
        views = load_views("stamp_carton")
        cfg = load_config().cameras["cam_head"]
        half = np.array(cfg.resolution) / 2
        focal = half / np.tan(np.radians(cfg.fov) / 2)
        search = ["front and right", "left wall", "back wall"]
        task = load_task("stamp_carton")
        for face, count in (("front", 1), ("right", 1), ("left", 2), ("back", 3)):
            seed = next(i for i in seeds_for("stamp_carton") if stamp_carton.layout(i)[1] == face)
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            # Stop at the first manipulation command. The same inspection
            # sequence must be followed up to the first sighting on each run.
            seen = []
            pilot = SimpleNamespace(look=seen.append, fixture=Mock(side_effect=StopIteration))
            with self.assertRaises(StopIteration):
                task.play_once(pilot)
            side = "right" if count == 1 else face
            self.assertEqual(seen, search[:count] + ["work from " + side])
            pose = head.fk(views[seen[-2]]["q"][-1])
            mark = frame(stage, "Carton/Mark")
            label = vertices(stage, "Carton/Mark/Visuals/Word")
            label = label[(label - mark[:3, 3]) @ mark[:3, 0] > .03]
            self.assertGreater(len(label), 0)
            box = visible_solid(stage, "Carton", ("Box", "Lid", "Fold", "Artwork"))
            centre = frame(stage, "Carton")[:2, 3]
            nominal = 1000 * np.array(task.config.objects["Carton"].position[:2])
            for signs in product((-1, 1), repeat=2):
                with self.subTest(face=face, corner=signs):
                    # Move both viewpoints opposite to the carton offset.
                    delta = np.r_[centre - nominal - np.multiply(signs, task.config.carton_range_mm), 0.]
                    home = head.fk(head.home)[:3, 3] + delta
                    eye = pose[:3, 3] + delta
                    self.assertTrue(box.ray.intersects_any(label, home - label).all())
                    self.assertFalse(box.ray.intersects_any(label, eye - label).any())
                    rays = (label - eye) @ pose[:3, :3]
                    self.assertTrue((rays[:, 2] < 0).all())
                    pixels = focal * rays[:, :2] / -rays[:, 2:]
                    self.assertTrue((np.abs(pixels) < half - 10).all())
                    self.assertGreater(ConvexHull(pixels).volume, 1000)

    def test_scored_choices_match_the_installed_parts(self):
        from pxr import Usd

        for name in TASKS:
            task = load_task(name)
            for seed in seeds_for(name):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                objects = task.objects
                if name == "stamp_carton":
                    die = local_frame(objects["Stamp"], "Die")
                    deg = np.degrees(np.arctan2(die[1, 0], die[0, 0]))
                    self.assertAlmostEqual(deg % 360, task.die_deg)
                    mark = local_frame(objects["Carton"], "Mark")
                    self.assertGreater(task._target[:2, 0] @ mark[:2, 3], .05)
                    self.assertAlmostEqual(task._target[2, 3], .06)
                    self.assertEqual(task.face, objects["Carton"].GetVariantSet("MarkedFace").GetVariantSelection())
                elif name == "shelve_tray":
                    occupied = {round(local_frame(objects["Rack"], part)[2, 3] * 1000)
                                for part in ("LowerLoad", "UpperLoad")}
                    self.assertEqual({80, 127, 174} - occupied, {round(task._bay[2, 3] * 1000)})

    def test_mass_properties_and_contacts_for_every_component_layout(self):
        from pxr import Usd, UsdGeom, UsdPhysics, UsdShade
        import trimesh

        assets = {spec.asset for name in TASKS for spec in load_task(name).config.objects.values()}
        self.assertEqual(len(assets), 5)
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
                    colliders, pieces, finishes = 0, {}, []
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
                            self.assertTrue(solid.is_volume)
                            key = str(prim.GetPath().MakeRelativePath(root.GetPath()))
                            material = mat.GetPrim().GetName()
                            self.assertIn(material, data["materials"])
                            if prim.GetParent().GetName() == "Finish":
                                # The relief depicts the surface of existing stock. Count that
                                # stock once and check the finish against its physical envelope.
                                self.assertNotIn(key, data["parts"])
                                self.assertFalse(prim.HasAPI(UsdPhysics.MassAPI))
                                self.assertFalse(prim.HasAPI(UsdPhysics.RigidBodyAPI))
                                finishes.append(solid)
                            else:
                                self.assertEqual(material, data["parts"][key]["material"])
                                solid.density = data["materials"][material]["density_kg_m3"]
                                pieces[key] = solid
                        if prim.GetAttribute("inputs:file"):
                            self.assertTrue(prim.GetAttribute("inputs:file").Get().resolvedPath)
                    self.assertGreater(colliders, 0)
                    self.assertEqual(pieces.keys(), data["parts"].keys())
                    pieces = list(pieces.values())
                    bounds = np.vstack([p.bounds for p in pieces])
                    for relief in finishes:
                        self.assertTrue((relief.bounds[0] >= bounds.min(axis=0) - .0004).all())
                        self.assertTrue((relief.bounds[1] <= bounds.max(axis=0) + .0004).all())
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
