"""Task coverage, display geometry, passive contact evidence and polarity checks."""

from collections import Counter
from importlib.util import find_spec
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from tasks.core.base_task import local_frame, select_variant
from tasks.core.contact_sensors import ContactState
from tasks.definitions.pack_spare_battery import BAYS, PACKS, fit, layout
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.layouts.factors import assert_factors
from test.physics.fixtures import Body, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
TASK = "pack_spare_battery"


class LayoutTests(unittest.TestCase):
    def test_balanced_placements(self):
        task = load_task(TASK)
        actual = Counter(layout(seed) for seed in seeds_for(TASK))
        assert_factors(self, actual,
                       BAYS, (-194, 194), (-90, 90))
        self.assertLessEqual(max(actual.values()) - min(actual.values()), 1)
        self.assertEqual(task.config.cue.kind, "glare")
        self.assertFalse(task.config.cue.paths)

    def test_pose_and_clearance(self):
        limits = load_task(TASK).config.success
        for transform in (pose(), pose(x=4, y=-4), pose(yaw=-6), pose(x=2, yaw=3.5)):
            self.assertTrue(fit(transform, limits)[0])
        for transform in (pose(x=4.2), pose(y=-4.2), pose(tilt=5), pose(yaw=180),
                          pose(z=1.5), pose(yaw=8), pose(y=3, yaw=5), pose(tilt=180)):
            self.assertFalse(fit(transform, limits)[0])


class Bench:
    def __init__(self, seed=0):
        from pxr import Usd, UsdGeom

        self.stage = Usd.Stage.CreateInMemory()
        self.task = task = load_task(TASK)
        task.setup(self.stage, seed=seed)
        self.start = {key: np.asarray(UsdGeom.Xformable(prim).GetLocalTransformation()).T
                      for key, prim in task.objects.items()}
        self.bodies = {key: Body(frame) for key, frame in self.start.items()}
        scene = SimpleNamespace(rigid_objects={"/World/"+key: body for key, body in self.bodies.items()})
        self.sim = SimpleNamespace(scene=scene, physics_steps=0, settings=SimpleNamespace(dt=.004, decimation=1))
        self.states = {}

        def contact_for(sim, path, *supports):
            key = path.split("/")[-1]
            assert supports == (("/World/Case",) if key == task.item else ())
            return SimpleNamespace(read=lambda threshold: self.states[key])

        with patch("tasks.definitions.pack_spare_battery.Contacts", side_effect=contact_for):
            task.reset(self.sim)
        self.target = self.bodies[task.item]
        self.goal = self.start["Case"] @ local_frame(task.objects["Case"], "Seat")

    def tick(self, *, fingers=0, support=0., touching=None, count=1):
        for key in self.bodies:
            n = fingers if key == self.task.item else int(touching == key)
            load = np.array([[0., 0., support]]) if key == self.task.item else np.zeros((0, 3))
            self.states[key] = ContactState(load, n > 0, n == 2, n == 0)
        for _ in range(count):
            self.sim.physics_steps += 1
            outcome = self.task.evaluate()
        return outcome

    def raise_pack(self, height=30, fingers=2):
        self.target.set(self.start[self.task.item] @ pose(z=height))
        return self.tick(fingers=fingers)


@USD
class BatteryTests(unittest.TestCase):
    def test_charge_markings_are_flush_and_only_the_indicator_changes(self):
        from pxr import UsdGeom, UsdPhysics, UsdShade
        import trimesh

        bench = Bench()
        stage, charger = bench.stage, bench.task.objects["Charger"]
        point = local_frame(charger, "Readout")
        np.testing.assert_allclose(point[:3, 3]*1000, (43, 0, 75), atol=.0001)
        surfaces = {"ChargePrint", "ChargeSurface"}
        fixed = None
        for bay in BAYS:
            select_variant(charger, "Charge", bay)
            # Exactly the same mass, COM, inertia, collision shapes and other geometry.
            physics = UsdPhysics.MassAPI(charger)
            signature = [physics.GetMassAttr().Get(), physics.GetCenterOfMassAttr().Get(),
                         physics.GetDiagonalInertiaAttr().Get(), physics.GetPrincipalAxesAttr().Get()]
            for group in ("Collision", "Visuals"):
                for part in charger.GetChild(group).GetChildren():
                    if part.GetName() not in surfaces:
                        signature.append((part.GetPath(), [attr.Get() for attr in part.GetAuthoredAttributes()]))
            if fixed is None:
                fixed = signature
            self.assertEqual(signature, fixed)

            for name in surfaces:
                mesh = UsdGeom.Mesh.Get(stage, "/World/Charger/Visuals/"+name)
                points = np.asarray(mesh.GetPointsAttr().Get(), dtype=float)*1000
                np.testing.assert_allclose([points[:, 2].min(), points[:, 2].max()], [74.76, 75.], atol=.0001)
                mat = UsdShade.MaterialBindingAPI(mesh.GetPrim()).ComputeBoundMaterial()[0]
                shader = mat.ComputeSurfaceSource()[0]
                for parameter, expected in (("roughness", .10), ("clearcoat", 1.), ("clearcoatRoughness", .06)):
                    self.assertAlmostEqual(shader.GetInput(parameter).Get(), expected)
                if name == "ChargePrint":
                    faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
                    marks = trimesh.Trimesh(points, faces, process=False).split()
                    segments = [part.center_mass[1] for part in marks if part.extents[1] < 5.]
                    for label in BAYS:
                        y = 1000 * local_frame(charger, label+"Seat")[1, 3]
                        self.assertEqual(sum(abs(y-v) < 11 for v in segments), 4 if label == bay else 2)

    def test_all_seeds_pose_and_release(self):
        for seed in seeds_for(TASK):
            with self.subTest(seed=seed):
                bench = Bench(seed)
                task, charger = bench.task, bench.task.objects["Charger"]
                bay, y, angle = layout(seed)
                self.assertEqual(task.instruction, task.config.instruction)
                self.assertEqual(charger.GetVariantSet("Charge").GetVariantSelection(), bay)
                self.assertEqual(task.item, "Pack"+bay)
                case = bench.start["Case"]
                nominal = pose(x=-188, y=y, z=765.04, yaw=angle)
                np.testing.assert_allclose(case[:3, :3], nominal[:3, :3], atol=1e-7)
                shift = abs(case[:3, 3] - nominal[:3, 3]) * 1000
                self.assertTrue(np.all(shift <= (17., 13., 1e-5)))
                self.assertGreater(abs(case[1, 3] - bench.start["Charger"][1, 3])*1000, 107+48)
                for label in BAYS:
                    seat = bench.start["Charger"] @ local_frame(charger, label+"Seat")
                    np.testing.assert_allclose(bench.start["Pack"+label], seat @ pose(z=.04), atol=1e-7)
                self.assertFalse(bench.tick().success)
                self.assertTrue(bench.raise_pack().metrics["lifted"])
                bench.target.set(bench.goal)
                self.assertFalse(bench.tick(fingers=1, support=.81).metrics["supported"])
                self.assertTrue(bench.tick(support=.81).metrics["supported"])
                self.assertFalse(bench.tick(count=124).success)
                result = bench.tick()  # Sleeping bodies can stop reporting the support force.
                self.assertTrue(result.success, result)
                json.dumps(result.metrics, allow_nan=False)

    def test_pinched_lift_correct_polarity_and_support_are_required(self):
        bench = Bench()
        self.assertFalse(bench.raise_pack(height=11).metrics["lifted"])
        self.assertFalse(bench.raise_pack(fingers=1).metrics["lifted"])
        bench.target.set(bench.goal)
        self.assertFalse(bench.tick(support=.81, count=130).success)
        bench.raise_pack()
        bench.target.set(bench.goal @ pose(yaw=180))
        result = bench.tick(support=.81)
        self.assertTrue(result.metrics["inside"])
        self.assertFalse(result.metrics["seated"])
        bench.target.set(bench.goal)
        for force in (-.81, .04, 0.):
            self.assertFalse(bench.tick(support=force).metrics["supported"])
        self.assertFalse(bench.tick(support=.81, touching="Charger").metrics["released"])
        self.assertFalse(bench.tick(support=.81, count=80).success)
        bench.target.data.root_lin_vel_w[0, 1] = .016
        self.assertEqual(bench.tick(support=.81).metrics["stable_seconds"], 0)
        bench.target.data.root_lin_vel_w.zero_()
        self.assertFalse(bench.tick(support=.81, count=50).success)
        self.assertTrue(bench.tick(count=76).success)

    def test_displaced_station_or_wrong_pack_is_terminal(self):
        for key in ("Charger", "Case", "PackLeft", "PackRight"):
            bench = Bench()
            self.assertNotEqual(bench.task.item, key)
            bench.bodies[key].set(bench.start[key] @ pose(z=16))
            reason = "other_battery_moved" if key in PACKS else "station_moved"
            self.assertEqual(bench.tick().failure, reason)
            bench.bodies[key].set(bench.start[key])
            self.assertEqual(bench.tick().failure, reason)
