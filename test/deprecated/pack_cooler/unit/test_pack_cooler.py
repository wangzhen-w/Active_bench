"""A change of viewpoint resolves which gap reaches the bottom of the picnic cooler."""

import unittest
from importlib.util import find_spec
from itertools import product
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import torch
from scipy.spatial.transform import Rotation

from tasks.core.contact_sensors import ContactState
from tasks.definitions import pack_cooler
from tasks.registry import load_task
from test.demos.kinematics import TABLE_HEIGHT, offline_chains
from test.demos.views import load_views
from test.layouts.bank import seeds_for


def pose(x=0., y=0., z=0., *, yaw=0., tilt=0.):
    frame = np.eye(4)
    frame[:3, 3] = np.array([x, y, z]) / 1000
    frame[:3, :3] = Rotation.from_euler("zx", [yaw, tilt], degrees=True).as_matrix()
    return frame


class LayoutTests(unittest.TestCase):
    def test_independent_snack_lunch_and_pack_positions(self):
        seeds = seeds_for("pack_cooler")
        sides = ("left", "right")
        self.assertCountEqual([pack_cooler.layout(seed) for seed in seeds], product(sides, sides, (-42, 42)))

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_snack_is_hidden_by_near_wall_until_looking_over_rim(self):
        from pxr import Usd, UsdGeom

        task = load_task("pack_cooler")
        camera = offline_chains()["C"]
        look = load_views("pack_cooler")["over the cooler"]
        corners = np.array(list(product((-49, 49), (-10, 10), (0, 24), (1000,)))).T
        for seed in seeds_for("pack_cooler"):
            with self.subTest(seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                objects = {name: np.array(UsdGeom.Xformable(prim).GetLocalTransformation()).T
                           for name, prim in task.objects.items()}
                snack, lunch, offset = pack_cooler.layout(seed)
                self.assertEqual(objects["Snack"][1, 3] > 0, snack == "left")
                self.assertEqual(objects["Bento"][1, 3] > 0, lunch == "left")
                self.assertAlmostEqual(objects["IcePack"][1, 3] * 1000, offset)
                floor = objects["Cooler"] @ task._floor
                box = (np.linalg.solve(floor, objects["Snack"]) @ corners)[:3]
                self.assertEqual(np.ptp(box[:2], axis=1).argmax(), 0 if snack == "left" else 1)
                # Intersect each sightline with the plane of the lip. Initially all
                # corners project beyond the same wall, even on the shorter edge.
                for q, visible in ((camera.home, False), (np.array(look["q"][-1]), True)):
                    position = camera.fk(q)[:3, 3] + [0, 0, TABLE_HEIGHT]
                    eye = np.linalg.solve(floor, np.r_[position, 1000])[:3, None]
                    rim = box + (eye - box) * (140 - box[2]) / (eye[2] - box[2])
                    if visible:
                        self.assertLess(abs(rim[:2]).max(), 88)
                    else:
                        self.assertTrue((rim[0].max() < -88) or (rim[1].min() > 88))

    def test_whole_pack_must_fit_cap_up_with_base_on_floor(self):
        limits = load_task("pack_cooler").config.success
        for goal in (pose(5, 69), pose(-69, 0, yaw=-90), pose(0, 70, yaw=180)):
            self.assertTrue(pack_cooler.packed(goal, limits)[0])
        for miss in (pose(0, 79), pose(0, 69, yaw=90), pose(-69, 0, z=4, yaw=90),
                     pose(0, 69, tilt=5), pose(tilt=180)):
            self.assertFalse(pack_cooler.packed(miss, limits)[0])
        fits, metrics = pack_cooler.packed(pose(0, 69, z=24), limits)
        self.assertFalse(fits)
        self.assertAlmostEqual(metrics["headroom_mm"], -6)


class ScoringTests(unittest.TestCase):
    """Drive the scorer with measured poses and independent support and robot contacts."""

    def setUp(self):
        task = self.task = load_task("pack_cooler")
        task.objects = task.config.objects
        task._floor = pose(z=14)
        self.bodies = {}
        for name, spec in task.objects.items():
            data = SimpleNamespace(root_lin_vel_w=torch.zeros(1, 3), root_ang_vel_w=torch.zeros(1, 3))
            start = pose(*(np.array(spec.position) * 1000), yaw=spec.yaw)
            self.bodies[name] = SimpleNamespace(data=data, pose=start)
        scene = SimpleNamespace(rigid_objects={"/World/" + k: v for k, v in self.bodies.items()})
        self.sim = SimpleNamespace(scene=scene, physics_steps=0, settings=SimpleNamespace(dt=.004, decimation=1))
        self.item = self.bodies["IcePack"]
        self.goal = self.bodies["Cooler"].pose @ task._floor @ pose(-69, 0, yaw=-90)
        self.enterContext(patch.object(pack_cooler, "body_pose", lambda b: b.pose.copy()))
        self.enterContext(patch.object(pack_cooler, "Contacts", side_effect=lambda *args: Mock()))
        task.reset(self.sim)

    def tick(self, *, pinched=False, support=0., touching=None, repeat=1):
        for name, view in self.task._contacts.items():
            grasp = name == "IcePack" and pinched
            touched = grasp or name == touching
            forces = np.array([[0., 0., support if name == "IcePack" else 0.]])
            view.read.return_value = ContactState(forces, touched, grasp, not touched)
        for _ in range(repeat):
            self.sim.physics_steps += 1
            result = self.task.evaluate()
        return result

    def test_supported_release_after_real_lift(self):
        self.item.pose = self.goal
        self.assertFalse(self.tick(support=1.6, repeat=130).success)
        self.item.pose = pose(z=100) @ self.goal
        self.assertFalse(self.tick(touching="IcePack").metrics["lifted"])
        self.assertTrue(self.tick(pinched=True).metrics["lifted"])
        self.item.pose = self.goal
        self.assertFalse(self.tick(pinched=True, support=1.6).metrics["released"])
        self.assertFalse(self.tick(repeat=130).success)
        self.assertFalse(self.tick(support=1.6, repeat=125).success)
        self.assertTrue(self.tick().success)
        self.assertFalse(self.tick(touching="Bento").success)

    def test_moving_food_or_cooler_even_temporarily_fails(self):
        for name, failure in (("Cooler", "cooler_moved"), ("Snack", "food_moved"),
                              ("SodaA", "food_moved"), ("SodaB", "food_moved"), ("Bento", "food_moved")):
            with self.subTest(name=name):
                self.task.reset(self.sim)
                body = self.bodies[name]
                start = body.pose
                body.pose = pose(x=10) @ start
                self.assertEqual(self.tick().failure, failure)
                body.pose = start
                self.assertEqual(self.tick().failure, failure)
