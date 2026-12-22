"""Rack occupancy, initial occlusion and a supported vertical insertion."""

from itertools import product
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.core.base_task import local_frame
from tasks.definitions.rack_clean_plate import OTHERS, alignment, layout
from tasks.registry import load_task
from test.physics.fixtures import Episode, pose
from test.layouts.bank import seeds_for


NAME = "rack_clean_plate"


class PlateTests(unittest.TestCase):
    def test_vacancy_is_independent_of_the_single_stand(self):
        seeds = seeds_for(NAME)
        self.assertCountEqual(map(layout, seeds), product(range(3), (-18, 0, 18)))

    def test_a_round_plate_may_spin_or_face_either_way(self):
        for yaw in (0, 180):
            matrix = pose(3, 4, 1, yaw=yaw)
            matrix[:3, :3] @= Rotation.from_euler("y", 121, degrees=True).as_matrix()
            np.testing.assert_allclose(alignment(matrix), (5, 1, 0), atol=1e-6)
        self.assertAlmostEqual(alignment(pose(tilt=-12))[-1], 12)


class PlateSceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import pxr.Usd  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Run with scripts/usd_python.sh for USD checks")

    def test_one_empty_slot_and_three_free_plates(self):
        for seed in seeds_for(NAME):
            with self.subTest(seed=seed):
                episode = Episode(NAME, seed)
                task, start = episode.task, episode.start
                slots = [start["Rack"] @ local_frame(task.objects["Rack"], f"Slot{i}") for i in range(3)]
                self.assertEqual(task.slot, layout(seed)[0])
                for name in OTHERS:
                    distances = [np.linalg.norm(start[name][:3, 3] - s[:3, 3]) for s in slots]
                    self.assertLess(min(distances), .0002)
                    slots.pop(int(np.argmin(distances)))
                np.testing.assert_allclose(slots[0], start["Rack"] @ task._seat)
                rest = start["Rest"] @ local_frame(task.objects["Rest"], "Slot0")
                np.testing.assert_allclose(rest, start["CleanPlate"], atol=.0002)

    def test_board_and_cup_hide_the_slots_until_the_overhead_view(self):
        from pxr import Gf, Usd, UsdGeom
        import trimesh

        from env.environment import Environment
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        env = Environment()
        stage = env.compose(Usd.Stage.CreateInMemory())
        task = load_task(NAME)
        task.setup(stage, seed=2)
        cache = UsdGeom.XformCache()
        home = [env.cameras.get_camera(stage, name).GetCamera(0).frustum
                for name in ("cam_head", "cam_left_wrist", "cam_right_wrist")]
        overhead = offline_chains()["C"].fk(load_views(NAME)["plate slots"]["q"][-1])
        self.assertGreater(overhead[2, 2], np.cos(np.radians(15)))
        overhead[2, 3] += TABLE_HEIGHT
        overhead[:3, 3] *= .001
        look = Gf.Frustum(home[0])
        look.SetPositionAndRotationFromMatrix(Gf.Matrix4d(overhead.T.tolist()))

        def mesh(path):
            prim = stage.GetPrimAtPath("/World/" + path)
            shape = UsdGeom.Mesh(prim)
            solid = trimesh.Trimesh(np.asarray(shape.GetPointsAttr().Get()),
                                    np.asarray(shape.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3),
                                    process=False)
            return solid.apply_transform(np.asarray(cache.GetLocalToWorldTransform(prim)).T)

        occluders = ("Board/Visuals/Board", "Rack/Visuals/CutleryCup", "Rack/Visuals/Cuff")
        screen = trimesh.util.concatenate([mesh(p) for p in occluders])

        def blocked(points, camera):
            # Only count intersections between a plate and the optical centre.
            towards = np.asarray(camera.GetPosition()) - points
            hits, indices, _ = screen.ray.intersects_location(points, towards, multiple_hits=False)
            flags = np.zeros(len(points), dtype=bool)
            if len(indices):
                flags[indices] = (np.linalg.norm(hits - points[indices], axis=1)
                                  < np.linalg.norm(towards[indices], axis=1))
            return flags

        plate = trimesh.util.concatenate([mesh("PlateA/Visuals/" + part) for part in ("Rim", "Well")])
        centre = np.asarray(cache.GetLocalToWorldTransform(task.objects["PlateA"]).ExtractTranslation())
        for i in range(3):
            slot = task.objects["Rack"].GetChild(f"Slot{i}")
            point = np.asarray(cache.GetLocalToWorldTransform(slot).ExtractTranslation())
            vertices = plate.vertices - centre + point
            for camera in home:
                inside = [camera.Intersects(Gf.Vec3d(*v)) for v in vertices]
                if any(inside):
                    self.assertTrue(blocked(vertices[inside], camera).all())
            top = vertices[vertices[:, 2] > point[2] + .05]
            self.assertTrue(len(top) and all(look.Intersects(Gf.Vec3d(*v)) for v in top))
            self.assertFalse(blocked(top, look).any())

    def test_same_insertion_only_fits_the_matching_layout(self):
        for seed in (2, 9, 26):
            with self.subTest(seed=seed):
                episode = Episode(NAME, seed)
                episode.hold("CleanPlate", 120)
                rack = episode.task.objects["Rack"]
                middle = episode.start["Rack"] @ local_frame(rack, "Slot1")
                episode.bodies["CleanPlate"].set(middle @ pose(z=33))
                episode.tick()
                episode.bodies["CleanPlate"].set(middle)
                episode.loads["CleanPlate", "Rack"] = .72
                self.assertEqual(episode.wait().success, seed == 2)

    def test_requires_lift_entry_support_release_and_continued_rest(self):
        episode = Episode(NAME, 2)
        target = episode.start["Rack"] @ episode.task._seat
        plate = episode.bodies["CleanPlate"]
        plate.set(target)
        episode.loads["CleanPlate", "Rack"] = .72
        self.assertFalse(episode.wait().success)
        episode.hold("CleanPlate", 120)
        plate.set(target)
        self.assertFalse(episode.wait().success)
        plate.set(target @ pose(z=30))
        self.assertTrue(episode.tick().metrics["entered"])
        plate.set(target)
        episode.fingers["CleanPlate"] = 1
        self.assertFalse(episode.wait().success)
        episode.fingers.clear()
        episode.loads.clear()
        self.assertFalse(episode.wait().success)
        episode.loads["CleanPlate", "Rack"] = .72
        for displacement in (pose(x=8), pose(z=4), pose(tilt=10)):
            plate.set(target @ displacement)
            self.assertFalse(episode.tick().metrics["seated"])
        plate.set(target)
        self.assertTrue(episode.wait().success)
        plate.set(target @ pose(tilt=35))
        self.assertFalse(episode.tick().success)

    def test_toppling_another_plate_or_moving_the_board_is_irreversible(self):
        for name, expected in (("PlateA", "other_plate_moved"), ("Board", "station_moved")):
            episode = Episode(NAME)
            episode.bodies[name].set(episode.start[name] @ pose(tilt=14))
            self.assertEqual(episode.tick().failure, expected)
            episode.bodies[name].set(episode.start[name])
            self.assertEqual(episode.tick().failure, expected)
