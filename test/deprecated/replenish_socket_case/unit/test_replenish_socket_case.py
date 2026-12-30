"""Seed balance, mechanical geometry, action order and release checks."""

import unittest
from collections import Counter
from itertools import product
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import torch
from scipy.spatial.transform import Rotation

from tasks.definitions import replenish_socket_case as case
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


class SocketTests(OperationTests):
    def setUp(self):
        task = load_task("replenish_socket_case")
        task.size, task._target, task._well = 13, "Spare13", pose(5, 0, 10)
        poses = dict(Case=pose(), Lid=pose(), Spare13=pose(30, 231),
                     Spare10=pose(30, 168), Spare17=pose(30, 294),
                     Stored10=pose(5, 58, 10), Stored17=pose(5, -58, 10))
        task.objects = poses
        self.bind(task, case, poses)

    def test_seeds(self):
        seeds = seeds_for("replenish_socket_case")
        self.assertEqual(Counter(map(case.layout, seeds)), Counter(product(case.ORDERS, case.SIZES)))

    def test_well_fit(self):
        for size in case.SIZES:
            limit = case.WELL_CLEARANCE_MM[size]
            for relative, ok in ((pose(), True), (pose(limit), True), (pose(limit+.25), False),
                                 (pose(z=.8), False), (pose(degrees=180), False),
                                 (pose(degrees=6), False), (pose(limit, degrees=2), False)):
                with self.subTest(size=size, at=relative):
                    self.assertEqual(case.seated_in_well(relative, size, self.task.config.success)[0], ok)

    def place(self, *, opened=True):
        if opened:
            self.poses["Lid"] = pose(degrees=102)
            self.forces["Lid"][0, 0] = 1.
            self.assertTrue(self.step().metrics["opened"])
            self.forces["Lid"].zero_()
        self.poses["Spare13"] = pose(30, 231, 50)
        self.forces["Spare13"][1, 0] = 1.
        self.assertFalse(self.step().metrics["lifted"])
        self.forces["Spare13"][2, 0] = -1.
        self.assertTrue(self.step().metrics["lifted"])
        self.poses["Spare13"] = self.task._well.copy()
        self.forces["Spare13"].zero_()
        self.forces["Spare13"][0, 2] = .58
        self.assertEqual(self.step().metrics["supported"], opened)
        self.forces["Spare13"].zero_()

    def test_close_and_let_go_even_if_socket_sleeps(self):
        self.place()
        self.assertFalse(self.step().metrics["closed"])
        self.poses["Lid"] = pose()
        self.forces["Lid"][1, 2] = .2
        self.assertFalse(self.step().metrics["released"])
        self.forces["Lid"].zero_()
        self.require_dwell()

    def test_no_opening(self):
        self.place(opened=False)
        self.assertFalse(self.step().metrics["supported"])

    def test_seat_invalidated(self):
        self.place()
        self.poses["Spare13"] = pose(5, 0, 12)
        self.assertFalse(self.step().metrics["supported"])
        self.poses["Spare13"] = self.task._well.copy()
        self.assertFalse(self.step().metrics["supported"])

    def test_wrong_spare_and_case_motion(self):
        self.poses["Spare17"] = pose(30, 294, 12)
        self.assertEqual(self.step().failure, "other_socket_moved")
        self.poses["Spare17"] = pose(30, 294)
        self.assertEqual(self.step().failure, "other_socket_moved")

    def test_box_moved(self):
        self.poses["Case"] = pose(x=12)
        self.assertEqual(self.step().failure, "case_moved")


class AssetTests(unittest.TestCase):
    def setUp(self):
        try:
            from pxr import Usd, UsdGeom
        except ImportError:
            self.skipTest("Requires bash scripts/usd_python.sh")
        self.stage = Usd.Stage.CreateInMemory()
        UsdGeom.Xform.Define(self.stage, "/World")

    def test_socket_starts_and_clearance(self):
        from pxr import UsdGeom, UsdPhysics

        task = load_task("replenish_socket_case")
        for seed in seeds_for("replenish_socket_case"):
            task.setup(self.stage, seed=seed)
            self.assertEqual(task.seed, seed)
            order, missing = case.layout(seed)
            self.assertNotIn(f"Stored{missing}", task.objects)
            for i, size in enumerate(order):
                spare = task.objects[f"Spare{size}"]
                self.assertAlmostEqual(spare.GetAttribute("xformOp:translate").Get()[1], .168+i*.063)
                mass = 1000*UsdPhysics.MassAPI(spare).GetMassAttr().Get()
                np.testing.assert_allclose(mass, {10: 41., 13: 60., 17: 90.}[size], rtol=.02)
            bbox = UsdGeom.BBoxCache(0, ["default"])
            ceiling = bbox.ComputeWorldBound(task.objects["Lid"].GetChild("Visuals").GetChild("Top"))
            low = ceiling.ComputeAlignedRange().GetMin()[2]
            for size in set(order)-{missing}:
                packed = bbox.ComputeWorldBound(task.objects[f"Stored{size}"])
                self.assertGreater(low-packed.ComputeAlignedRange().GetMax()[2], .0058)
            for prim in task.objects.values():
                self.stage.RemovePrim(prim.GetPath())

    def test_barrel_contacts_fit_the_grip_diameter(self):
        task = load_task("replenish_socket_case")
        task.setup(self.stage, seed=0)
        for size, diameter in ((10, 14.4), (13, 18.4), (17, 23.)):
            collision = task.objects[f"Spare{size}"].GetChild("Collision")
            sectors = [c for c in collision.GetChildren() if c.GetName().startswith("Barrel")]
            self.assertTrue(sectors)
            for part in sectors:
                xy = np.asarray(part.GetAttribute("points").Get())[:, :2]
                radius = np.linalg.norm(xy, axis=1)*1000
                self.assertAlmostEqual(2*radius.max(), diameter, delta=.001)
                self.assertGreater(radius.min(), 4.9)
