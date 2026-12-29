"""Check the printed elevations, physical support and release criteria independently."""

from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.definitions.build_card_house import LOWER, UPPER, WALLS, layout
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.layouts.factors import assert_factors
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class DesignTests(unittest.TestCase):
    def test_cards_and_starting_sides_are_represented(self):
        cfg = load_task("build_card_house").config
        self.assertEqual(cfg.cue.kind, "glare")
        self.assertFalse(cfg.cue.paths)
        assert_factors(self, map(layout, seeds_for("build_card_house")),
                       LOWER, UPPER, ("Left", "Right"), LOWER, UPPER, (-1, 1))

    @USD
    def test_flat_bearing_faces_are_flush_inside_the_bevels(self):
        from pxr import Usd, UsdGeom, UsdPhysics
        from scipy.spatial import ConvexHull

        task = load_task("build_card_house")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        corners = np.asarray(list(product((-1., 1.), repeat=3)))
        flats = {"Board": (("Floor", 10.),), "Roof": (("Underside", 0.),)}
        for name, obj in task.objects.items():
            core = "Deck" if name == "Board" else "Block"
            visual = obj.GetChild("Visuals").GetChild(core)
            faces = ConvexHull(np.asarray(UsdGeom.Mesh(visual).GetPointsAttr().Get()) * 1000).equations
            shapes = obj.GetChild("Collision")
            body = UsdGeom.Mesh(shapes.GetChild(core))
            solid_z = np.asarray(body.GetPointsAttr().Get())[:, 2] * 1000
            for part, height in flats.get(name, (("Foot", 0.), ("Top", 37.))):
                pad = shapes.GetChild(part)
                self.assertTrue(pad.HasAPI(UsdPhysics.CollisionAPI))
                self.assertEqual(pad.GetAttribute("physxCollision:restOffset").Get(), 0.)
                size = UsdGeom.Cube(pad).GetSizeAttr().Get()
                tf = np.asarray(UsdGeom.Xformable(pad).GetLocalTransformation()).T
                points = (corners * size / 2 @ tf[:3, :3].T + tf[:3, 3]) * 1000
                self.assertLess(np.max(faces[:, :3] @ points.T + faces[:, 3:]), .001)
                span = points[:, 2]
                limits = (solid_z.max(), height) if height else (height, solid_z.min())
                np.testing.assert_allclose([span.min(), span.max()], limits, atol=.001)

    @USD
    def test_side_glance_clears_the_glare_on_both_storeys(self):
        from pxr import Usd

        from env.camera.config import load_config
        from env.scene.composition import compose_scene
        from test.checks.check_reading_views import frame, vertices
        from test.demos.kinematics import offline_chains
        from test.demos.views import load_views

        task = load_task("build_card_house")
        stage = Usd.Stage.CreateInMemory()
        compose_scene(stage, limits={"lamps": task.config.cue.lamps})
        task.setup(stage, seed=2)
        lamp = "Lights/CeilingMount/Fixture/Lights/Spot"
        light = frame(stage, lamp)
        centre, normal = light[:3, 3], light[:3, 2]
        radius = 1000 * stage.GetPrimAtPath("/World/" + lamp).GetAttribute("inputs:radius").Get()
        card_z = frame(stage, "Board/Card")[2, 3]
        head = offline_chains()["C"]
        views = load_views("build_card_house")
        # The workbench has another broad light beyond the card spotlight.
        # It can wash out the drawing again when the robot starts building.
        path = "Lights/RoomFillEast/Lights/Panel"
        panel = frame(stage, path)
        fixture = stage.GetPrimAtPath("/World/" + path)
        extent = 500 * np.array([fixture.GetAttribute("inputs:" + dim).Get() for dim in ("width", "height")])
        cfg = load_config().cameras["cam_head"]
        half = np.asarray(cfg.resolution) / 2
        focal = half / np.tan(np.radians(cfg.fov) / 2)

        # Reflect the eye through the top of the laminate. For a direct
        # reflection, the ray through a pigment must hit the emitter disc.
        design = task.objects["Board"].GetVariantSet("Design")
        stops = ((True, head.home), (False, views["build plan"]["q"][-1]), (False, views["work area"]["q"][-1]))
        for name, (home, q) in product(design.GetVariantNames(), stops):
            self.assertTrue(design.SetVariantSelection(name))
            eye = head.fk(q)
            mirror = eye[:3, 3].copy()
            mirror[2] = 2 * card_z - mirror[2]
            for part in (*WALLS, "Red", "White", "Ink"):
                points = vertices(stage, f"Board/Visuals/{part}Print")
                points = points[np.abs(points[:, 2] - card_z) < .01]
                rays = points - mirror
                scales = ((centre - mirror) @ normal) / (rays @ normal)
                self.assertTrue((scales > 1).all())
                hits = mirror + rays * scales[:, None]
                distances = np.linalg.norm(hits - centre, axis=1)
                if home:
                    self.assertLess(distances.max(), radius - 30.)
                else:
                    self.assertGreater(distances.min(), radius + 30.)
                    # Project each printed patch onto the panel in emitter
                    # coordinates. Its bounds must clear at least one edge.
                    side = panel[:3, 2]
                    t = ((panel[:3, 3] - mirror) @ side) / (rays @ side)
                    hits = (mirror + rays * t[:, None] - panel[:3, 3]) @ panel[:3, :2]
                    gap = np.maximum(hits.min(axis=0), -hits.max(axis=0)) - extent
                    self.assertGreater(gap.max(), 20.)
                    camera = (points - eye[:3, 3]) @ eye[:3, :3]
                    pixels = focal * camera[:, :2] / -camera[:, 2:]
                    self.assertTrue((np.abs(pixels) < half - 10).all())
                    # At working distance each of the four colour fields
                    # must still cover several rows and columns at 640 x 480.
                    self.assertTrue((np.ptp(pixels, axis=0) >= [10, 6]).all())
                    if part == "White":
                        # Project the chimney cap itself, excluding the windows.
                        cap = pixels[points[:, 0] > -52.]
                        self.assertTrue((np.ptp(cap, axis=0) >= [3, 1]).all())

    @USD
    def test_card_matches_each_storey_and_chimney_independently(self):
        from pxr import UsdGeom, UsdShade

        starts = {k: set() for k in (*WALLS, "Roof")}
        seeds = seeds_for("build_card_house")
        for seed in seeds:
            e = Episode("build_card_house", seed)
            lower, upper, chimney, first, second, side = layout(seed)
            for name in starts:
                xy = e.start[name][:2, 3] * 1000
                starts[name].add(tuple(xy))
                self.assertGreater(xy[1] * (side if name == "Roof" else 1 if name in (first, second) else -1), 0)
            board = e.task.objects["Board"]
            self.assertEqual(board.GetVariantSet("Design").GetVariantSelection(), lower + upper + chimney)
            contours = {}
            for name in ("CardFace", "BluePrint", "GoldPrint", "JadePrint", "LilacPrint",
                         "RedPrint", "InkPrint", "WhitePrint"):
                mesh = UsdGeom.Mesh(board.GetChild("Visuals").GetChild(name))
                material = UsdShade.MaterialBindingAPI(mesh).ComputeBoundMaterial()[0]
                shader = material.ComputeSurfaceSource()[0]
                self.assertEqual(shader.GetInput("clearcoat").Get(), 1.)
                self.assertLess(shader.GetInput("clearcoatRoughness").Get(), .1)
                points = np.asarray(mesh.GetPointsAttr().Get()) * 1000
                z = points[:, 2]
                np.testing.assert_allclose([z.min(), z.max()], [74.7, 75.], atol=1e-5)
                contours[name] = points
            for wall in WALLS:
                x, y = contours[wall+"Print"][:, :2].T
                self.assertTrue((y > 0).all() if wall in (lower, upper) else (y < 0).all())
                self.assertTrue((x < 43.5).all() if wall in LOWER else (x > 43.5).all())
            # The white chimney cap is the only white print on the top row.
            shape = contours["WhitePrint"]
            cap = shape[shape[:, 0] > 68, 1]
            self.assertTrue(cap.size)
            self.assertTrue((cap > 0).all() if chimney == "Left" else (cap < 0).all())
            self.assertFalse(e.tick().success)
        for positions in starts.values():
            self.assertEqual(len(positions), len(seeds))


def assembled(seed=2, skip=None):
    """Pose each piece independently of the scorer's target frames."""
    e = Episode("build_card_house", seed)
    lower, upper, chimney = layout(seed)[:3]
    base = e.start["Board"]
    columns = {}
    for k in WALLS:
        if k != skip:
            e.hold(k)
        y = 23 if k in (lower, upper) else -23
        if k in LOWER:
            columns[y] = k
            support, height = "Board", 10
        else:
            support, height = columns[y], 47
        e.bodies[k].set(base @ pose(-50, y, height))
        e.loads[k, support] = .35
        e.tick()
    if skip != "Roof":
        e.hold("Roof")
    e.bodies["Roof"].set(base @ pose(-50, 0, 84, yaw=0 if chimney == "Left" else 180))
    e.loads["Roof", "Jade"] = .29
    e.loads["Roof", "Lilac"] = .31
    return e


@USD
class AssemblyTests(unittest.TestCase):
    def test_work_view_frames_the_finished_house_and_its_front_details(self):
        from pxr import UsdGeom

        from env.camera.config import load_config
        from tasks.core.base_task import body_pose
        from test.demos.kinematics import offline_chains, table
        from test.demos.views import load_views

        head = offline_chains()["C"]
        views = load_views("build_card_house")
        cfg = load_config().cameras["cam_head"]
        half = np.asarray(cfg.resolution) / 2
        focal = half / np.tan(np.radians(cfg.fov) / 2)
        designs = {layout(s)[:3]: s for s in seeds_for("build_card_house")}
        for seed in designs.values():
            episode = assembled(seed)
            eye = head.fk(views["work area"]["q"][-1])
            projected = []
            for name in (*WALLS, "Roof"):
                pose = table(body_pose(episode.bodies[name]))
                visuals = episode.task.objects[name].GetChild("Visuals")
                for mesh in visuals.GetChildren():
                    local = np.asarray(UsdGeom.Mesh(mesh).GetPointsAttr().Get()) * 1000
                    points = local @ pose[:3, :3].T + pose[:3, 3]
                    camera = (points - eye[:3, 3]) @ eye[:3, :3]
                    self.assertTrue((camera[:, 2] < 0).all())
                    pixels = focal * camera[:, :2] / -camera[:, 2:]
                    self.assertTrue((np.abs(pixels) < half - 20).all())
                    projected.append(pixels)
                    if mesh.GetName() == "Detail" and name in WALLS:
                        front = pixels[local[:, 0] < -17.9]
                        self.assertTrue((np.ptp(front, axis=0) >= [11, 4]).all())
                    if mesh.GetName() == "Cap":
                        self.assertTrue((np.ptp(pixels, axis=0) >= [12, 12]).all())
            self.assertTrue((np.ptp(np.vstack(projected), axis=0) >= [84, 68]).all())

    def test_all_designs_pass_after_stable_release_including_sleeping_supports(self):
        designs = {}
        for seed in seeds_for("build_card_house"):
            designs.setdefault(layout(seed)[:3], seed)
        self.assertEqual(len(designs), 8)
        for seed in designs.values():
            e = assembled(seed)
            self.assertFalse(e.tick().success)
            e.loads.clear()
            self.assertTrue(e.wait().success)
            e.fingers["Roof"] = 1
            self.assertFalse(e.tick().success)
            e.fingers.clear()
            self.assertFalse(e.wait().success)  # Need fresh evidence after touching the roof.

    def test_requires_five_lifts_and_both_roof_loads_together(self):
        for k in (*WALLS, "Roof"):
            self.assertFalse(assembled(skip=k).wait().success)
        e = assembled()
        e.loads["Roof", "Lilac"] = 0.
        self.assertFalse(e.wait().success)
        e.loads["Roof", "Jade"], e.loads["Roof", "Lilac"] = 0., .6
        self.assertFalse(e.wait().success)
        e.loads["Roof", "Jade"] = .3
        self.assertTrue(e.wait().success)
        e.loads["Roof", "Lilac"] = 0.
        self.assertFalse(e.wait().success)
        e.loads["Roof", "Lilac"] = .3
        self.assertTrue(e.wait().success)

    def test_losing_a_ground_floor_support_invalidates_the_stack_above_it(self):
        e = assembled()
        self.assertTrue(e.wait().success)
        base = e.start["Board"]
        e.loads.clear()
        e.bodies["Blue"].set(e.start["Blue"])
        result = e.tick()
        self.assertFalse(result.metrics["roof_on_both_walls"])
        self.assertEqual(result.metrics["supported"], 2)  # Only the undisturbed column.
        e.bodies["Blue"].set(base @ pose(-50, 23, 10))
        e.loads["Blue", "Board"] = .9
        e.loads["Roof", "Lilac"] = e.loads["Roof", "Jade"] = .3
        e.loads["Lilac", "Gold"] = .6
        self.assertFalse(e.wait().success)  # Load on the wrong block.
        e.loads["Lilac", "Blue"] = .6
        self.assertTrue(e.wait().success)

    def test_order_chimney_rotation_height_and_board_motion(self):
        e = assembled()
        base = e.start["Board"]
        for pair, height in ((("Blue", "Gold"), 10), (("Lilac", "Jade"), 47)):
            for k, y in zip(pair, (-23, 23)):
                e.bodies[k].set(base @ pose(-50, y, height))
            self.assertFalse(e.wait().success)
            for k, y in zip(pair, (23, -23)):
                e.bodies[k].set(base @ pose(-50, y, height, yaw=180))
            self.assertTrue(e.wait().success)  # Both wall faces are printed.
        correct = base @ pose(-50, 0, 84, yaw=180)
        for offset in (pose(yaw=180), pose(z=3), pose(y=7), pose(tilt=5)):
            e.bodies["Roof"].set(correct @ offset)
            self.assertFalse(e.wait().success)
        e.bodies["Roof"].set(correct)
        e.bodies["Jade"].set(base @ pose(-50, -23, 47, yaw=90))
        self.assertFalse(e.wait().success)
        e.bodies["Jade"].set(base @ pose(-50, -23, 47, yaw=180))
        self.assertTrue(e.wait().success)
        e.bodies["Board"].set(base @ pose(y=12))
        self.assertEqual(e.tick().failure, "board_moved")
        e.bodies["Board"].set(base)
        self.assertFalse(e.wait().success)
