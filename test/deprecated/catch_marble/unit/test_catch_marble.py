"""Seed balance, mechanical geometry, action order and release checks."""

import unittest
from collections import Counter
from itertools import product
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import torch
from scipy.spatial.transform import Rotation

from tasks.definitions import catch_marble as sorter
from tasks.registry import load_task
from test.layouts.bank import seeds_for


def pose(x=0., y=0., z=0., degrees=0.):
    result = np.eye(4)
    result[:3, 3] = np.array([x, y, z])*.001
    result[:3, :3] = Rotation.from_euler("y", degrees, degrees=True).as_matrix()
    return result


class OperationTests(unittest.TestCase):
    def bind(self, task, module, poses):
        self.task = task
        data = SimpleNamespace(root_lin_vel_w=torch.zeros(1, 3), root_ang_vel_w=torch.zeros(1, 3))
        self.poses, self.forces = poses, {}
        bodies = {"/World/"+k: SimpleNamespace(name=k, data=data) for k in poses}

        def view(path, filter_patterns):
            matrix = torch.zeros(1, len(filter_patterns), 3)
            self.forces[path.split("/")[-1]] = matrix[0]
            return SimpleNamespace(get_contact_force_matrix=lambda dt: matrix)

        self.sim = SimpleNamespace(physics_steps=0, settings=SimpleNamespace(dt=.004, decimation=1),
                                   scene=SimpleNamespace(rigid_objects=bodies),
                                   context=SimpleNamespace(physics_sim_view=SimpleNamespace(create_rigid_contact_view=view)))
        self.enterContext(patch.object(module, "body_pose", side_effect=lambda b: self.poses[b.name].copy()))
        with patch("tasks.core.contact_sensors.robot_links", return_value=(["left", "right", "wrist"], [(0, 1)])):
            self.task.reset(self.sim)

    def step(self):
        self.sim.physics_steps += 1
        return self.task.evaluate()

    def require_dwell(self):
        for _ in range(125):
            self.assertFalse(self.step().success)
        self.assertTrue(self.step().success)


class MarbleTests(OperationTests):
    def setUp(self):
        task = load_task("catch_marble")
        task.lane, task.start_mm = sorter.layout(0)
        self.bind(task, sorter, dict(Run=pose(), Gate=pose(161, 0, 112),
                                    Cup=pose(-174, task.start_mm), Marble=pose(172, 0, 111)))

    def test_seeds(self):
        seeds = seeds_for("catch_marble")
        self.assertEqual(Counter(map(sorter.layout, seeds)), Counter(product(sorter.LANES_MM, (-26, 26))))

    def transit(self, *, slide=True, outlet=True):
        self.forces["Gate"][0, 0] = 1.
        self.poses["Gate"] = pose(161, 23, 112)
        self.assertTrue(self.step().metrics["opened"])
        self.forces["Gate"].zero_()
        self.poses["Marble"] = pose(0, 0, 109)
        self.assertTrue(self.step().metrics["rolling"])
        self.poses["Cup"] = pose(-174, 0)
        if slide:
            self.forces["Cup"][1, 0] = 1.
        if outlet:
            self.poses["Marble"] = pose(-166, 0, 89)
            self.assertTrue(self.step().metrics["exited"])

    def test_actual_release_and_bottom_contact(self):
        self.transit()
        self.poses["Marble"] = pose(-174, 0, 39)
        self.forces["Cup"].zero_()
        self.assertFalse(self.step().metrics["supported"])
        self.forces["Marble"][0, 2] = .042
        self.require_dwell()

    def test_late_release_with_sleeping_marble(self):
        self.transit()
        self.poses["Marble"] = pose(-174, 0, 39)
        self.forces["Marble"][0, 2] = .042
        self.assertFalse(self.step().metrics["released"])
        self.forces["Marble"].zero_()
        self.assertTrue(self.step().metrics["supported"])
        self.forces["Cup"].zero_()
        self.require_dwell()

    def test_support_clears_if_the_ball_bounces(self):
        self.transit()
        self.poses["Marble"] = pose(-174, 0, 39)
        self.forces["Marble"][0, 2] = .042
        self.assertTrue(self.step().metrics["supported"])
        self.poses["Marble"] = pose(-174, 0, 44)
        self.forces["Marble"].zero_()
        self.assertFalse(self.step().metrics["supported"])
        self.poses["Marble"] = pose(-174, 0, 39)
        self.assertFalse(self.step().metrics["supported"])

    def test_slider_coast_after_contact(self):
        self.forces["Gate"][0, 0] = 1.
        self.poses["Gate"] = pose(161, 10, 112)
        self.assertFalse(self.step().metrics["opened"])
        self.forces["Gate"].zero_()
        self.poses["Gate"] = pose(161, 22, 112)
        self.assertTrue(self.step().metrics["opened"])

    def test_ball_touch_is_irreversible(self):
        self.forces["Marble"][-1, 0] = 1.
        self.assertEqual(self.step().failure, "marble_touched")
        self.forces["Marble"].zero_()
        self.assertEqual(self.step().failure, "marble_touched")

    def test_no_outlet(self):
        self.transit(outlet=False)
        self.poses["Marble"] = pose(-174, 0, 39)
        self.assertEqual(self.step().failure, "missed_cup")

    def test_no_handle_contact(self):
        self.transit(slide=False)
        self.poses["Marble"] = pose(-174, 0, 39)
        self.assertEqual(self.step().failure, "missed_cup")

    def test_miss_cannot_be_recovered(self):
        self.transit()
        self.poses["Marble"] = pose(-173, 25, 45)
        self.assertEqual(self.step().failure, "missed_cup")
        self.poses["Marble"] = pose(-174, 0, 39)
        self.assertEqual(self.step().failure, "missed_cup")

    def test_machine_disturbed(self):
        self.poses["Run"] = pose(6)
        self.assertEqual(self.step().failure, "run_moved")


class AssetTests(unittest.TestCase):
    def setUp(self):
        try:
            from pxr import Usd, UsdGeom
        except ImportError:
            self.skipTest("Requires bash scripts/usd_python.sh")
        self.stage = Usd.Stage.CreateInMemory()
        UsdGeom.Xform.Define(self.stage, "/World")

    def test_true_sphere_and_unpowered_slides(self):
        from pxr import UsdGeom, UsdPhysics

        task = load_task("catch_marble")
        for seed in seeds_for("catch_marble"):
            task.setup(self.stage, seed=seed)
            sphere = UsdGeom.Sphere.Get(self.stage, "/World/Marble/Collision/Ball")
            radius = sphere.GetRadiusAttr().Get()
            self.assertAlmostEqual(radius, .009)
            mass = UsdPhysics.MassAPI(task.objects["Marble"])
            expected = 4/3*np.pi*radius**3*1420.
            np.testing.assert_allclose(mass.GetMassAttr().Get(), expected, rtol=.002)
            np.testing.assert_allclose(mass.GetDiagonalInertiaAttr().Get(), .4*expected*radius**2, rtol=.003)
            for name, span in (("Cup", .110), ("Gate", .024)):
                joint = UsdPhysics.PrismaticJoint.Get(self.stage, f"/World/{name}/Slide")
                self.assertAlmostEqual(joint.GetUpperLimitAttr().Get()-joint.GetLowerLimitAttr().Get(), span)
                drive = UsdPhysics.DriveAPI.Get(joint.GetPrim(), "linear")
                self.assertEqual(drive.GetStiffnessAttr().Get(), 0.)
            for prim in task.objects.values():
                self.stage.RemovePrim(prim.GetPath())
