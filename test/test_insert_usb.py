"""Geometry, mass, visibility and scoring checks without a simulator."""

from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation
import torch

from tasks.registry import load_task
from tasks.definitions.insert_usb import Insertion


class USBTests(unittest.TestCase):
    def test_measure_in_the_moving_socket_frame(self):
        limits = load_task("insert_usb").config.success
        socket = np.eye(4)
        socket[:3, :3] = Rotation.from_euler("xyz", [43, -21, 87], degrees=True).as_matrix()
        socket[:3, 3] = [-.23, .62, .83]
        for x, y, z, roll, expected in ((10.25, .23, -.20, 1.5, True), (9.5, 0, 0, 0, False),
                                        (10.6, 0, 0, 0, False), (10, -.31, 0, 0, False),
                                        (10, 0, .36, 0, False), (10, 0, 0, -2.6, False),
                                        (10, 0, 0, 180, False)):
            with self.subTest(x=x, y=y, z=z, roll=roll):
                local = np.eye(4)
                local[:3, 3] = np.array([-x, y, z]) / 1000
                local[:3, :3] = Rotation.from_euler("x", roll, degrees=True).as_matrix()
                result = Insertion.measure(socket, socket @ local)
                self.assertAlmostEqual(result.depth_mm, x)
                self.assertAlmostEqual(result.lateral_mm, y)
                self.assertAlmostEqual(result.vertical_mm, z)
                self.assertAlmostEqual(result.rotation_deg, abs(roll))
                self.assertEqual(result.seated(limits), expected)

    @patch("tasks.core.contact_sensors.robot_links", return_value=(["finger_a", "finger_b"], [(0, 1)]))
    @patch("tasks.definitions.insert_usb.body_pose", side_effect=lambda body: body.pose)
    def test_grasp_support_release_and_clock(self, *_):
        def body():
            data = SimpleNamespace(root_lin_vel_w=torch.zeros((1, 3)), root_ang_vel_w=torch.zeros((1, 3)))
            return SimpleNamespace(data=data, pose=np.eye(4))

        task, drive, case = load_task("insert_usb"), body(), body()
        task._mouth = task._tip = np.eye(4)
        task.layout = "center"
        task.drive_offset_mm = 0.
        force = torch.zeros((1, 3, 3))
        contacts = SimpleNamespace(get_contact_force_matrix=lambda dt: force)
        view = SimpleNamespace(create_rigid_contact_view=lambda *args, **kwargs: contacts)
        scene = SimpleNamespace(articulations={}, rigid_objects={"/World/MiniPC": case, "/World/USBDrive": drive})
        clock = SimpleNamespace(physics_steps=0, settings=SimpleNamespace(dt=.004, decimation=1), scene=scene,
                                context=SimpleNamespace(physics_sim_view=view))
        drive.pose[2, 3] = .7698
        task.reset(clock)
        self.assertEqual(task._start_z, .7698)
        case.pose[2, 3] = drive.pose[2, 3] = .8198
        force[0, 1, 1] = 2.
        self.assertFalse(task.evaluate().metrics["lifted"])
        force[0, 2, 1] = -2.
        self.assertTrue(task.evaluate().metrics["lifted"])
        drive.pose[0, 3] = -.010
        self.assertFalse(task.evaluate().metrics["released"])
        force.zero_()
        self.assertFalse(task.evaluate().success)
        self.assertFalse(task.evaluate().metrics["supported"])
        force[0, 0, 2] = .07
        drive.data.root_ang_vel_w[0, 1] = .10
        self.assertEqual(task.evaluate().metrics["stable_seconds"], 0)
        force.zero_()
        drive.data.root_ang_vel_w.zero_()
        self.assertEqual(task.evaluate().metrics["stable_seconds"], 0)
        for clock.physics_steps in range(1, 121):
            self.assertFalse(task.evaluate().success)
        self.assertAlmostEqual(task.evaluate().metrics["stable_seconds"], .48)
        for clock.physics_steps in range(121, 125):
            self.assertFalse(task.evaluate().success)
        clock.physics_steps = 125
        self.assertTrue(task.evaluate().success)
        force[0, 1, 1] = .3
        self.assertFalse(task.evaluate().success)
        force.zero_()
        self.assertFalse(task.evaluate().success)
        force[0, 0, 2] = .07
        self.assertEqual(task.evaluate().metrics["stable_seconds"], 0)
        force.zero_()
        case.data.root_lin_vel_w[0, 1] = .003
        self.assertFalse(task.evaluate().success)
        case.data.root_lin_vel_w.zero_()
        self.assertEqual(task.evaluate().metrics["stable_seconds"], 0)
        clock.physics_steps += 150
        self.assertFalse(task.evaluate().success)
        drive.pose[0, 3] = -.008
        self.assertFalse(task.evaluate().success)
        drive.pose[0, 3] = -.010
        self.assertFalse(task.evaluate().success)
        self.assertFalse(task.evaluate().metrics["supported"])
        clock.physics_steps = 0
        task.reset(clock)
        self.assertFalse(task.evaluate().metrics["lifted"])


class ObjectTests(unittest.TestCase):
    def setUp(self):
        try:
            import pxr.Usd  # noqa: F401 - probe the optional USD bindings
        except ImportError:
            self.skipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_one_port_two_covers_and_reproducible_seed(self):
        from pxr import Usd, UsdGeom

        task = load_task("insert_usb")
        seeds = task.config.evaluation_seeds
        self.assertEqual(seeds[:3], [0, 1, 2])
        pairs = []
        for seed in [*seeds, seeds[0]]:
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            self.assertEqual(task.instruction, task.config.instruction)
            for path in task.config.cue.paths:
                self.assertTrue(UsdGeom.Gprim.Get(stage, path), path)
            drive = UsdGeom.Xformable(stage.GetPrimAtPath("/World/USBDrive"))
            start = drive.GetLocalTransformation().ExtractTranslation()
            offset = round((start[1] - .365) * 1000)
            self.assertEqual(offset, task.drive_offset_mm)
            np.testing.assert_allclose(start, [-.043, .365 + offset / 1000, .76986])
            y = task._mouth[1, 3]
            pairs.append((round(y * 1000), offset))
            if seed in (0, 1, 2):
                self.assertEqual(pairs[-1], ((-26, 0, 26)[seed], 0))
            y = {"negative_y": -.026, "center": 0., "positive_y": .026}[task.layout]
            np.testing.assert_allclose(task._mouth[:3, 3], [.084, y, .120])
            panel = Rotation.from_euler("y", -35, degrees=True).as_matrix()
            np.testing.assert_allclose(task._mouth[:3, :3], panel, atol=1e-7)
            np.testing.assert_allclose(task._tip[:3, 3], [-.036, 0., 0.])
            self.assertTrue(stage.GetPrimAtPath("/World/USBDrive/Visuals/Shield"))
            case = stage.GetPrimAtPath("/World/MiniPC")
            modules = [np.array(UsdGeom.Xformable(case.GetChild(p)).GetLocalTransformation()).T
                       for p in ("Port", "BlankA", "BlankB")]
            for module in modules:
                np.testing.assert_allclose(module[:3, :3], panel, atol=1e-7)
                np.testing.assert_allclose(module[[0, 2], 3], [.084, .120])
            np.testing.assert_allclose(sorted(m[1, 3] for m in modules), [-.026, 0., .026])
        self.assertEqual(pairs[0], pairs[-1])
        self.assertCountEqual(pairs[:-1], product((-26, 0, 26), (-30, 0, 30)))
