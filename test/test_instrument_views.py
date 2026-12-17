"""Sight lines of the assembled head camera at the expert's inspection stops."""

import unittest

import numpy as np

from tasks.registry import load_task
from test.check_reading_views import LIMITS, face_normal, frame, hold_frames, measure, sight, targets, vertices
from test.demos.kinematics import offline_chains
from test.demos.views import load_views


class InspectionTiming(unittest.TestCase):
    def test_only_include_frames_from_arrival_through_the_start_of_the_next_move(self):
        views = [[5, "read"], [21, "handle"], [40, "check"]]
        self.assertEqual(hold_frames(views, "read", .4, .04, 60), range(15, 22))
        self.assertEqual(hold_frames(views, "check", .4, .04, 60), range(50, 61))
        with self.assertRaisesRegex(ValueError, "found 0"):
            hold_frames(views, "missing", .4, .04, 60)
        with self.assertRaisesRegex(ValueError, "Invalid hold"):
            hold_frames(views, "check", 1.2, .04, 60)

    def test_parallel_camera_axis_can_still_leave_parallax_at_the_mark(self):
        camera = np.eye(4)
        camera[:3, 3] = [10, 0, 100]
        ray, axis = sight(camera, np.zeros(3), np.array([0., 0., 1.]))
        self.assertAlmostEqual(axis, 0.)
        self.assertAlmostEqual(ray, np.degrees(np.arctan(.1)))


class InstrumentViews(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import pxr.Usd  # noqa: F401
        except ImportError as exc:
            raise unittest.SkipTest("Run via scripts/usd_python.sh for USD kinematics") from exc
        cls.head = offline_chains()["C"]

    def stages(self, name):
        from pxr import Usd

        task = load_task(name)
        for seed in task.config.evaluation_seeds:
            with self.subTest(task=name, seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                yield stage

    def test_all_frontal_stops(self):
        for name, (ray_limit, axis_limit) in LIMITS.items():
            plan = load_views(name)
            for stage in self.stages(name):
                points = targets(stage, name)
                self.assertEqual(len(points), 2 if name == "set_timer_dial" else 1)
                for tag, (point, normal) in points.items():
                    camera = self.head.fk(plan[tag]["q"][-1])
                    ray, axis = sight(camera, point, normal)
                    self.assertLess(ray, ray_limit)
                    self.assertLess(axis, axis_limit)

    def test_any_off_axis_frame_in_the_hold_is_detected(self):
        name = "balance_scale"
        tag = "poise and needle"
        plan = load_views(name)[tag]
        arrival = round(plan["t"] / .04)
        poses = np.repeat(self.head.fk(plan["q"][-1])[None], arrival + 10, axis=0)

        def read():
            return list(measure(name, 0, [[0, tag]], .04, poses))

        poses[arrival - 1, 1, 3] += 12  # Still approaching the mark.
        self.assertEqual(read()[0]["frames"], 10)
        poses[arrival + 3, 1, 3] += 12
        with self.assertRaisesRegex(ValueError, f"frame {arrival + 3}: target ray"):
            read()

    def test_clevis(self):
        for stage in self.stages("fit_clevis_pin"):
            base = frame(stage, "Clevis/Frame")
            bore = frame(stage, "Clevis/Lug/Bore")[:3, 3]
            pin = frame(stage, "Clevis/Pin")[:3, 3]
            np.testing.assert_allclose(base[:3, 0], [0, 1, 0], atol=1e-6)
            offset = (bore - pin) @ base[:3, 0]
            self.assertGreater(abs(offset), 8 + 6.5)  # No overlap of the two open discs at reset.

    def test_enclosure_hides_both_the_usb_opening_and_its_mark_until_inspection(self):
        from pxr import UsdGeom
        import trimesh

        home = self.head.fk(self.head.home)[:3, 3]
        views = load_views("insert_usb")
        for stage in self.stages("insert_usb"):
            path = "MiniPC/Visuals/Return"
            faces = UsdGeom.Mesh.Get(stage, "/World/" + path).GetFaceVertexIndicesAttr().Get()
            rim = trimesh.Trimesh(vertices(stage, path), np.asarray(faces).reshape(-1, 3), process=False)
            port = frame(stage, "MiniPC/Port")
            edge = vertices(stage, "MiniPC/Port/Visuals/Shield")
            mouth = edge[np.abs((edge - port[:3, 3]) @ port[:3, 0]) < .01]
            self.assertGreater(len(mouth), 8)
            marks = vertices(stage, "MiniPC/Port/Visuals/Symbol")
            targets = np.vstack((mouth, marks, port[:3, 3]))
            # Test lines to the actual folded shell, including the extremes
            # of the opening. All three bays are inspected in the same order.
            self.assertTrue(rim.ray.intersects_any(targets, home - targets).all())
            for tag in ("back panel", "scan bays", "last bay"):
                eye = self.head.fk(views[tag]["q"][-1])[:3, 3]
                self.assertFalse(rim.ray.intersects_any(targets, eye - targets).any())

    def test_level_timer_and_spindle_orientation(self):
        for stage in self.stages("set_timer_dial"):
            base = frame(stage, "Timer/Frame")
            np.testing.assert_allclose(base[:3, 0], [0, -1, 0], atol=1e-6)
            pads = [vertices(stage, f"Timer/Frame/Visuals/Pad{i}") for i in range(4)]
            self.assertLess(np.ptp([pad[:, 2].min() for pad in pads]), .01)
            dial = vertices(stage, "Timer/Frame/Visuals/Markings")
            normal = face_normal(dial)
            spindle = frame(stage, "Timer/Knob")
            np.testing.assert_allclose(-spindle[:3, 1], normal, atol=.001)
