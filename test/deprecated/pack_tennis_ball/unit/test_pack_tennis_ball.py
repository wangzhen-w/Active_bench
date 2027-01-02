"""Only the rebound distinguishes the balls. Judge the complete released arrangement."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless

import numpy as np

from tasks.definitions.pack_tennis_ball import BALLS, RADIUS, TUBE, PackTennisBall
from tasks.registry import load_task
from tasks.rounds import round_layouts
from test.physics.fixtures import Episode, pose


class TennisLayouts(TestCase):
    def test_ball_condition_is_independent_of_the_starting_positions(self):
        layout = PackTennisBall.layout_key
        seeds = round_layouts("pack_tennis_ball", 0)
        self.assertEqual({layout(s).variant for s in seeds}, set(BALLS))
        self.assertEqual(len({layout(s).offsets_mm for s in seeds}), 50)
        task = load_task("pack_tennis_ball", check_assets=False)
        self.assertEqual(len({task.instruction_for(s) for s in seeds}), 1)


@skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class TennisTests(TestCase):
    def test_same_cover_mass_and_friction_on_both_sides(self):
        from pxr import UsdGeom, UsdPhysics

        selected = set()
        for seed in (0, 5):
            e = Episode("pack_tennis_ball", seed)
            spring, friction, mass = [], [], []
            for key in BALLS:
                ball = e.task.objects[key]
                sphere = UsdGeom.Sphere(ball.GetChild("Collision").GetChild("Ball"))
                self.assertAlmostEqual(1000*sphere.GetRadiusAttr().Get(), RADIUS)
                cover = UsdPhysics.MaterialAPI(ball.GetChild("Looks").GetChild("Felt"))
                friction.append(cover.GetDynamicFrictionAttr().Get())
                spring.append(cover.GetRestitutionAttr().Get())
                mass.append(UsdPhysics.MassAPI(ball).GetMassAttr().Get())
            self.assertEqual(friction[0], friction[1])
            self.assertEqual(mass[0], mass[1])
            self.assertLess(min(spring), .4)
            self.assertGreater(max(spring), .73)
            self.assertEqual(BALLS[np.argmax(spring)], e.task._good)
            selected.add(e.task._good)
        self.assertEqual(selected, set(BALLS))

    @staticmethod
    def seat(e, ball, delta):
        e.bodies[ball].set(e.start[TUBE] @ e.task._seat @ pose(z=RADIUS) @ delta)

    @staticmethod
    def stand(e):
        e.loads[TUBE, "Table/tabletop"] = 1.6
        e.loads[e.task._dead, "Table/tabletop"] = .56
        e.loads[e.task._good, TUBE] = .56

    def test_settled_ball_on_the_floor_is_enough_regardless_of_the_probe_used(self):
        for seed in (0, 5):
            e = Episode("pack_tennis_ball", seed)
            ball = e.task._good
            self.stand(e)
            self.seat(e, ball, pose())
            self.assertFalse(e.wait().success, "the ball was never held above the table")
            e.hold(ball, height=183)
            for bad in (pose(z=6), pose(x=7), pose(z=80)):
                self.seat(e, ball, bad)
                self.assertFalse(e.wait().success)
            self.seat(e, ball, pose(x=2, tilt=46))
            e.fingers[ball] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
            e.loads[ball, TUBE] = 0.
            self.assertFalse(e.wait().success, "the ball lacks contact with the tube")
            e.loads[ball, TUBE] = .56
            self.assertFalse(e.tick().success)
            self.assertTrue(e.wait().success)
            e.loads.clear()
            self.assertTrue(e.wait().success, "the same sleeping bodies still carry their load")
            e.bodies[e.task._dead].set(e.start[e.task._dead] @ pose(z=14))
            self.assertFalse(e.tick().success)
            e.bodies[e.task._dead].set(e.start[e.task._dead])
            self.assertFalse(e.wait().success, "support must be observed again after a second lift")

    def test_a_ball_can_settle_further_out_towards_a_vent_than_a_rib(self):
        e = Episode("pack_tennis_ball", 5)
        ball = e.task._good
        self.stand(e)
        e.hold(ball, height=183)
        self.seat(e, ball, pose(x=4., y=4.))
        self.assertFalse(e.wait().success, "the ball would intersect a rib")
        for offset in (pose(x=6.), pose(y=-6.)):
            self.seat(e, ball, offset)
            self.assertTrue(e.wait().success)

    def test_packing_the_flat_ball_losing_one_or_tipping_the_tube_fails(self):
        e = Episode("pack_tennis_ball", 5)
        self.stand(e)
        e.hold(e.task._dead, height=183)
        self.seat(e, e.task._dead, pose())
        e.loads[e.task._dead, TUBE] = .56
        self.assertFalse(e.wait().success)
        for item, delta, reason in (("Tube", pose(tilt=20), "tube_moved"),
                                    (e.task._dead, pose(z=-80), "ball_lost")):
            e = Episode("pack_tennis_ball", 5)
            e.bodies[item].set(e.start[item] @ delta)
            self.assertEqual(e.tick().failure, reason)
            e.bodies[item].set(e.start[item])
            e.hold(e.task._good, height=183)
            self.stand(e)
            self.seat(e, e.task._good, pose())
            self.assertFalse(e.wait().success)
