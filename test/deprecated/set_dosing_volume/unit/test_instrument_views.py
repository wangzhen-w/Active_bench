"""Sight lines of the assembled head camera at the expert's inspection stops."""

import unittest

import numpy as np

from tasks.registry import load_task
from test.checks.check_reading_views import (
    LIMITS,
    check_usb_bays,
    face_normal,
    frame,
    hold_frames,
    measure,
    sight,
    targets,
    vertices,
    visible_solid,
)
from test.demos.kinematics import offline_chains
from test.demos.views import load_views
from test.layouts.bank import seeds_for


class InspectionTiming(unittest.TestCase):
    def test_only_include_frames_from_arrival_through_the_start_of_the_next_move(self):
        views = [[5, "read"], [21, "handle"], [40, "check"]]
        self.assertEqual(hold_frames(views, "read", .4, .04, 60), range(15, 22))
        self.assertEqual(hold_frames(views, "read", .415, .04, 120, stride=2), range(30, 43))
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
        for seed in seeds_for(name):
            with self.subTest(task=name, seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                self.seed = seed
            yield stage

    def test_all_frontal_stops(self):
        for name, (ray_limit, axis_limit) in LIMITS.items():
            for stage in self.stages(name):
                plan = load_views(name, self.seed, self.head)
                points = targets(stage, name, self.seed)
                self.assertEqual(len(points), 2 if name == "set_timer_dial" else 1)
                for tag, (point, normal) in points.items():
                    camera = self.head.fk(plan[tag]["q"][-1])
                    ray, axis = sight(camera, point, normal)
                    self.assertLess(ray, ray_limit)
                    self.assertLess(axis, axis_limit)

    def test_any_off_axis_frame_in_the_hold_is_detected(self):
        name = "balance_scale"
        tag = "poise and needle"
        plan = load_views(name, 0, self.head)[tag]
        arrival = round(plan["t"] / .04)
        poses = np.repeat(self.head.fk(plan["q"][-1])[None], arrival + 10, axis=0)

        def read():
            return list(measure(name, 0, [[0, tag]], .04, poses))

        poses[arrival - 1, 1, 3] += 12  # Still approaching the mark.
        self.assertEqual(read()[0]["frames"], 10)
        poses[arrival + 3, 1, 3] += 12
        with self.assertRaisesRegex(ValueError, f"frame {arrival + 3}: target ray"):
            read()

    def test_the_gram_numbers_clear_the_poise_and_gauge_housing(self):
        from pxr import Usd
        from scipy.spatial.transform import Rotation

        from tasks.definitions.balance_scale import placement

        task = load_task("balance_scale")
        seeds = seeds_for("balance_scale")
        # Check the nearest and farthest sightlines, including both mechanical
        # limits. All number contours sit below the longest tick (7 mm).
        for seed in (min(seeds, key=placement), max(seeds, key=placement)):
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            plan = load_views("balance_scale", seed, self.head)
            eye = self.head.fk(plan["poise and needle"]["q"][-1])[:3, 3]
            beam = frame(stage, "Scale/Beam")
            marks = vertices(stage, "Scale/Beam/Visuals/Graduations")
            local = (marks - beam[:3, 3]) @ beam[:3, :3]
            height = local @ [0., np.sin(np.radians(35)), np.cos(np.radians(35))]
            glyphs = local[height < height.max() - 8.5]
            self.assertGreater(len(glyphs), 100)
            housing = visible_solid(stage, "Scale/Frame", (
                "NearCheek", "FarCheek", "Upright0", "Journal0", "Hood", "Back", "Sill",
            ))
            slider = visible_solid(stage, "Scale/Poise", ("Sleeve", "Index", "Grip", "GripPads"))
            slider.apply_transform(np.linalg.inv(frame(stage, "Scale/Poise")))
            for angle in (-3.5, 0., 3.5):
                rotation = beam[:3, :3] @ Rotation.from_euler("y", angle, degrees=True).as_matrix()
                world = glyphs @ rotation.T + beam[:3, 3]
                self.assertFalse(housing.ray.intersects_any(world, eye-world).any())
                lens = (eye - beam[:3, 3]) @ rotation
                for x in (31, 40, 79, 107, 120, 148):
                    with self.subTest(seed=seed, pitch=angle, slide=x):
                        origins = glyphs - [x, 0, -17]
                        self.assertFalse(slider.ray.intersects_any(origins, lens-glyphs).any())

    def test_the_balance_inspection_resolves_both_stamps_at_both_stops(self):
        from scipy.spatial.transform import Rotation

        from env.camera.config import load_config

        sensor = load_config().cameras["cam_head"]
        half = np.asarray(sensor.resolution) / 2
        focal = half / np.tan(np.radians(sensor.fov) / 2)
        for stage in self.stages("balance_scale"):
            plan = load_views("balance_scale", self.seed, self.head)
            lens = self.head.fk(plan["brass weights"]["q"][-1])
            beam = frame(stage, "Scale/Beam")
            for pitch in (-3.5, 0., 3.5):
                with self.subTest(seed=self.seed, pitch=pitch):
                    swing = Rotation.from_rotvec(beam[:3, 1] * np.radians(pitch))

                    def project(name, part):
                        points = vertices(stage, f"Scale/{name}/Visuals/{part}")
                        world = beam[:3, 3] + swing.apply(points - beam[:3, 3])
                        local = (world - lens[:3, 3]) @ lens[:3, :3]
                        self.assertTrue(np.all(local[:, 2] < 0))
                        pixels = focal * local[:, :2] / -local[:, 2:]
                        self.assertTrue(np.all(abs(pixels) < half))
                        return pixels[:, 1]

                    # Even two 50 g weights must have distinct silhouettes.
                    self.assertLess(project("Weight", "Body").max(), project("RearWeight", "Body").min())
                    for name in ("Weight", "RearWeight"):
                        self.assertGreater(np.ptp(project(name, "Stamp")), 10.)

    def test_the_green_band_and_half_degree_ticks_match_the_pointer_sweep(self):
        from pxr import Usd
        from scipy.spatial.transform import Rotation

        task = load_task("balance_scale")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        beam = frame(stage, "Scale/Beam")
        band = vertices(stage, "Scale/Frame/Visuals/Neutral")
        needle = vertices(stage, "Scale/Beam/Visuals/Needle")
        along = needle @ beam[:3, 0]
        tip = needle[np.isclose(along, along.max())].mean(axis=0)
        # The pointer sweeps vertically. Compare its centre to the edges
        # projected onto the tilted dial, including the arc of the moving tip.
        up = np.cross(face_normal(band), beam[:3, 0])
        width = np.ptp(band @ up)
        self.assertGreater(width, 4.)
        for sign in (-1, 0, 1):
            pitch = np.radians(sign*task.config.success.level_deg)
            swing = Rotation.from_rotvec(beam[:3, 1]*pitch)
            point = beam[:3, 3] + swing.apply(tip-beam[:3, 3])
            self.assertAlmostEqual((point-band.mean(axis=0)) @ up, -sign*width/2, delta=.015)
        ticks = vertices(stage, "Scale/Frame/Visuals/Ticks")
        positions = np.sort((ticks - band.mean(axis=0)) @ up)
        edges = positions[np.r_[True, np.diff(positions) > .01]]
        centres = edges.reshape(-1, 2).mean(axis=1)
        angles = np.arange(-7, 8) / 2
        sweep = Rotation.from_rotvec(-np.radians(angles[:, None]) * beam[:3, 1])
        tips = beam[:3, 3] + sweep.apply(tip - beam[:3, 3])
        np.testing.assert_allclose(centres, (tips - band.mean(axis=0)) @ up, atol=.01)

    def test_instruments_rest_on_open_monitor_stands(self):
        from pxr import Usd, UsdPhysics

        for name in ("balance_scale", "set_dosing_volume"):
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

        for stage in self.stages("fit_clevis_pin"):
            plan = load_views("fit_clevis_pin", self.seed, self.head)
            eye = self.head.fk(plan["offset bore"]["q"][-1])[:3, 3]
            base = frame(stage, "Clevis/Frame")
            bore = frame(stage, "Clevis/Lug/Bore")[:3, 3]
            pin = frame(stage, "Clevis/Pin")[:3, 3]
            self.assertTrue(np.all(np.abs(frame(stage, "Clevis")[:2, 3]) <= (15., 36.)))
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

    def test_usb_port_is_hidden_by_the_case_until_the_rear_inspection(self):
        from pxr import Usd, UsdGeom

        from env.environment import Environment
        from test.demos.kinematics import table

        env = Environment()
        scene = env.compose(Usd.Stage.CreateInMemory())
        wrists = []
        for name in ("cam_left_wrist", "cam_right_wrist"):
            lens = env.cameras.get_camera(scene, name)
            camera = table(np.asarray(UsdGeom.Xformable(lens).ComputeLocalToWorldTransform(0)).T)
            half_width = lens.GetHorizontalApertureAttr().Get() / (2 * lens.GetFocalLengthAttr().Get())
            wrists.append((camera, half_width))

        home = self.head.fk(self.head.home)
        for stage in self.stages("insert_usb"):
            view = self.head.fk(load_views("insert_usb", self.seed, self.head)["back panel"]["q"][-1])
            body = frame(stage, "MiniPC")
            np.testing.assert_allclose(body[:3, 2], [0, 0, 1], atol=1.e-6)
            self.assertAlmostEqual(body[2, 3], .04, places=3)
            self.assertGreater(view[2, 1], .6)  # The numbers are upright.
            case = visible_solid(stage, "MiniPC", ("Chassis", "ExhaustGrille", "RearPanel", "MainBoard"))
            for number in (1, 2, 3):
                group = f"MiniPC/Port{number}"
                port = frame(stage, group)
                self.assertLess(sight(view, port[:3, 3], port[:3, 0])[0], 45.)
                edge = vertices(stage, group + "/Visuals/Shield")
                mouth = edge[np.abs((edge - port[:3, 3]) @ port[:3, 0]) < .01]
                self.assertGreater(len(mouth), 8)
                label = vertices(stage, group + "/Visuals/Number")
                targets = np.vstack((mouth, label, port[:3, 3]))
                self.assertTrue(case.ray.intersects_any(targets, home[:3, 3] - targets).all())
                for wrist, half_width in wrists:
                    rays = (targets - wrist[:3, 3]) @ wrist[:3, :3]
                    self.assertTrue(np.all(abs(rays[:, 0]) > -rays[:, 2] * half_width))
                self.assertFalse(case.ray.intersects_any(targets, view[:3, 3] - targets).any())
            width, height = check_usb_bays(stage, view[None])
            self.assertGreaterEqual(width, 24)
            self.assertGreaterEqual(height, 9)
            with self.assertRaisesRegex(ValueError, "rear of the case"):
                check_usb_bays(stage, np.stack([view, home]))
            near = view.copy()
            near[:3, 3] -= body[:3, 0] * 20.
            with self.assertRaisesRegex(ValueError, "under 80 mm"):
                check_usb_bays(stage, np.stack([view, near]))
            clipped = view.copy()
            clipped[:3, 3] += body[:3, 1] * 185.
            with self.assertRaisesRegex(ValueError, "Clipped rear bay"):
                check_usb_bays(stage, clipped[None])
            distant = view.copy()
            distant[2, 3] += 105.
            with self.assertRaisesRegex(ValueError, "narrower"):
                check_usb_bays(stage, np.stack([view, distant]))
            grazing = view.copy()
            grazing[:3, 3] += body[:3, :3] @ [-10., 0., 32.]
            with self.assertRaisesRegex(ValueError, "shallower"):
                check_usb_bays(stage, np.stack([view, grazing]))
            oblique = view.copy()
            oblique[:3, 3] += body[:3, :3] @ [0., 18., 0.]
            with self.assertRaisesRegex(ValueError, "45 degrees"):
                check_usb_bays(stage, np.stack([view, oblique]))

    def test_usb_insertion_view_also_shows_the_released_drive(self):
        from env.camera.config import load_config
        from tasks.definitions.insert_usb import requested_port

        sensor = load_config().cameras["cam_head"]
        half = np.asarray(sensor.resolution) / 2
        focal = half / np.tan(np.radians(sensor.fov) / 2)
        for stage in self.stages("insert_usb"):
            plan = load_views("insert_usb", self.seed, self.head)
            self.assertEqual(next(reversed(plan)), "follow connector")
            eye = self.head.fk(plan["follow connector"]["q"][-1])
            port = frame(stage, f"MiniPC/Port{requested_port(self.seed)}")
            # At least 30 mm beyond the port plane to see the connector
            # emerge from behind the case before insertion.
            self.assertGreater((eye[:3, 3] - port[:3, 3]) @ port[:3, 0], 30.)
            # Express the actual lid mesh relative to the tip, then project it
            # at the nominal insertion depth in the selected socket.
            tip = frame(stage, "USBDrive/Tip")
            lid = (vertices(stage, "USBDrive/Visuals/Lid") - tip[:3, 3]) @ tip[:3, :3]
            seated = (lid - [10.2, 0., 0.]) @ port[:3, :3].T + port[:3, 3]
            rays = (seated - eye[:3, 3]) @ eye[:3, :3]
            self.assertTrue(np.all(rays[:, 2] < 0.))
            pixels = focal * rays[:, :2] / -rays[:, 2:]
            # A 10 mm insertion should cover several pixels at 640 x 480.
            # Keep the lid near the centre without a second close approach.
            self.assertTrue(np.all(abs(pixels) < half / 2))
            self.assertGreater(np.ptp(pixels[:, 0]), 45.)
            self.assertGreater(np.ptp(pixels[:, 1]), 15.)
            tip_positions = port[:3, 3] + np.array([[0.], [-10.2]]) * port[:3, 0]
            relative = (tip_positions - eye[:3, 3]) @ eye[:3, :3]
            projected = focal * relative[:, :2] / -relative[:, 2:]
            self.assertGreater(np.linalg.norm(projected[0] - projected[1]), 8.)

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
