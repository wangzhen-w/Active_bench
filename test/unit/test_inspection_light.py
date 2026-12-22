"""Trace the viewed reflections back to the diffuser on the desk."""

from importlib.util import find_spec
import json
from pathlib import Path
import unittest

import numpy as np

from env.environment import Environment
from tasks.registry import load_task
from test.demos.kinematics import TABLE_HEIGHT, offline_chains


def reflects(light, frame, eye, point):
    """Intersect the reflected eye ray with a finite, one-sided USD area light."""
    rotation = frame[:3, :3]
    pos = rotation.T @ (point - frame[:3, 3])
    direction = rotation.T @ ((point - eye) * [1, 1, -1])
    if pos[2] >= 0 or direction[2] <= 0:
        return False
    x, y, _ = pos - direction * pos[2] / direction[2]
    return 2*abs(x) <= light.GetWidthAttr().Get() and 2*abs(y) <= light.GetHeightAttr().Get()


@unittest.skipUnless(find_spec("pxr"), "Use scripts/usd_python.sh to load the assembled scene")
class InspectionLightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pxr import Usd, UsdGeom, UsdLux

        task = load_task("mark_surface_defect")
        cls.stage = stage = Usd.Stage.CreateInMemory()
        Environment().compose(stage, limits=task.config.scene_limits)
        task.setup(stage, seed=0)
        cls.lamp = task.objects["Lamp"]
        cls.strip = UsdLux.RectLight(cls.lamp.GetChild("Strip"))
        cache = UsdGeom.XformCache()
        cls.lights = [(UsdLux.RectLight(p), np.asarray(cache.GetLocalToWorldTransform(p)).T)
                      for p in stage.Traverse() if p.IsA(UsdLux.RectLight)]
        cls.camera = offline_chains()["C"]

    def eye(self, joints):
        pose = self.camera.fk(joints)
        pose[:3, 3] = (pose[:3, 3] + [0, 0, TABLE_HEIGHT]) / 1000
        return pose

    def test_product_is_weighted_and_diffuser_faces_initial_camera(self):
        from pxr import UsdGeom, UsdPhysics

        self.assertTrue(self.lamp.HasAPI(UsdPhysics.RigidBodyAPI))
        self.assertGreater(UsdPhysics.MassAPI(self.lamp).GetMassAttr().Get(), .8)
        collision = self.lamp.GetChild("Collision")
        for part in ("Head", "Upright", "Ballast", "Pad0", "Pad1", "Pad2", "Pad3"):
            self.assertTrue(collision.GetChild(part).HasAPI(UsdPhysics.CollisionAPI))
        self.assertGreater(self.strip.GetIntensityAttr().Get(), 0)
        diffuser = self.lamp.GetChild("Visuals").GetChild("Diffuser")
        points = np.asarray(UsdGeom.Mesh(diffuser).GetPointsAttr().Get())
        cache = UsdGeom.XformCache()
        local = np.asarray(cache.ComputeRelativeTransform(diffuser, self.lamp)[0]).T
        source = np.asarray(cache.ComputeRelativeTransform(self.strip.GetPrim(), self.lamp)[0]).T
        transform = np.linalg.solve(source, local)
        cloud = points @ transform[:3, :3].T + transform[:3, 3]
        self.assertAlmostEqual(cloud[:, 2].min(), .002, places=5)
        half = np.array([self.strip.GetWidthAttr().Get(), self.strip.GetHeightAttr().Get()]) / 2
        self.assertTrue(np.all(np.abs(cloud[:, :2]).max(axis=0) > half))
        pose = self.eye(self.camera.home)
        frame = np.asarray(cache.GetLocalToWorldTransform(self.strip.GetPrim())).T
        self.assertLess(np.dot(frame[:3, 2], pose[:3, 3]-frame[:3, 3]), 0)
        sensor = UsdGeom.Camera(next(p for p in self.stage.Traverse() if p.GetName() == "cam_head"))
        field = np.array([sensor.GetHorizontalApertureAttr().Get(), sensor.GetVerticalApertureAttr().Get()])
        field /= 2 * sensor.GetFocalLengthAttr().Get()
        image = np.linalg.solve(pose, frame)
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            x, y, z, _ = image @ [sx * half[0], sy * half[1], 0, 1]
            self.assertTrue(np.all(np.abs([x, y]) < -z * field))

    def test_only_the_desk_lamp_sweeps_across_the_polished_faces(self):
        from pxr import Usd, UsdGeom

        bounds = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
        faces = []
        for prim in self.stage.Traverse():
            if prim.GetName() == "Coupon":
                box = bounds.ComputeWorldBound(prim).ComputeAlignedRange()
                x, y, _ = box.GetMidpoint()
                faces.append(np.array([x, y, box.GetMax()[2]]))
        faces.sort(key=lambda p: -p[1])
        self.assertEqual(len(faces), 3)
        path = Path(__file__).parents[1] / "demos" / "paths.json"
        sweep = json.loads(path.read_text())["mark_surface_defect"]
        shots = [self.camera.home] + [np.asarray(v["q"][-1]) for v in sweep if not v.get("track")]
        for index, joints in enumerate(shots):
            eye = self.eye(joints)[:3, 3]
            for tile, centre in enumerate(faces):
                with self.subTest(shot=index, tile=tile):
                    hits = [light.GetPath() for light, frame in self.lights if reflects(light, frame, eye, centre)]
                    self.assertEqual(hits, [self.strip.GetPath()] if index == tile + 1 else [])
