"""Verify the concealed spill, real brush stroke, load path and held cleanup."""

from collections import Counter
from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.definitions.sweep_coffee_beans import BEANS, layout
from tasks.registry import load_task
from test.physics.fixtures import Episode, pose
from test.layouts.bank import seeds_for


USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
NAME = "sweep_coffee_beans"


class LayoutTests(unittest.TestCase):
    def test_remaining_bean_does_not_follow_the_visible_spill(self):
        cfg = load_task(NAME).config
        self.assertEqual(Counter(map(layout, seeds_for("sweep_coffee_beans"))),
                         Counter(product((-9, 9), (-53, 0, 53), (-1, 1))))
        self.assertEqual(cfg.cue.kind, "hidden")

    @USD
    def test_only_one_bean_starts_under_the_raised_tray(self):
        from pxr import UsdGeom

        for seed in seeds_for(NAME):
            e = Episode(NAME, seed)
            _, offset, _ = layout(seed)
            lip = e.start["Pan"]
            spill = np.array([(np.linalg.inv(lip) @ e.start[k])[:3, 3] for k in BEANS])*1000
            self.assertTrue((spill[:-1, 1] < 0).all())
            np.testing.assert_allclose(spill[-1], [offset, 69, 0], atol=1e-6)
            self.assertFalse(e.task.check_success())
            self.assertTrue(e.stage.GetPrimAtPath(e.task.config.cue.paths[0]))
        bed = UsdGeom.Mesh(e.stage.GetPrimAtPath("/World/Pan/Visuals/Bed"))
        bean = UsdGeom.Mesh(e.stage.GetPrimAtPath(e.task.config.cue.paths[0]))
        floor = np.array(bed.GetPointsAttr().Get())*1000
        shell = np.array(bean.GetPointsAttr().Get())*1000
        self.assertGreater(floor[:, 2].min(), shell[:, 2].max())
        for x in (-53, 0, 53):
            footprint = shell[:, :2] + [x, 69]
            self.assertTrue((footprint > floor[:, :2].min(axis=0)).all())
            self.assertTrue((footprint < floor[:, :2].max(axis=0)).all())

    @USD
    def test_handle_colliders_preserve_the_hanging_hole(self):
        from pxr import UsdGeom
        from scipy.spatial import ConvexHull

        e = Episode(NAME)
        collision = e.task.objects["Pan"].GetChild("Collision")
        self.assertTrue(collision.GetChildren())
        for prim in collision.GetChildren():
            points = np.asarray(UsdGeom.Mesh(prim).GetPointsAttr().Get())[:, :2]*1000
            planes = ConvexHull(points).equations
            # A 10 mm peg can pass through the handle without hitting a convex hull.
            self.assertGreater((planes[:, :2] @ [0, 212] + planes[:, 2]).max(), 5., prim.GetPath())


def collect(*, stroke=15., grasp=2, lift=48., tilt=0.):
    """Construct an independent spill and a turned pan with a single layer of beans."""
    e = Episode(NAME)
    e.fingers["Brush"] = grasp
    e.loads["Brush", "Bean1"] = .002
    e.tick()
    e.bodies["Bean1"].set(pose(y=stroke) @ e.start["Bean1"])
    e.tick()
    e.loads.clear()
    e.fingers.clear()
    e.fingers["Pan"] = 2
    pan = e.start["Pan"] @ pose(y=43, z=lift, yaw=31, tilt=tilt)
    e.bodies["Pan"].set(pan)
    for i, name in enumerate(BEANS):
        e.bodies[name].set(pan @ pose(-50+20*i, 90, 12.6))
        e.loads[name, "Pan"] = .002
    return e, pan


@USD
class CleanupTests(unittest.TestCase):
    def test_supported_lift_needs_a_stroke_and_an_uninterrupted_hold(self):
        self.assertFalse(collect(stroke=1.)[0].wait().success)
        self.assertFalse(collect(grasp=1)[0].wait().success)
        e, pan = collect()
        self.assertFalse(e.tick().success)
        e.loads.clear()  # Retain real contact evidence when a load sleeps in place.
        self.assertTrue(e.wait().success)
        e.bodies["Bean1"].set(pan @ pose(-50, 96, 12.6))
        self.assertFalse(e.tick().success)
        self.assertFalse(e.wait().success)
        for name in BEANS:
            e.loads[name, "Pan"] = .002
        self.assertTrue(e.wait().success)
        e.fingers["Pan"] = 1
        self.assertFalse(e.tick().success)

    def test_contact_below_a_pile_must_reach_the_pan(self):
        e, pan = collect()
        e.bodies["Bean2"].set(pan @ pose(-50, 90, 20))
        e.loads["Bean2", "Pan"] = 0.
        self.assertFalse(e.wait().success)
        e.loads["Bean2", "Bean1"] = .002
        e.loads["Bean1", "Pan"] = 0.
        e.loads["Bean1", "Bean2"] = .002
        self.assertFalse(e.wait().success)
        e.loads["Bean1", "Pan"] = .004
        self.assertTrue(e.wait().success)
        e.fingers["Bean2"] = 1
        self.assertFalse(e.tick().success)

    def test_full_tray_must_leave_the_table_and_be_still(self):
        self.assertFalse(collect(lift=5)[0].wait().success)
        self.assertFalse(collect(lift=23, tilt=-9)[0].wait().success)
        self.assertFalse(collect(tilt=15)[0].wait().success)
        e, pan = collect()
        # Even a full tray with uninterrupted contact must actually come to rest.
        for i in range(8):
            moved = pose(y=i*3.) @ pan
            e.bodies["Pan"].set(moved)
            for j, bean in enumerate(BEANS):
                e.bodies[bean].set(moved @ pose(-50+20*j, 90, 12.6))
            self.assertFalse(e.tick(20).success)
        self.assertTrue(e.wait().success)
        e.sim.physics_steps += 20
        self.assertFalse(e.tick().success)

    def test_underneath_on_ramp_or_dropped_are_not_collected(self):
        e, pan = collect()
        for pos in [(0, 90, 0), (0, 34, 8), (86, 94, 13), (0, 90, 56)]:
            e.bodies["Bean6"].set(pan @ pose(*pos))
            self.assertFalse(e.wait().success)
        e.bodies["Bean6"].set(e.start["Bean6"] @ pose(z=-40))
        self.assertEqual(e.tick().failure, "bean_dropped")
        e.bodies["Bean6"].set(pan @ pose(50, 90, 12.6))
        self.assertFalse(e.wait().success)
        self.assertEqual(e.task.outcome.failure, "bean_dropped")


if __name__ == "__main__":
    unittest.main()
