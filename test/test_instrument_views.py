"""Sight lines of the assembled head camera at the expert's inspection stops."""

import unittest

import numpy as np

from tasks.registry import load_task
from test.check_reading_views import (
    LIMITS, check_usb_bays, face_normal, frame, hold_frames, measure, sight, targets, vertices,
)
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


def visible_solid(stage, root, parts):
    """Concatenate visible triangles in table coordinates for occlusion checks."""
    from pxr import UsdGeom
    import trimesh

    pieces = []
    for part in parts:
        path = f"{root}/Visuals/{part}"
        faces = UsdGeom.Mesh.Get(stage, "/World/" + path).GetFaceVertexIndicesAttr().Get()
        pieces.append(trimesh.Trimesh(vertices(stage, path), np.asarray(faces).reshape(-1, 3), process=False))
    return trimesh.util.concatenate(pieces)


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

    def test_instruments_rest_on_open_monitor_stands(self):
        from pxr import Usd, UsdPhysics

        for name in ("balance_scale", "set_dosing_volume", "reset_service_panel"):
            device = load_task(name).config.device
            for stage in self.stages(name):
                stand = stage.GetPrimAtPath("/World/Riser")
                self.assertTrue(stand.HasAPI(UsdPhysics.RigidBodyAPI))
                deck = vertices(stage, "Riser/Collision/Shelf")
                top = deck[:, 2].max()
                self.assertAlmostEqual(top, 90., delta=.1)
                feet = vertices(stage, f"{device}/Frame/Visuals/RubberFeet")
                self.assertAlmostEqual(feet[:, 2].min(), top, delta=.1)
                self.assertTrue(np.all(feet[:, :2] > deck[:, :2].min(0)))
                self.assertTrue(np.all(feet[:, :2] < deck[:, :2].max(0)))
                # The central 300 mm opening below the shelf must have no hidden collider.
                mid = frame(stage, "Riser")[1, 3]
                for prim in Usd.PrimRange(stand):
                    if prim.HasAPI(UsdPhysics.CollisionAPI) and prim.GetName() != "Shelf":
                        part = vertices(stage, str(prim.GetPath()).removeprefix("/World/"))
                        self.assertTrue(part[:, 1].max() < mid - 150 or part[:, 1].min() > mid + 150)

    def test_clevis(self):
        from pxr import UsdShade

        eye = self.head.fk(load_views("fit_clevis_pin")["offset bore"]["q"][-1])[:3, 3]
        for stage in self.stages("fit_clevis_pin"):
            base = frame(stage, "Clevis/Frame")
            bore = frame(stage, "Clevis/Lug/Bore")[:3, 3]
            pin = frame(stage, "Clevis/Pin")[:3, 3]
            np.testing.assert_allclose(frame(stage, "Clevis")[:2, 3], 0., atol=1e-6)
            np.testing.assert_allclose(base[:3, 0], [0, 1, 0], atol=1e-6)
            offset = (bore - pin) @ base[:3, 0]
            self.assertGreater(abs(offset), 8 + 6.5)  # No overlap of the two open discs at reset.

            pipe = stage.GetPrimAtPath("/World/Clevis/Pin/Visuals/LightPipe")
            material = UsdShade.MaterialBindingAPI(pipe).ComputeBoundMaterial()[0]
            emission = material.ComputeSurfaceSource()[0].GetInput("emissiveColor").Get()
            self.assertTrue(np.all(np.asarray(emission) > 0))
            # The same physical slide must mask the diffusing core at reset
            # and expose it when the bores coincide. Sample the centre and rim.
            slide = visible_solid(stage, "Clevis/Lug", ("Tongue", "TongueLiner", "Witness"))
            light = vertices(stage, "Clevis/Pin/Visuals/LightPipe")
            face = light[(light - pin) @ base[:3, 1] > -.01]
            self.assertGreater(len(face), 4)
            origins = np.vstack([pin, face])
            rays = eye - origins
            self.assertTrue(slide.ray.intersects_any(origins, rays).all())
            slide.apply_translation(-offset * base[:3, 0])
            self.assertFalse(slide.ray.intersects_any(origins, rays).any())

    def test_usb_port_is_hidden_by_the_case_until_the_overhead_inspection(self):
        home = self.head.fk(self.head.home)
        view = self.head.fk(load_views("insert_usb")["back panel"]["q"][-1])
        for stage in self.stages("insert_usb"):
            body = frame(stage, "MiniPC")
            np.testing.assert_allclose(body[:3, 0], [1, 0, 0], atol=1.e-6)
            self.assertTrue(np.all(body[:2, 3] > 0))
            port = frame(stage, "MiniPC/Port")
            edge = vertices(stage, "MiniPC/Port/Visuals/Shield")
            mouth = edge[np.abs((edge - port[:3, 3]) @ port[:3, 0]) < .01]
            self.assertGreater(len(mouth), 8)
            symbol = vertices(stage, "MiniPC/Port/Visuals/Symbol")
            targets = np.vstack((mouth, symbol, port[:3, 3]))
            case = visible_solid(stage, "MiniPC", ("Chassis", "ExhaustGrille", "RearPanel", "MainBoard"))
            self.assertTrue(case.ray.intersects_any(targets, home[:3, 3] - targets).all())
            self.assertFalse(case.ray.intersects_any(targets, view[:3, 3] - targets).any())
            width, height = check_usb_bays(stage, view[None])
            self.assertGreaterEqual(width, 64)
            self.assertGreaterEqual(height, 12)
            with self.assertRaisesRegex(ValueError, "rear of the case"):
                check_usb_bays(stage, np.stack([view, home]))
            clipped = view.copy()
            clipped[1, 3] += 30.
            with self.assertRaisesRegex(ValueError, "Clipped rear bay"):
                check_usb_bays(stage, clipped[None])
            distant = view.copy()
            distant[2, 3] += 80.
            with self.assertRaisesRegex(ValueError, "narrower"):
                check_usb_bays(stage, np.stack([view, distant]))
            grazing = view.copy()
            grazing[0, 3] = port[0, 3] + 5.
            with self.assertRaisesRegex(ValueError, "shallower"):
                check_usb_bays(stage, np.stack([view, grazing]))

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
