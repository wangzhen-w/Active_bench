"""Photometry, reach of the field of view, and pan/settle conditions for the gallery."""

from importlib.util import find_spec
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation
import torch

from tasks.core.base_task import local_frame
from tasks.core.contact_sensors import ContactState
from tasks.definitions.aim_spotlight import ORDERS, PRINTS, layout
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.layouts.factors import assert_factors

TASK = "aim_spotlight"
USD = unittest.skipUnless(find_spec("pxr"), "Run via scripts/usd_python.sh")


class GalleryTests(unittest.TestCase):
    def test_hanging_orders_and_lamp_directions(self):
        seeds = seeds_for(TASK)
        assert_factors(self, map(layout, seeds),
                       range(6), (-12.5, 12.5))

    @USD
    def test_all_three_prints_are_above_the_initial_views(self):
        from pxr import Usd, UsdGeom

        from env.environment import Environment
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        env = Environment()
        task = load_task(TASK)
        stage = env.compose(Usd.Stage.CreateInMemory(), limits=task.config.scene_limits)
        chain = offline_chains()["C"]
        cache = UsdGeom.XformCache()
        cameras = {}
        for name in ("cam_left_wrist", "cam_right_wrist", "cam_head"):
            sensor = env.cameras.get_camera(stage, name)
            pose = np.asarray(cache.GetLocalToWorldTransform(sensor.GetPrim())).T
            field = np.array([sensor.GetHorizontalApertureAttr().Get(), sensor.GetVerticalApertureAttr().Get()])
            cameras[name] = pose, 2*sensor.GetFocalLengthAttr().Get()/field
        def project(pose, scale):
            points = np.linalg.solve(pose, np.asarray(corners).T).T
            self.assertTrue((points[:, 2] < 0).all())
            return points[:, :2] / -points[:, 2:3] * scale

        for seed in seeds_for(TASK):
            with self.subTest(seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                cache = UsdGeom.XformCache()
                views = load_views(TASK, seed, chain)
                for tag in ("find sailboat", "check spotlight"):
                    pose = chain.fk(np.asarray(views[tag]["q"][-1]))
                    pose[:3, 3] = (pose[:3, 3] + [0, 0, TABLE_HEIGHT]) / 1000
                    cameras[tag] = pose, cameras["cam_head"][1]
                corners = []
                for artwork in PRINTS:
                    prim = task.device.GetChild(artwork).GetChild("Print")
                    pose = np.asarray(cache.GetLocalToWorldTransform(prim)).T
                    for y, z in product((-.066, .066), (-.087, .087)):
                        corners.append(pose @ [0., y, z, 1.])
                for name, (pose, scale) in cameras.items():
                    visible = project(pose, scale)
                    if name.startswith("cam_"):
                        self.assertGreater(visible[:, 1].min(), 1., name)
                    else:
                        self.assertLess(abs(visible).max(), .98, name)

    @USD
    def test_three_supported_stands_with_separate_ballast_and_clear_frames(self):
        from pxr import Usd, UsdGeom, UsdPhysics

        task = load_task(TASK)
        for seed in seeds_for(TASK):
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
            frames = []
            for name in ORDERS[layout(seed)[0]]:
                stand = task.device.GetChild(name)
                self.assertTrue(stand.HasAPI(UsdPhysics.RigidBodyAPI))
                self.assertGreater(UsdPhysics.MassAPI(stand).GetMassAttr().Get(), 1.)
                footprint = cache.ComputeWorldBound(stand.GetChild("Visuals").GetChild("RubberFeet"))
                self.assertAlmostEqual(footprint.ComputeAlignedRange().GetMin()[2], .76504, places=6)
                # Along the load path there must be no air gap between successive parts.
                chain = ["RubberFeet", "Deck", "Top", "Flange", "Upright", "Clamp", "Stem", "Bracket"]
                boxes = []
                for key in chain:
                    part = stand.GetChild("Visuals").GetChild(key)
                    boxes.append(cache.ComputeLocalBound(part).ComputeAlignedRange())
                print_frame = stand.GetChild("Print")
                backing = print_frame.GetChild("Visuals").GetChild("Backing")
                boxes.append(cache.ComputeRelativeBound(backing, stand).ComputeAlignedRange())
                for a, b in zip(boxes, boxes[1:]):
                    delta = np.maximum(a.GetMin(), b.GetMin()) - np.minimum(a.GetMax(), b.GetMax())
                    self.assertLess(delta.max(), 1e-6)
                frames.append(local_frame(task.device, name))
            for left, right in zip(frames, frames[1:]):
                # Project both inner frame edges on the common separating axis.
                a = left @ np.array([-.003, -.083, .534, 1.])
                b = right @ np.array([-.003, .083, .534, 1.])
                axis = (left[:3, 1] + right[:3, 1])/2
                self.assertGreater((a-b)[:3] @ axis, .004)

    @USD
    def test_pan_is_passive_and_the_light_is_coaxial_with_the_rim(self):
        from pxr import Usd, UsdGeom, UsdLux, UsdPhysics

        task = load_task(TASK)
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=45)
        head = task.device.GetChild("Head")
        pan = UsdPhysics.RevoluteJoint(task.device.GetChild("Pan"))
        self.assertEqual(pan.GetAxisAttr().Get(), "Z")
        self.assertEqual(pan.GetBody1Rel().GetTargets(), [head.GetPath()])
        drive = UsdPhysics.DriveAPI.Get(pan.GetPrim(), "angular")
        self.assertEqual(drive.GetStiffnessAttr().Get(), 0.)
        self.assertGreater(drive.GetDampingAttr().Get(), 0.)
        source = head.GetChild("Emitter")
        self.assertTrue(source.IsA(UsdLux.SphereLight))
        self.assertGreater(UsdLux.SphereLight(source).GetIntensityAttr().Get(), 0.)
        rim = UsdGeom.Mesh(head.GetChild("Visuals").GetChild("Rim"))
        points = np.asarray(rim.GetPointsAttr().Get())
        emitter = local_frame(head, "Emitter")
        pupil = (points - emitter[:3, 3]) @ emitter[:3, :3]
        self.assertTrue((pupil[:, 2] < 0.).all())
        np.testing.assert_allclose(pupil.mean(axis=0)[:2], [0, 0], atol=1e-6)
        self.assertAlmostEqual(np.linalg.norm(pupil[:, :2], axis=1).min(), .0105, places=5)


@USD
class ScoringTests(unittest.TestCase):
    def reset(self, seed):
        from pxr import Usd, UsdGeom

        self.stage = Usd.Stage.CreateInMemory()
        self.task = task = load_task(TASK)
        task.setup(self.stage, seed=seed)
        self.angles = {}
        for name in PRINTS:
            pose = local_frame(task.device, name)
            self.angles[name] = np.degrees(np.arctan2(pose[1, 3], pose[0, 3]))
        cache = UsdGeom.XformCache()
        self.frames, self.data = {}, {}
        for link in task.links:
            pose = np.asarray(cache.GetLocalToWorldTransform(task.device.GetChild(link))).T
            self.data[link] = SimpleNamespace(root_lin_vel_w=torch.zeros(1, 3), root_ang_vel_w=torch.zeros(1, 3))
            self.place(link, pose)
        scene = SimpleNamespace(rigid_objects={"/World/Gallery/"+k: SimpleNamespace(data=v)
                                               for k, v in self.data.items()})
        self.sim = SimpleNamespace(scene=scene, physics_steps=0, settings=SimpleNamespace(dt=.01, decimation=1))
        with patch("tasks.core.instrument_task.Contacts", side_effect=lambda *_: SimpleNamespace()):
            task.reset(self.sim)

    def place(self, link, pose):
        self.frames[link] = pose
        x, y, z, w = Rotation.from_matrix(pose[:3, :3]).as_quat()
        self.data[link].root_link_pose_w = torch.tensor([[*pose[:3, 3], w, x, y, z]])

    def pan(self, angle):
        pose = self.frames["Head"].copy()
        pose[:3, :3] = Rotation.from_euler("z", angle, degrees=True).as_matrix()
        self.place("Head", pose)

    def tick(self, n=1, touch=None):
        for name, sensor in self.task._contacts.items():
            sensor.read = lambda threshold, hit=name == touch: ContactState(np.zeros((0, 3)), hit, hit, not hit)
        for _ in range(n):
            self.sim.physics_steps += 1
            result = self.task.evaluate()
        return result

    def test_only_the_released_sailboat_alignment_scores(self):
        for seed in seeds_for(TASK):
            with self.subTest(seed=seed):
                self.reset(seed)
                self.assertGreater(self.tick().metrics["center_error_mm"], 40)
                goal = self.angles["Sailboat"]
                self.pan(goal)
                self.assertFalse(self.tick(65).success)  # No contact.
                self.assertFalse(self.tick(65, "Head").success)
                for wrong in (self.angles["Mountain"], self.angles["Balloon"]):
                    self.pan(wrong)
                    self.assertFalse(self.tick(65).success)
                self.pan(goal)
                self.assertFalse(self.tick(40).success)
                self.assertFalse(self.tick(touch="Frame").success)
                self.assertFalse(self.tick(40).success)
                result = self.tick(25)
                self.assertTrue(result.success)
                self.assertLess(result.metrics["center_error_mm"], 5.72)
                self.pan(goal+3)
                self.assertFalse(self.tick().success)

    def test_moving_any_stand_is_irreversible(self):
        for link in ("Frame", *PRINTS):
            failure = "instrument_moved" if link == "Frame" else "display_moved"
            self.reset(45)
            previous = self.frames[link]
            shifted = previous.copy()
            shifted[0, 3] += .008
            self.place(link, shifted)
            self.assertEqual(self.tick().failure, failure)
            self.place(link, previous)
            self.pan(self.angles["Sailboat"])
            self.tick(touch="Head")
            self.assertFalse(self.tick(65).success)
