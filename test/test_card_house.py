"""Check the printed elevations, physical support and release criteria independently."""

from collections import Counter
from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.registry import load_task
from tasks.definitions.build_card_house import WALLS, layout
from test.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class DesignTests(unittest.TestCase):
    def test_every_card_occurs_with_every_start(self):
        cfg = load_task("build_card_house").config
        self.assertEqual(cfg.cue.kind, "glare")
        self.assertFalse(cfg.cue.paths)
        self.assertEqual(Counter(map(layout, cfg.evaluation_seeds)),
                         Counter(product(WALLS, ("Left", "Right"), WALLS, (-1, 1))))

    @USD
    def test_card_matches_wall_and_chimney_sides_independently(self):
        from pxr import UsdGeom, UsdShade

        for seed in load_task("build_card_house").config.evaluation_seeds:
            e = Episode("build_card_house", seed)
            left, chimney, supply, side = layout(seed)
            self.assertGreater(e.start[supply][1, 3], 0)
            self.assertGreater(e.start["Roof"][1, 3]*side, 0)
            board = e.task.objects["Board"]
            self.assertEqual(board.GetVariantSet("Design").GetVariantSelection(), left + chimney)
            contours = {}
            for name in ("CardFace", "BluePrint", "GoldPrint", "RedPrint", "InkPrint", "WhitePrint"):
                mesh = UsdGeom.Mesh(board.GetChild("Visuals").GetChild(name))
                material = UsdShade.MaterialBindingAPI(mesh).ComputeBoundMaterial()[0]
                shader = material.ComputeSurfaceSource()[0]
                self.assertEqual(shader.GetInput("clearcoat").Get(), 1.)
                self.assertLess(shader.GetInput("clearcoatRoughness").Get(), .1)
                points = np.asarray(mesh.GetPointsAttr().Get())*1000
                z = points[:, 2]
                np.testing.assert_allclose([z.min(), z.max()], [74.7, 75.], atol=1e-5)
                contours[name] = points
            for wall in WALLS:
                y = contours[wall+"Print"][:, 1]
                self.assertTrue((y > 0).all() if wall == left else (y < 0).all())
            # The white chimney cap is the only white print on the top row.
            shape = contours["WhitePrint"]
            cap = shape[shape[:, 0] > 62, 1]
            self.assertTrue(cap.size)
            self.assertTrue((cap > 0).all() if chimney == "Left" else (cap < 0).all())
            self.assertFalse(e.tick().success)


def assembled(seed=6, skip=None):
    """Pose the pieces independently of the scorer's target frames."""
    e = Episode("build_card_house", seed)
    left, chimney, _, _ = layout(seed)
    base = e.start["Board"]
    for k in WALLS:
        if k != skip:
            e.hold(k)
        e.bodies[k].set(base @ pose(-50, 23 if k == left else -23, 10))
        e.loads[k, "Board"] = .35
        e.tick()
    if skip != "Roof":
        e.hold("Roof")
    e.bodies["Roof"].set(base @ pose(-50, 0, 47, yaw=0 if chimney == "Left" else 180))
    e.loads["Roof", "Blue"] = .29
    e.loads["Roof", "Gold"] = .31
    return e


@USD
class AssemblyTests(unittest.TestCase):
    def test_all_designs_pass_after_stable_release_including_sleeping_supports(self):
        for seed in (0, 2, 4, 6):
            e = assembled(seed)
            self.assertFalse(e.tick().success)
            e.loads.clear()
            self.assertTrue(e.wait().success)
            e.fingers["Roof"] = 1
            self.assertFalse(e.tick().success)
            e.fingers.clear()
            self.assertFalse(e.wait().success)  # Need fresh evidence after touching the roof.

    def test_requires_all_three_lifts_and_both_wall_loads_together(self):
        for k in (*WALLS, "Roof"):
            self.assertFalse(assembled(skip=k).wait().success)
        e = assembled()
        e.loads["Roof", "Gold"] = 0.
        self.assertFalse(e.wait().success)
        e.loads["Roof", "Blue"], e.loads["Roof", "Gold"] = 0., .6
        self.assertFalse(e.wait().success)
        e.loads["Roof", "Blue"] = .3
        self.assertTrue(e.wait().success)
        e.loads["Roof", "Gold"] = 0.
        self.assertFalse(e.wait().success)  # One wall lost contact during settling.
        e.loads["Roof", "Gold"] = .3
        self.assertTrue(e.wait().success)
        # Loss of a wall invalidates both that wall and the roof.
        e.bodies["Blue"].set(e.start["Blue"])
        self.assertFalse(e.tick().metrics["roof_on_both_walls"])
        e.bodies["Blue"].set(e.start["Board"] @ pose(-50, 23, 10))
        e.loads["Blue", "Board"] = 0.
        self.assertFalse(e.wait().success)

    def test_order_chimney_rotation_height_and_board_motion(self):
        e = assembled()
        base = e.start["Board"]
        for k, y in (("Blue", -23), ("Gold", 23)):
            e.bodies[k].set(base @ pose(-50, y, 10))
        self.assertFalse(e.wait().success)
        for k, y in (("Blue", 23), ("Gold", -23)):
            e.bodies[k].set(base @ pose(-50, y, 10, yaw=180))
        for offset in (pose(yaw=180), pose(z=3), pose(y=7), pose(tilt=5)):
            e.bodies["Roof"].set(base @ pose(-50, 0, 47) @ offset)
            self.assertFalse(e.wait().success)
        e.bodies["Roof"].set(base @ pose(-50, 0, 47))
        e.bodies["Gold"].set(base @ pose(-50, -23, 10, yaw=90))
        self.assertFalse(e.wait().success)
        e.bodies["Gold"].set(base @ pose(-50, -23, 10, yaw=180))
        self.assertTrue(e.wait().success)  # Both wall faces are printed.
        e.bodies["Board"].set(base @ pose(y=12))
        self.assertEqual(e.tick().failure, "board_moved")
        e.bodies["Board"].set(base)
        self.assertFalse(e.wait().success)
