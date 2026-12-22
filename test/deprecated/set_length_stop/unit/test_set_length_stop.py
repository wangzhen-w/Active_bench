"""Counterbalanced readings, released-state scoring and instrument asset integrity."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import torch
from scipy.spatial.transform import Rotation

from tasks.core.contact_sensors import ContactState
from tasks.definitions import set_length_stop
from tasks.registry import load_task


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

    def test_tube_contact_and_geometry(self):
        task = self.rig("set_length_stop")
        task.datum_mm = 100
        self.forces["Stop"] = contact(touch=True)
        self.forces["Stock"] = contact(pinch=True, support=np.zeros((2, 3)))
        self.relative["Stock"] = pose(-50, 170, 47)
        self.assertTrue(self.advance().metrics["lifted"])
        self.forces["Stop"] = contact()
        self.forces["Stock"] = contact(support=[[0., 0., .28], [0., 0., 0.]])
        self.relative["Stock"] = pose(-32, 59, 24)
        self.assertFalse(self.advance(130).success)  # No contact with the jaw.
        self.forces["Stock"] = contact(support=[[0., 0., .28], [-.02, 0., 0.]])
        self.assertTrue(self.advance().metrics["seated"])
        self.forces["Stock"] = contact(support=np.zeros((2, 3)))
        self.assertTrue(self.advance(130).success)  # Valid sleeping support.
        for stock in (pose(-32, 59, 26), pose(-32, 82, 24), pose(-32, 59, 24, yaw=4),
                      pose(-32, 59, 24, yaw=90), pose(-32, 59, 24, roll=30), pose(-34, 59, 24)):
            with self.subTest(stock=stock):
                self.relative["Stock"] = stock
                self.assertFalse(self.advance().success)
        for yaw in (0, 180):
            for roll in (0, 90, 180, 270):
                self.assertEqual(set_length_stop.seating(0, pose(-32, 59, 24, yaw=yaw, roll=roll),
                                                       task.config.success)[:2], (True, True))
        self.relative["Stock"] = pose(-32, 59, 24)
        self.forces["Stock"] = contact(support=[[0., 0., .28], [-.02, 0., 0.]])
        task.datum_mm = 80
        self.assertFalse(self.advance(130).success)
        task.datum_mm = 100
        task._lifted = False
        self.assertFalse(self.advance(130).success)
