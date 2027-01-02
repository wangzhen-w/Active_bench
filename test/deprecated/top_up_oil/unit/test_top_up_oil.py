"""Oil displacement, physical film transfer and outcome-only scoring."""

import unittest
from unittest.mock import Mock, patch

import numpy as np

from tasks.definitions import top_up_oil as oil
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


class CircuitTests(unittest.TestCase):
    def test_stroke_volume_and_check_valves(self):
        pump = oil.OilCircuit(13., 29.)
        initial = pump.volume_ml
        for pos in [0., .025, .045, .01]*100:
            pump.step(pos, .004)
        self.assertEqual(pump.dispensed_ml, 0.)
        pump.step(16., .004)
        self.assertAlmostEqual(pump.dispensed_ml, np.pi*.4*15.85)
        self.assertAlmostEqual(pump.volume_ml, initial)
        for pos in [16., 15.92, 15.87, 16.]*50:
            pump.step(pos, .004)
        self.assertAlmostEqual(pump.dispensed_ml, np.pi*.4*15.85)
        pump.step(40., .004)
        sent = np.pi*.4*31.85
        self.assertAlmostEqual(pump.dispensed_ml, sent)
        self.assertAlmostEqual(pump.volume_ml+pump.pending_ml, initial+sent-29.)
        self.assertGreater(pump.pending_ml, 10.)
        for pos in np.linspace(32., 0., 400):
            pump.step(pos, .004)
        self.assertLess(pump.pending_ml, .001)
        self.assertAlmostEqual(pump.dispensed_ml, sent)
        self.assertAlmostEqual(pump.seated_level(), 13.+(sent-29.)*1000./(oil.AREA_MM2-oil.BLADE_MM2))

    def test_well_depth_and_blade_displacement(self):
        for level in oil.START_MM:
            charge = oil.OilCircuit(level, 0.)
            h, wet = charge.surface(pose(z=4.))
            self.assertAlmostEqual(h, 4.+level)
            self.assertEqual(wet.sum(), level)
            for outside in (pose(x=48.), pose(y=60.), pose(z=83.)):
                free, dry = charge.surface(outside)
                self.assertFalse(dry.any())
                self.assertLess(free, h)
                self.assertAlmostEqual(free*oil.AREA_MM2, charge.volume_ml*1000.)
            _, wet = charge.surface(pose(z=7.))
            self.assertEqual(wet.sum(), level-3.)

    def test_only_contacting_fibres_remove_oil_and_the_amount_balances(self):
        film = oil.Film()
        old = film.thickness.copy()
        front = pose(x=1.86, z=50.)
        film.wipe(0, front, .18, .004)
        for where, force in [(pose(x=1.86, z=32.), 0.), (pose(x=8., z=30.), .18),
                             (pose(x=1.86, y=55., z=12.), .18)]:
            film.wipe(0, where, force, .004)
        np.testing.assert_array_equal(film.thickness, old)
        film.wipe(0, front, .18, .004)
        np.testing.assert_array_equal(film.thickness[1], old[1])
        np.testing.assert_array_equal(film.thickness[0, :, 50:], old[0, :, 50:])
        self.assertLess(film.thickness[0, :, :47].max(), .1)
        for side in (0, 1):
            delta_ul = (old[side]-film.thickness[side]).sum()*.25*.001
            self.assertAlmostEqual(delta_ul, film.absorbed_ul[side])

    def test_early_withdrawal_leaves_a_short_line_and_air_does_not_clean_it(self):
        film = oil.Film()
        film.thickness.fill(0.)
        for offset in (pose(x=50.), pose(y=55.), pose(z=60.)):
            film.immerse(offset, 17., .1)
        self.assertFalse(film.thickness.any())
        volume_ml = film.immerse(pose(z=8.), 17., .024)
        self.assertAlmostEqual(volume_ml*1000., film.thickness.sum()*.25*.001)
        self.assertAlmostEqual(film.polygons(0)[:, :, 2].max(), 9., delta=.25)
        film.immerse(pose(z=4.), 17., .024)
        self.assertEqual(film.immerse(pose(z=93.), 17., 7.), 0.)
        self.assertAlmostEqual(film.polygons(0)[:, :, 2].max(), 13., delta=.25)

    def test_layouts_include_full_and_empty_line_at_the_same_initial_level(self):
        bank = [oil.layout(seed) for seed in seeds_for("top_up_oil")]
        self.assertEqual({e.variant for e in bank}, set(oil.START_MM))
        air = [e.setting for e in bank if e.variant == max(oil.START_MM)]
        self.assertLess(min(air), 1.)
        self.assertGreater(max(air), 35.)


class OilScoreTests(unittest.TestCase):
    def setUp(self):
        try:
            from pxr import Usd  # noqa: F401
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for USD checks")

    @staticmethod
    def episode():
        e = Episode("top_up_oil", seed=3)
        e.loads[oil.STICK, oil.CASE] = .56
        e.loads[oil.CASE, oil.TABLE] = 60.
        return e

    @staticmethod
    def pump(e, n):
        for _ in range(n):
            e.bodies[oil.PISTON].set(e.start[oil.PISTON] @ pose(z=-32.))
            e.tick()
            e.bodies[oil.PISTON].set(e.start[oil.PISTON])
            e.tick()

    def test_same_scene_and_splash_different_fresh_lines_and_outcomes(self):
        from test.physics.check_response_pairs import other_answer
        first = self.episode()
        with other_answer("top_up_oil"):
            second = self.episode()
        self.assertEqual(first.task.instruction, second.task.instruction)
        for body, start in first.start.items():
            np.testing.assert_array_equal(start, second.start[body])
        for e, level in ((first, 13.), (second, 20.)):
            task = e.task
            mark = task._marks[0]
            self.assertEqual(oil.read_line(mark), 46.)
            # A cleared mesh must not give its old reading.
            task._film.thickness.fill(0.)
            task._film.dirty = True
            task._display(4.+level)
            self.assertEqual(oil.read_line(mark), 0.)
            task._film.immerse(pose(z=4.), task._oil.surface(pose(z=4.))[0], .03)
            task._display(4.+level)
            self.assertEqual(oil.read_line(mark), level)
            self.pump(e, 5)
        self.assertTrue(first.tick(400).success)
        self.assertEqual(second.tick(400).failure, "overfilled")

    def test_same_charge_different_hose_priming_changes_the_last_press(self):
        dry = self.episode()
        with patch.object(oil, "sample_uniform", return_value=0.):
            primed = self.episode()
        self.assertEqual(dry.stage.GetRootLayer().ExportToString(), primed.stage.GetRootLayer().ExportToString())
        for e in (dry, primed):
            self.pump(e, 4)
        self.assertFalse(dry.tick(400).success)
        self.assertTrue(primed.tick(400).success)
        for e in (dry, primed):
            self.pump(e, 1)
        self.assertTrue(dry.tick(400).success)
        self.assertEqual(primed.tick().failure, "overfilled")

    def test_demonstrator_uses_both_exposed_lines_without_the_circuit(self):
        from test.demos.driver import Pilot

        e = self.episode()
        task = e.task
        del task.seed, task._oil, task._film, task.outcome

        def presses(first, second):
            pilot = Mock(spec=Pilot)
            pilot.fixture.return_value = np.eye(4)
            pilot.rotation.side_effect = Pilot.rotation
            pilot.vertical.side_effect = Pilot.vertical

            def show(seconds, tag=None):
                if tag in ("fresh line", "check rise"):
                    film = oil.Film()
                    film.thickness.fill(0.)
                    film.immerse(pose(z=4.), 4.+(first if tag == "fresh line" else second), .03)
                    oil.draw(task._marks[0], film.polygons(0))

            pilot.hold.side_effect = show
            task.play_once(pilot)
            return [cmd.args[1][2] for cmd in pilot.move.call_args_list
                    if cmd.kwargs["tag"].startswith("pump ") or cmd.kwargs["tag"] == "finish pumping"]

        full = presses(13., 33.)
        enough = presses(13., 39.)
        partial = presses(20., 36.)
        self.assertEqual(len(full), 5)
        self.assertEqual(enough, full[:4])
        self.assertEqual(partial[:-1], full[:3])
        self.assertAlmostEqual(partial[-1]-full[-1], 12.8)

    def test_correct_blind_fill_counts_and_overfill_is_irreversible(self):
        e = self.episode()
        self.assertFalse(e.wait().success)
        self.pump(e, 4)
        self.assertFalse(e.tick(400).success)
        self.pump(e, 1)
        self.assertFalse(e.wait().success)
        result = e.tick(300)
        self.assertTrue(result.success)
        self.assertEqual(result.metrics["front_ul"], 0.)
        self.pump(e, 1)
        self.assertEqual(e.tick().failure, "overfilled")
        e.hold(oil.STICK)
        self.assertEqual(e.wait().failure, "overfilled")

    def test_support_alignment_contact_motion_and_sleep(self):
        e = self.episode()
        self.pump(e, 5)
        self.assertTrue(e.tick(400).success)
        loads = e.loads
        e.loads = {}
        self.assertTrue(e.wait().success)
        stick = e.bodies[oil.STICK]
        stick.set(e.start[oil.STICK] @ pose(x=.3))
        self.assertFalse(e.wait().success)
        e.loads = loads
        for offset in [pose(x=2.45), pose(z=1.7), pose(tilt=4.), pose(yaw=18.), pose(tilt=180.)]:
            stick.set(e.start[oil.STICK] @ offset)
            self.assertFalse(e.tick().metrics["seated"])
        stick.set(e.start[oil.STICK])
        turn = e.start[oil.CASE] @ pose(tilt=4.) @ np.linalg.inv(e.start[oil.CASE])
        for key in (oil.CASE, oil.PISTON, oil.STICK):
            e.bodies[key].set(turn @ e.start[key])
        self.assertFalse(e.tick().metrics["supported"])
        for key in (oil.CASE, oil.PISTON, oil.STICK):
            e.bodies[key].set(e.start[key])
        e.bodies[oil.PISTON].set(e.start[oil.PISTON] @ pose(z=-2.5))
        self.assertFalse(e.wait().metrics["released"])
        e.bodies[oil.PISTON].set(e.start[oil.PISTON])
        for key in [oil.STICK, oil.CASE, oil.PISTON, oil.BED, *oil.PADS]:
            e.fingers[key] = 1
            self.assertFalse(e.tick().metrics["released"])
            e.fingers.clear()
        e.loads[oil.STICK, oil.BED] = .2
        self.assertFalse(e.wait().success)
        del e.loads[oil.STICK, oil.BED]
        stick.data.root_lin_vel_w[0, 0] = .01
        self.assertFalse(e.wait().success)
        stick.data.root_lin_vel_w.zero_()
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
