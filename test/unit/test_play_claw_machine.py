"""One-credit controls, load release, and front/back ambiguity of a real prize crane."""

from importlib.util import find_spec
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from tasks.definitions.play_claw_machine import FRONT, CraneController, layout
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


class Controls(unittest.TestCase):
    def test_glass_render_settings_end_with_the_episode(self):
        from env.environment import Environment
        from tasks.registry import load_task

        task = load_task("play_claw_machine", check_assets=False)
        overrides = Environment().render_settings
        stage = SimpleNamespace(GetMetadataByDictKey=lambda *_: overrides)
        depth = "/rtx/rtpt/maxBounces"
        glass = "/rtx/rtpt/maxSpecularAndTransmissionBounces"
        values = {depth: 4}
        settings = SimpleNamespace(get=values.get, set=values.__setitem__, destroy_item=values.pop)
        carb = SimpleNamespace(settings=SimpleNamespace(get_settings=lambda: settings))
        with patch.dict("sys.modules", {"carb": carb}):
            with task.simulation_options(stage):
                self.assertEqual(values, {depth: 8, glass: 8})
            self.assertEqual(values, {depth: 4})
            overrides["rtx:rtpt:maxBounces"] = values[depth] = 12
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                with task.simulation_options(stage):
                    self.assertEqual(values, {depth: 12, glass: 8})
                    raise RuntimeError("interrupted")
            self.assertEqual(values, {depth: 12})

    def test_each_seat_can_hold_the_bear(self):
        seats = {layout(seed) for seed in seeds_for("play_claw_machine")}
        self.assertEqual(seats, set(range(4)))

    def test_stick_dead_zone_limits_and_one_shot(self):
        winch = CraneController()
        dt = .004
        for _ in range(50):
            winch.advance(dt, np.array([-1., 2.1]), 3.4, 181.)
        self.assertIsNone(winch.elapsed)
        np.testing.assert_allclose(winch.xy, winch.home)
        for _ in range(410):
            winch.advance(dt, np.array([10., -11.]), 0., 181.)
        np.testing.assert_allclose(winch.xy, [316., -218.])
        xy, span, _ = winch.advance(dt, np.zeros(2), 4., 181.)
        start = xy.copy()
        # Leave sufficient line paid out to observe the take-up stage and
        # the powered lift separately, even with a high obstruction.
        for _ in range(150):
            xy, span, opening = winch.advance(dt, np.ones(2)*-10, 5., span)
        np.testing.assert_allclose(xy, start)
        self.assertGreater(span, winch.short_mm)
        self.assertEqual(opening, winch.open_deg)
        # A short interruption should not trip the slack switch.
        for _ in range(5):
            winch.advance(dt, np.zeros(2), 0., span-8.)
        self.assertIsNone(winch.stop)
        for _ in range(8):
            winch.advance(dt, np.zeros(2), 0., span-8.)
        self.assertIsNotNone(winch.stop)
        self.assertLess(winch.cable_mm, winch.long_mm)
        for _ in range(160):
            _, span, opening = winch.advance(dt, np.zeros(2), 0., span)
        self.assertAlmostEqual(span, winch.take_up_mm)
        self.assertLess(span, winch.cable_mm)
        self.assertLess(opening, 0.)
        # The main lift overlaps the final part of jaw closure.
        for _ in range(90):
            _, span, opening = winch.advance(dt, np.zeros(2), 0., span)
        self.assertAlmostEqual(opening, 0)
        self.assertLess(span, winch.take_up_mm)
        for _ in range(1800):
            xy, span, opening = winch.advance(dt, np.ones(2)*11, 5., span)
        np.testing.assert_allclose(xy, winch.chute)
        self.assertAlmostEqual(opening, winch.release_deg)
        self.assertLess(opening, winch.open_deg)
        for _ in range(1200):
            xy, span, opening = winch.advance(dt, np.ones(2)*11, 5., span)
        self.assertAlmostEqual(span, winch.short_mm)
        self.assertEqual(opening, winch.open_deg)
        np.testing.assert_allclose(xy, winch.chute)


@unittest.skipUnless(find_spec("pxr"), "Use bash scripts/usd_python.sh")
class Cabinet(unittest.TestCase):
    def test_console_faces_player_and_side_view_separates_the_two_rows(self):
        from env.camera.config import load_config
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        camera = load_config().cameras["cam_head"]
        half = np.asarray(camera.resolution) / 2
        focal = half / np.tan(np.radians(camera.fov) / 2)
        head = offline_chains()["C"]
        views = load_views("play_claw_machine")
        for seed in seeds_for("play_claw_machine"):
            with self.subTest(seed=seed):
                e = Episode("play_claw_machine", seed)
                case = e.start["Crane/Case"]
                np.testing.assert_allclose(case[:3, :3], np.eye(3), atol=1e-6)
                controls = [e.start[name][1, 3] for name in ("Crane/Button", "Crane/Stick")]
                self.assertLessEqual(abs(np.mean(controls)), .0071)
                models = e.task.config.objects
                self.assertEqual([k for k, v in models.items() if v.asset == "plush_bear"], ["Bear"])

                # Compare the same nominal seats at plush mid-height, independent
                # of which toy occupies them or how it tips while settling.
                seats = 1000 * np.array([models[k].position for k in FRONT])
                seats += 1000 * case[:3, 3] + [0., 0., 50. - TABLE_HEIGHT]
                for name in ("front glass", "side glass"):
                    eye = head.fk(views[name]["q"][-1])
                    rays = (seats-eye[:3, 3]) @ eye[:3, :3]
                    self.assertTrue(np.all(rays[:, 2] < 0))
                    centres = focal * rays[:, :2] / -rays[:, 2:]
                    self.assertTrue(np.all(abs(centres) < half))
                    separation = abs(centres[:2, 0] - centres[2:, 0])
                    if name == "front glass":
                        self.assertLess(separation.max(), 16.)
                    else:
                        self.assertGreater(separation.min(), 36.)

    def test_canopy_bears_cannot_match_the_prize_description(self):
        episode = Episode("play_claw_machine")
        case = episode.stage.GetPrimAtPath("/World/Crane/Case")
        # Samples on the roof use the same scarf as the prize. They have to
        # stay visually distinct even from above the glass.
        bears = [child for child in case.GetChildren()
                 if any(spec.layer.realPath.endswith("/plush_bear/display.usda") for spec in child.GetPrimStack())]
        self.assertTrue(bears)
        for bear in bears:
            coat = bear.GetVariantSet("coat")
            self.assertIn(coat.GetVariantSelection(), coat.GetVariantNames())
            self.assertIn(coat.GetVariantSelection(), {"cream", "blue", "pink", "mint"})

    def test_cabinet_is_floor_loaded_and_all_prizes_are_free(self):
        from pxr import UsdPhysics

        e = Episode("play_claw_machine")
        self.assertEqual(e.task.config.table, "robot_island")
        prizes = set(e.task.objects)-{"Crane"}
        self.assertGreaterEqual(len(prizes), 20)
        self.assertTrue(prizes <= e.bodies.keys())
        self.assertLess(abs(e.start["Crane/Case"][2, 3]), .0001)
        for prim in e.stage.Traverse():
            if prim.IsA(UsdPhysics.Joint):
                joint = UsdPhysics.Joint(prim)
                for target in joint.GetBody0Rel().GetTargets()+joint.GetBody1Rel().GetTargets():
                    self.assertTrue(str(target).startswith("/World/Crane/"))
        self.assertTrue(e.stage.GetPrimAtPath("/World/Crane/Cable").IsA(UsdPhysics.DistanceJoint))

    def test_only_real_button_travel_spends_the_credit(self):
        e = Episode("play_claw_machine")
        t = e.task
        t.before_step()
        self.assertIsNone(t.controller.elapsed)
        self.assertEqual(tuple(t._segments.Get()), (0., 0., 0.))
        base = e.start["Crane/Button"]
        e.bodies["Crane/Button"].set(base @ pose(z=-5))
        t.before_step()
        self.assertIsNotNone(t.controller.elapsed)
        self.assertEqual(t._segments.Get(), t._lit)
        self.assertGreater(t._lit[0], 1.)
        self.assertFalse(e.wait().success)

    def test_winch_length_matches_the_reeving_and_the_solver_allowance(self):
        from pxr import UsdGeom

        e = Episode("play_claw_machine")
        task = e.task
        task.before_step()
        payout = task.controller.short_mm
        self.assertAlmostEqual(np.linalg.norm(task._wire)*1000, payout, places=3)
        self.assertAlmostEqual(task._cable.Get()*1000 + 25., payout, places=3)
        cable = e.stage.GetPrimAtPath("/World/Crane/Cable")
        self.assertTrue(cable.GetAttribute("physxPhysicsDistanceJoint:springEnabled").Get())
        # Paying out the winch must not stretch the diameter with the length.
        leads = e.stage.GetPrimAtPath("/World/Crane/Trolley/Wire")
        for drop in [0, 125, 280]:
            e.bodies["Crane/Head"].set(e.start["Crane/Head"] @ pose(z=-drop))
            task.before_step()
            for name, width in [("Lift", .0032), ("Flex", .0046)]:
                curve = UsdGeom.BasisCurves(leads.GetChild(name))
                self.assertAlmostEqual(curve.GetWidthsAttr().Get()[0], width)
                self.assertAlmostEqual(curve.GetPointsAttr().Get()[-1][2], -(payout+drop)/1000, places=5)

    def test_miss_or_target_still_in_transit(self):
        e = Episode("play_claw_machine")
        case = e.start["Crane/Case"]
        e.loads["Bear", "Crane/Case"] = .76
        e.bodies["Penguin"].set(case @ pose(105, 192, 324))
        self.assertFalse(e.wait().success)
        # Entering via the push flap doesn't count, even after spending the credit.
        e.bodies["Bear"].set(case @ pose(100, 205, 324))
        self.assertFalse(e.wait().success)
        e.bodies["Crane/Button"].set(e.start["Crane/Button"] @ pose(z=-5))
        e.task.before_step()
        self.assertFalse(e.wait().success)
        self.assertFalse(e.tick().metrics["through_chute"])
        for z in (1060, 800, 660, 511):
            e.bodies["Bear"].set(case @ pose(124, 205, z))
            self.assertFalse(e.wait().success)
        self.assertTrue(e.tick().metrics["through_chute"])
        e.bodies["Bear"].set(case @ pose(100, 205, 324))
        e.loads["Bear", "Crane/Finger0"] = .3
        self.assertFalse(e.wait().success)
        e.loads.clear()
        self.assertFalse(e.wait().success)
        e.loads["Bear", "Crane/Case"] = .72
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        e.fingers["Bear"] = 1
        self.assertFalse(e.tick().success)
        e.fingers.clear()
        e.loads.clear()
        e.loads["Bear", "Penguin"] = .72
        e.bodies["Bear"].set(case @ pose(105, 195, 403))
        self.assertTrue(e.wait().success)

    def test_plush_contact_jitter_and_sustained_rocking(self):
        e = Episode("play_claw_machine")
        rest = e.task._rest
        data = e.bodies["Bear"].data

        def tick(mm_s, rad_s, placed=True):
            e.sim.physics_steps += 1
            data.root_lin_vel_w[0, 0] = mm_s*.001
            data.root_ang_vel_w[0, 1] = rad_s
            return rest.update(placed=placed, contact=True)

        for _ in range(130):
            tick(.8, .015)
        # A single 4 ms contact correction moves the toy less than 0.05 mm
        # and rotates it by less than 0.3 degrees.
        self.assertGreater(tick(12., 1.22), .5)
        for i in range(25):
            duration = tick((-1)**i * 11., 0.)
        self.assertEqual(duration, 0.)
        for _ in range(150):
            duration = tick(0., 0.)
        self.assertGreater(duration, .5)
        for i in range(25):
            duration = tick(0., (-1)**i * .19)
        self.assertEqual(duration, 0.)
        for _ in range(150):
            duration = tick(0., 0.)
        self.assertGreater(duration, .5)
        self.assertEqual(tick(0., 0., placed=False), 0.)
        self.assertEqual(tick(0., 0.), 0.)
