"""A whole-bean dose is judged at the window after the lever and stream have settled."""

from importlib.util import find_spec
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation
import torch

from tasks.definitions.fill_coffee_doser import BEANS, CASE, LEVER, FeedDrive, FillCoffeeDoser, surface_mm
from test.physics.fixtures import Episode, pose


class StreamTests(TestCase):
    def test_finite_run_down_and_stroke(self):
        quick, slow = FeedDrive(32, .25, 100), FeedDrive(32, .48, 100)
        for motor in (quick, slow):
            for _ in range(200):
                self.assertLess(motor.advance(.004, True), 0.)
            self.assertEqual(motor.rate, 32.)
        self.assertEqual(quick.position, slow.position)
        start = slow.position
        for motor in (quick, slow):
            for _ in range(130):
                motor.advance(.004, False)
            self.assertEqual(motor.rate, 0.)
            self.assertGreater(motor.position, start)
        self.assertGreater(slow.position, quick.position)
        for _ in range(2000):
            slow.advance(.004, True)
        self.assertAlmostEqual(slow.position, 100.)

    def test_window_height_is_not_the_highest_bean(self):
        self.assertEqual(surface_mm([], []), 0.)
        axes = np.eye(3)[[0]]
        height = surface_mm(np.array([[0., 0., 35.]]), axes)
        self.assertLess(height, 17.)


class Beans:
    """Use the same 54 USD poses and tensor layout as a PhysX rigid-body view."""

    def __init__(self, sim):
        self.grains = [b for k, b in sim.scene.rigid_objects.items() if k.startswith("/World/Doser/Bean")]
        self.count = len(self.grains)

    def get_transforms(self):
        return torch.cat([b.data.root_link_pose_w for b in self.grains])[:, [0, 1, 2, 4, 5, 6, 3]]

    def get_velocities(self):
        return torch.cat([torch.cat([b.data.root_lin_vel_w, b.data.root_ang_vel_w], dim=1)
                          for b in self.grains])


@skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class DoserTests(TestCase):
    @staticmethod
    def load(seed):
        reset = FillCoffeeDoser._reset

        def bind(task, sim):
            view = SimpleNamespace(create_rigid_body_view=lambda path: Beans(sim))
            sim.context = SimpleNamespace(physics_sim_view=view)
            reset(task, sim)

        with patch.object(FillCoffeeDoser, "_reset", bind):
            return Episode("fill_coffee_doser", seed)

    @staticmethod
    def fill(e, layers):
        for name in e.bodies:
            if name.startswith("Doser/Bean"):
                e.bodies[name].set(e.start[name])
        for i in range(8*layers):
            z, n = divmod(i, 8)
            x, y = divmod(n, 4)
            e.bodies[f"Doser/Bean{i:02}"].set(e.start[CASE] @ pose(x*9.-4.5, y*9.-13.5, 20.1+z*8.5))

    @staticmethod
    def dispense(e):
        down = pose()
        down[:3, :3] = Rotation.from_euler("y", -6., degrees=True).as_matrix()
        e.bodies[LEVER].set(e.start[LEVER] @ down)
        e.fingers[LEVER] = 2
        for _ in range(70):
            e.task.before_step()
            e.tick()
        e.bodies[LEVER].set(e.start[LEVER])
        e.fingers.clear()

    def test_initial_residue_and_lever_run_down(self):
        for seed in (0, 4, 6, 11):
            with self.subTest(seed=seed):
                e = self.load(seed)
                self.assertEqual(e.task._beans.count, BEANS)
                self.assertEqual(e.tick().metrics["drawer_beans"], e.task.layout_key(seed).setting)
                self.assertFalse(e.wait().success)
                self.dispense(e)
                after = e.task._drive.Get()
                self.assertLess(after, 0.)
                self.assertFalse(e.tick().metrics["flow_stopped"])
                for _ in range(130):
                    e.task.before_step()
                self.assertLess(e.task._drive.Get(), after)
                self.assertTrue(e.tick().metrics["flow_stopped"])

    def test_settled_dose_requires_an_actual_press_and_release(self):
        e = self.load(0)
        self.fill(e, 4)
        self.assertFalse(e.wait().success)
        self.dispense(e)
        self.assertFalse(e.wait().success)
        for _ in range(130):
            e.task.before_step()
        self.fill(e, 3)
        self.assertFalse(e.wait().success)
        self.fill(e, 5)
        self.assertFalse(e.wait().success)
        self.fill(e, 4)
        e.bodies["Doser/Bean08"].data.root_lin_vel_w[0, 2] = -.4
        self.assertFalse(e.wait().success)
        e.bodies["Doser/Bean08"].data.root_lin_vel_w[0, 2] = 0.
        e.fingers[LEVER] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        e.bodies["Doser/Bean08"].set(e.start[CASE] @ pose(y=31, z=12))
        self.assertEqual(e.tick().failure, "spilled_beans")
        self.fill(e, 4)
        self.assertFalse(e.wait().success)
