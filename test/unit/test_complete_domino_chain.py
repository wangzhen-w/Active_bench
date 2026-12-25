"""Domino layout balance, visibility, rigid geometry and failure conditions."""

from collections import Counter
from itertools import combinations, permutations, product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation
import torch
import yaml

from env.camera.observation import record_visibility
from env.paths import ASSETS
from tasks.definitions.complete_domino_chain import RACKS, SLOTS, VALUES, layout, outer_ends, placement
from tasks.registry import list_tasks, load_task
from test.layouts.bank import seeds_for


class DominoTests(unittest.TestCase):
    def setUp(self):
        self.task = load_task("complete_domino_chain")

    def test_evaluation_layouts(self):
        self.assertIn("complete_domino_chain", list_tasks())
        answers = Counter()
        grips = Counter()
        visible = Counter()
        for seed in seeds_for("complete_domino_chain"):
            pair, reverse, order, yaws = layout(seed)
            outer = outer_ends(seed)
            self.assertEqual(len(set(outer)), 2)
            remaining = [n for n in VALUES if n not in outer]
            self.assertCountEqual(order, combinations(remaining, 2))
            answer = pair[::-1] if reverse else pair
            for number in answer:
                self.assertEqual(sum(number in tile for tile in order), 3)
            answers[answer] += 1
            visible[outer] += 1
            slot = order.index(pair)
            grips[slot, reverse != bool(yaws[slot])] += 1
        for counts in (answers, visible):
            self.assertTrue(set(counts) <= set(permutations(VALUES, 2)))
            for ends in zip(*counts):
                self.assertSetEqual(set(ends), set(VALUES))
        self.assertEqual({i for i, _ in grips}, set(range(6)))
        self.assertEqual({reverse for _, reverse in grips}, {False, True})

    def test_requires_both_cues_and_all_assets(self):
        config = self.task.config.model_dump()
        for key in ("Board", "TileC"):
            with self.assertRaisesRegex(ValueError, "six dominoes"):
                self.task.Config.model_validate(config | {"objects": {k: v for k, v in config["objects"].items() if k != key}})
        paths = config["cue"]["paths"]
        for changes in ({"require_all": False}, {"paths": paths[:1]}, {"paths": paths + paths[:1]}):
            with self.assertRaisesRegex(ValueError, "both ends|distinct paths|Duplicate cue paths"):
                self.task.Config.model_validate(config | {"cue": config["cue"] | changes})
        with self.assertRaisesRegex(ValueError, "fit"):
            self.task.Config.model_validate(config | {"success": config["success"] | {"gap_mm": [70, 46]}})

    def test_cues_are_measured_independently_even_in_different_frames(self):
        cue = self.task.config.cue
        n = cue.min_pixels
        stats = {}
        labels = {"1": cue.paths[0], "2": cue.paths[1], "3": "/World/TileA/Visuals/FirstPips"}
        for step, (a, b) in enumerate([(0, 0), (n-1, n-1), (n+10, 0), (0, 0), (0, n)]):
            frame = dict(info=dict(idToLabels=labels), data=np.repeat([1, 2, 3], [a, b, 200]))
            record_visibility(stats, frame, cue, step)
            self.assertEqual(stats["first_seen_step"], None if step < 4 else 4)
        self.assertEqual([stats["by_path"][p]["first_seen_step"] for p in cue.paths], [2, 4])
        self.assertEqual(stats["initial_pixels"], 0)

    def test_board_relative_placement(self):
        gap = np.eye(4)
        gap[:3, :3] = Rotation.from_euler("xyz", [8, 17, 89], degrees=True).as_matrix()
        gap[:3, 3] = [-.17, .45, .86]
        for x, y, z, yaw, roll, expected in ((1, 1, 0, 1, 0, True), (0, 0, .7, 0, 0, False),
                (0, 0, 0, 180, 0, False), (0, 0, 0, 0, 180, False), (0, 0, 0, 12, 0, False),
                (3.5, 0, 0, 0, 0, False), (0, 2., 0, 3, 0, False), (0, 0, 0, 0, 7, False),
                (0, 2.9, 0, 0, 1, False), (0, 2.8, 0, 0, 1, True)):
            delta = np.eye(4)
            delta[:3, 3] = np.array([x, y, z]) * .001
            delta[:3, :3] = Rotation.from_euler("zx", [yaw, roll], degrees=True).as_matrix()
            with self.subTest(delta=delta):
                ok, measured = placement(gap, gap @ delta, self.task.config.success)
                self.assertEqual(ok, expected)
                self.assertAlmostEqual(measured["x_mm"], x)

    @patch("tasks.core.contact_sensors.robot_links", return_value=(["finger_a", "finger_b"], [(0, 1)]))
    @patch("tasks.definitions.complete_domino_chain.body_pose", side_effect=lambda b: b.pose.copy())
    def test_lift_release_support_and_failures(self, *_):
        task = self.task
        task._gap = np.eye(4)
        task._gap[2, 3] = .018
        task.slot, task.ends = "TileA", (1, 2)
        bodies = {}
        for name in ("Board", *RACKS, *SLOTS):
            data = SimpleNamespace(root_lin_vel_w=torch.zeros(1, 3), root_ang_vel_w=torch.zeros(1, 3))
            bodies["/World/"+name] = SimpleNamespace(data=data, pose=np.eye(4))
        force = torch.zeros(1, 3, 3)
        contact = SimpleNamespace(get_contact_force_matrix=lambda dt: force)
        view = SimpleNamespace(create_rigid_contact_view=lambda *args, **kwargs: contact)
        scene = SimpleNamespace(articulations={}, rigid_objects=bodies)
        sim = SimpleNamespace(physics_steps=0, context=SimpleNamespace(physics_sim_view=view), scene=scene,
                              settings=SimpleNamespace(dt=.004, decimation=1))
        task.reset(sim)
        tile = task._tile
        tile.pose[2, 3] = .05
        force[0, 1, 1] = 2
        self.assertFalse(task.evaluate().metrics["lifted"])
        force[0, 2, 1] = -2
        self.assertTrue(task.evaluate().metrics["lifted"])
        tile.pose[2, 3] = .018
        force[0, 0, 2] = .71
        self.assertFalse(task.evaluate().metrics["released"])
        force.zero_()
        force[0, 0, 0] = 1
        self.assertFalse(task.evaluate().metrics["supported"])
        force[0, 0, 2] = .7
        tile.data.root_lin_vel_w[0, 1] = .004
        self.assertTrue(task.evaluate().metrics["supported"])
        self.assertEqual(task.evaluate().metrics["stable_seconds"], 0.)
        tile.data.root_lin_vel_w.zero_()
        force.zero_()
        for sim.physics_steps in range(125):
            self.assertFalse(task.evaluate().success)
        sim.physics_steps = 125
        self.assertTrue(task.evaluate().success)
        sim.physics_steps = 190
        self.assertFalse(task.evaluate().success)
        bodies["/World/TileB"].pose[0, 3] = .02
        self.assertEqual(task.evaluate().failure, "other_tile_moved")
        bodies["/World/TileB"].pose[0, 3] = 0.
        self.assertEqual(task.evaluate().failure, "other_tile_moved")
        task.reset(sim)
        self.assertIsNone(task.evaluate().failure)
        task._board.pose[:3, :3] = Rotation.from_euler("z", 5, degrees=True).as_matrix()
        self.assertEqual(task.evaluate().failure, "board_moved")
        task.reset(sim)
        bodies["/World/LeftRack"].pose[1, 3] = .012
        self.assertEqual(task.evaluate().failure, "rack_moved")


class DominoGeometryTests(unittest.TestCase):
    def setUp(self):
        try:
            import pxr.Usd  # noqa: F401 - probe the optional USD bindings
        except ImportError:
            self.skipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_all_layouts_in_usd(self):
        from pxr import Usd, UsdGeom

        task = load_task("complete_domino_chain")
        seeds = seeds_for("complete_domino_chain")
        positions = []
        for seed in [*seeds, seeds[0]]:
            pair, reverse, order, yaws = layout(seed)
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            self.assertEqual(task.instruction, task.config.instruction)
            self.assertEqual(task.ends, pair[::-1] if reverse else pair)
            self.assertEqual(order[SLOTS.index(task.slot)], pair)
            self.assertEqual(task._gap[0, 0], -1 if reverse else 1)
            for key, value in zip(("LeftOuter", "RightOuter"), outer_ends(seed)):
                self.assertEqual(task.objects["Board"].GetVariantSet(key).GetVariantSelection(), str(value))
            def position(name):
                return tuple(UsdGeom.Xformable(task.objects[name]).GetLocalTransformation().ExtractTranslation())
            positions.append(tuple(position(name) for name in ("Board", *RACKS, *SLOTS)))
            for name in ("Board", *RACKS):
                limits = task.config.board_range_mm if name == "Board" else task.config.rack_range_mm
                offset = np.subtract(position(name), task.config.objects[name].position) * 1000
                self.assertTrue(np.all(np.abs(offset) <= np.r_[limits, 0.] + 1e-6))
            for end, path, value in zip(("Near", "Far"), task.config.cue.paths, task.ends):
                self.assertEqual(task.objects["Board"].GetVariantSet(end).GetVariantSelection(), str(value))
                self.assertTrue(UsdGeom.Mesh.Get(stage, path))
                self.assertEqual(path, f"/World/Board/Visuals/{end}Pips")
            for name, numbers, yaw in zip(SLOTS, order, yaws):
                tile = task.objects[name]
                actual = tuple(int(tile.GetVariantSet(k).GetVariantSelection()) for k in ("First", "Second"))
                self.assertEqual(actual, numbers)
                transform = np.asarray(UsdGeom.Xformable(tile).GetLocalTransformation()).T
                rack = task.objects["LeftRack" if transform[1, 3] > 0 else "RightRack"]
                base = np.asarray(UsdGeom.Xformable(rack).GetLocalTransformation()).T
                relative = np.linalg.solve(base, transform)
                expected = Rotation.from_euler("YZ", [-65, yaw], degrees=True).as_matrix()
                np.testing.assert_allclose(relative[:3, :3], expected, atol=1e-6)
                # Reversing a number order leaves the same bottom edge and facing.
                np.testing.assert_allclose(relative[[0, 2], 3], [0, .05308], atol=1e-6)
                nominal = (1 - SLOTS.index(name) % 3) * 74.
                self.assertAlmostEqual(relative[1, 3] * 1000, nominal, delta=task.config.slide_mm + .001)
                self.assertLess(transform[0, 2], 0)
        self.assertEqual(positions[0], positions[-1])
        for samples in zip(*positions):
            self.assertEqual(len(set(samples)), len(seeds))

    def solid(self, root, part):
        from pxr import UsdGeom
        import trimesh

        mesh = UsdGeom.Mesh(root.GetChild("Visuals").GetChild(part))
        points = np.asarray(mesh.GetPointsAttr().Get(), dtype=float)
        faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        body = trimesh.Trimesh(points, faces, process=False)
        self.assertTrue(body.is_volume, part)
        return body

    def test_entire_drop_zone_lands_on_the_visible_baize(self):
        from pxr import Usd, UsdGeom

        task = load_task("complete_domino_chain")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        board, tile = task.objects["Board"], task.objects[task.slot]
        shapes = board.GetChild("Collision")
        contact = UsdGeom.Cube(shapes.GetChild("Field"))
        transform = np.asarray(contact.GetLocalTransformation()).T
        top = self.solid(board, "Field").bounds[1, 2]
        deck = np.asarray(UsdGeom.Mesh(shapes.GetChild("Deck")).GetPointsAttr().Get())
        # Every allowed corner must share the same top face, sitting flush on the deck.
        half_width = np.asarray(task.config.success.gap_mm) * .0005
        xy = np.array(list(product((-1., 1.), repeat=2))) * half_width
        half = contact.GetSizeAttr().Get() / 2
        for z, side in ((top, half), (deck[:, 2].max(), -half)):
            corners = np.column_stack((xy, np.full(4, z), np.ones(4)))
            local = np.linalg.solve(transform, corners.T)
            self.assertTrue((np.abs(local[:2]) <= half).all())
            np.testing.assert_allclose(local[2], side, atol=1e-6)
        for layer in ("Outline", "Guides"):
            self.assertAlmostEqual(self.solid(board, layer).bounds[1, 2], top, places=7)
        hull = UsdGeom.Mesh(tile.GetChild("Collision").GetChild("Tile"))
        points = np.asarray(hull.GetPointsAttr().Get(), dtype=float)
        local = np.asarray(hull.GetLocalTransformation())
        corners = points @ local[:3, :3] + local[3, :3]
        limit = np.array([.040, .020, .008])
        np.testing.assert_allclose(corners.max(axis=0), limit, atol=1e-7)
        np.testing.assert_allclose(corners.min(axis=0), -limit, atol=1e-7)
        bottom = corners[:, 2].min()
        self.assertAlmostEqual(bottom, self.solid(tile, "Back").bounds[0, 2], places=7)
        self.assertAlmostEqual(task._gap[2, 3] + bottom, top, places=7)

    def test_compare_view_frames_all_six_playable_faces(self):
        from pxr import Usd

        from env.camera.config import load_config
        from test.checks.check_reading_views import frame
        from test.demos.kinematics import offline_chains
        from test.demos.views import load_views

        task = load_task("complete_domino_chain")
        cfg = load_config().cameras["cam_head"]
        half = np.asarray(cfg.resolution) / 2
        focal = half / np.tan(np.radians(cfg.fov) / 2)
        view = load_views("complete_domino_chain")["compare tiles"]
        eye = offline_chains()["C"].fk(view["q"][-1])
        corners = np.array(list(product((-40, 40), (-20, 20), (8,))))
        for seed in seeds_for("complete_domino_chain"):
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            for name in SLOTS:
                with self.subTest(seed=seed, tile=name):
                    tile = frame(stage, name)
                    face = corners @ tile[:3, :3].T + tile[:3, 3]
                    rays = eye[:3, 3] - face
                    incidence = rays @ tile[:3, 2] / np.linalg.norm(rays, axis=1)
                    self.assertGreater(incidence.min(), np.cos(np.radians(35)))
                    camera = -rays @ eye[:3, :3]
                    self.assertTrue((camera[:, 2] < 0).all())
                    pixels = focal * camera[:, :2] / -camera[:, 2:]
                    self.assertTrue((np.abs(pixels) < half - 30).all())

    def test_bonded_tiles_keep_the_same_layers_as_the_loose_tile(self):
        from pxr import Usd, UsdShade

        tile_stage = Usd.Stage.Open(str(ASSETS / "object/domino_tile/object.usda"))
        board_stage = Usd.Stage.Open(str(ASSETS / "object/domino_board/object.usda"))
        tile, board = tile_stage.GetDefaultPrim(), board_stage.GetDefaultPrim()
        for prefix, y in (("Near", .084), ("Far", -.084)):
            z = self.solid(board, "Plinth").bounds[1, 2]
            for layer in ("Back", "Band", "Body"):
                loose = self.solid(tile, layer)
                bonded = self.solid(board, prefix + layer)
                np.testing.assert_allclose(bonded.bounds, loose.bounds + [0, y, .018], atol=1e-7)
                np.testing.assert_allclose(bonded.volume, loose.volume, rtol=5e-6)
                self.assertAlmostEqual(bonded.bounds[0, 2], z, places=7)
                z = bonded.bounds[1, 2]
                expected = tile.GetChild("Visuals").GetChild(layer)
                actual = board.GetChild("Visuals").GetChild(prefix + layer)
                materials = [UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial()[0] for p in (expected, actual)]
                self.assertEqual(materials[0].GetPrim().GetName(), materials[1].GetPrim().GetName())
            self.assertAlmostEqual(z, .026, places=7)
            self.assertAlmostEqual(self.solid(board, prefix + "BackPanel").bounds[1, 2], .031, places=7)

    def test_both_windows_open_towards_the_player(self):
        from pxr import Usd
        import trimesh

        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        task = load_task("complete_domino_chain")
        spec = task.config.objects["Board"]
        self.assertEqual(spec.yaw, 0)
        head = offline_chains()["C"]
        inspection = load_views("complete_domino_chain")["read both ends"]["q"][-1]
        eye = (head.fk(inspection)[:3, 3] + [0, 0, TABLE_HEIGHT]) * .001 - spec.position
        stage = Usd.Stage.Open(str(ASSETS / "object/domino_board/object.usda"))
        board = stage.GetDefaultPrim()
        ends = ("Near", "Far")
        covers = ("Left", "Right", "BackPanel", "Cap", "Trim")
        screens = trimesh.util.concatenate([self.solid(board, end + part)
                                           for end, part in product(ends, covers)])
        for end in ends:
            board.GetVariantSet(end).SetVariantSelection("5")
            for dot in self.solid(board, end + "Pips").split():
                centre = dot.bounds.mean(axis=0)
                centre[2] = dot.bounds[1, 2]
                # The cap and rear stop block vertical and low rear views, respectively.
                rays = [[1., 0., .1], [0., 0., 1.]]
                self.assertTrue(screens.ray.intersects_any([centre]*2, rays).all())
                # The central ray alone would miss a post clipping a corner pip.
                samples = centre + .0035 * np.array([[0, 0, 0], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]])
                self.assertFalse(screens.ray.intersects_any(samples, eye - samples).any())

    def test_solid_assembly_matches_mass_and_has_no_double_counted_parts(self):
        from pxr import Usd, UsdShade
        import trimesh

        for asset in ("domino_tile", "domino_board", "domino_rack"):
            folder = ASSETS / "object" / asset
            spec = yaml.safe_load((folder / "properties.yaml").read_text())
            expected = spec["bodies"]["default"]
            stage = Usd.Stage.Open(str(folder / "object.usda"))
            root = stage.GetDefaultPrim()
            pieces = []
            for part in root.GetChild("Visuals").GetChildren():
                solid = self.solid(root, part.GetName())
                material = UsdShade.MaterialBindingAPI(part).ComputeBoundMaterial()[0].GetPrim().GetName()
                solid.density = spec["materials"][material]["density_kg_m3"]
                pieces.append(solid)
            joined = trimesh.boolean.union(pieces, engine="manifold")
            self.assertTrue(joined.is_volume)
            self.assertEqual(joined.body_count, 1, f"Disconnected assembly in {asset}")
            np.testing.assert_allclose(joined.volume, sum(p.volume for p in pieces), rtol=5e-6)
            mass = sum(p.mass for p in pieces)
            frame = np.eye(4)
            frame[:3, 3] = sum(p.mass * p.center_mass for p in pieces) / mass
            tensor = sum(p.moment_inertia_frame(frame) for p in pieces)
            np.testing.assert_allclose(mass * 1000, expected["mass_g"], atol=.0002)
            np.testing.assert_allclose(frame[:3, 3] * 1000, expected["com_mm"], atol=.00002)
            np.testing.assert_allclose(tensor, expected["inertia_at_com_kg_m2"], atol=tensor.max()*1e-6)

    def test_inlays_replace_the_same_volume_for_every_number(self):
        from pxr import Usd, UsdShade
        import trimesh

        for asset in ("domino_tile", "domino_board"):
            folder = ASSETS / "object" / asset
            spec = yaml.safe_load((folder / "properties.yaml").read_text())
            stage = Usd.Stage.Open(str(folder / "object.usda"))
            root = stage.GetDefaultPrim()
            self.assertEqual(spec["materials"]["Ivory"]["density_kg_m3"],
                             spec["materials"]["Ebony"]["density_kg_m3"])
            for key in root.GetVariantSets().GetNames():
                variants = root.GetVariantSet(key)
                panels = []
                for value in variants.GetVariantNames():
                    variants.SetVariantSelection(value)
                    dark = self.solid(root, key+"Pips")
                    light = self.solid(root, key+"Face")
                    self.assertEqual(dark.body_count, int(value))
                    self.assertEqual(UsdShade.MaterialBindingAPI(
                        root.GetChild("Visuals").GetChild(key+"Pips")).ComputeBoundMaterial()[0].GetPrim().GetName(),
                        "Ebony")
                    panels.append(trimesh.util.concatenate((dark, light)))
                for panel in panels[1:]:
                    np.testing.assert_allclose(panel.volume, panels[0].volume, rtol=1e-6)
                    np.testing.assert_allclose(panel.center_mass, panels[0].center_mass, atol=1e-8)
                    np.testing.assert_allclose(panel.moment_inertia, panels[0].moment_inertia, atol=1e-15)
            if asset == "domino_tile":
                # The divider and the pin should not have a coplanar ivory skin above them.
                cap = self.solid(root, "Body")
                origins = [[0., .001, .02], [0., .011, .02]]
                hits = cap.ray.intersects_location(origins, [[0, 0, -1]] * 2)[0]
                self.assertLess(hits[:, 2].max(), .0073)
