"""Balanced layouts, USD assemblies and scoring boundaries of the stockroom tasks."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from tasks.core.contact_sensors import ContactState
from tasks.definitions import mount_spool
from tasks.registry import load_task
from test.physics.fixtures import Body, pose

TASKS = ("mount_spool",)
USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class LayoutTests(unittest.TestCase):
    def test_limits(self):
        data = load_task("mount_spool").config.model_dump()
        data["success"]["radial_mm"] = 3.1
        with self.assertRaises(ValueError):
            mount_spool.SpoolConfig.model_validate(data)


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
        module = "tasks.core.transfer_task"
        with patch(module + ".Contacts", return_value=self):
            task.reset(self.sim)
        self.item = self.bodies[task.item]
        frame = "_seat"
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
    def test_displacing_a_protected_object_latches_failure(self):
        for name in TASKS:
            for which in ("station", "other"):
                bench = Bench(name)
                task = bench.task
                key = task.station if which == "station" else next(
                    k for k in task.objects if k not in (task.item, task.station))
                bench.bodies[key].set(bench.start[key] @ pose(yaw=50))
                expected = "station_moved" if which == "station" else "other_item_moved"
                self.assertEqual(bench.tick().failure, expected)
                bench.bodies[key].set(bench.start[key])
                self.assertEqual(bench.tick().failure, expected)
