"""The heating decision, the free slice and its final support are independent checks."""

from importlib.util import find_spec
from itertools import product
from unittest import TestCase, skipUnless

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.definitions.toast_bread import CASE, RACK, ToastBread, in_slot, shade
from tasks.registry import load_task
from tasks.rounds import round_layouts
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


class ToastLayouts(TestCase):
    def test_start_and_heating_rate_vary_independently(self):
        task = load_task("toast_bread", check_assets=False)
        layouts = [ToastBread.layout_key(s) for s in seeds_for("toast_bread")]
        self.assertEqual({(k.setting, k.variant) for k in layouts},
                         set(product((.03, .19, .35, .47), (.036, .051, .066))))
        rounds = round_layouts("toast_bread", 0)
        self.assertEqual(len({task.instruction_for(s) for s in rounds}), 1)
        for i in (0, 1):
            self.assertEqual(len({task.layout_key(s).offsets_mm[i] for s in rounds}), 50)
        # No fixed duration of heating can satisfy both extremes.
        low, high = task.config.success.golden
        self.assertGreater((low-.03)/.036, (high-.47)/.066)
        self.assertGreater(shade(.3)[1], shade(low)[1])
        self.assertGreater(shade(high)[1], shade(1.)[1])

    def test_rack_must_be_lowered_and_occupied(self):
        self.assertTrue(in_slot(.8, pose(z=74)))
        self.assertFalse(in_slot(12., pose(z=74)))
        self.assertFalse(in_slot(0., pose(z=148)))
        self.assertFalse(in_slot(0., pose(x=28, z=74)))
        self.assertFalse(in_slot(0., pose(z=74, yaw=90)))


@skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class ToastPhysics(TestCase):
    @staticmethod
    def heat(e, seconds):
        e.sim.settings.render_interval = 10
        for _ in range(round(seconds/e.sim.settings.dt)):
            e.task.before_step()
            e.sim.physics_steps += 1
        return e.tick()

    def test_identical_start_and_blind_timer_leave_the_slower_slice_pale(self):
        from test.physics.check_response_pairs import other_answer

        fast = Episode("toast_bread", 2)
        with other_answer("toast_bread"):
            slow = Episode("toast_bread", 2)
        self.assertEqual(fast.task.instruction, slow.task.instruction)
        self.assertEqual(fast.stage.GetRootLayer().ExportToString(), slow.stage.GetRootLayer().ExportToString())
        self.assertTrue(self.heat(fast, 10.).metrics["golden"])
        self.assertFalse(self.heat(slow, 10.).metrics["golden"])
        self.assertLess(fast.task._colour.Get()[1], slow.task._colour.Get()[1])
        self.serve(slow)
        self.assertFalse(slow.wait().success)

    def test_raising_stops_heat_and_lowering_resumes_it_without_a_reset(self):
        from pxr import UsdPhysics

        e = Episode("toast_bread", 2)
        lift = UsdPhysics.PrismaticJoint(e.stage.GetPrimAtPath("/World/Toaster/Lift"))
        self.assertEqual(lift.GetAxisAttr().Get(), "Z")
        self.assertAlmostEqual(lift.GetUpperLimitAttr().Get(), .086, places=6)
        self.assertEqual(UsdPhysics.DriveAPI(lift, "linear").GetStiffnessAttr().Get(), 0.)
        self.assertEqual(len(e.bodies), 4)
        self.heat(e, 4.)
        before = e.task._progress
        for link in ("Slice", RACK):
            e.bodies[link].set(e.start[link] @ pose(z=82.))
        self.assertFalse(self.heat(e, 3.).metrics["powered"])
        self.assertEqual(e.task._progress, before)
        np.testing.assert_allclose(e.task._colour.Get(), [*shade(before), 1.], rtol=1e-6)
        self.assertEqual(e.task._coils.Get()[0], 0.)
        self.assertEqual(e.task._lamp.Get(), 0.)
        for link in ("Slice", RACK):
            e.bodies[link].set(e.start[link])
        self.assertTrue(self.heat(e, 6.).metrics["golden"])
        self.assertGreater(e.task._coils.Get()[0], 0.)
        self.assertGreater(e.task._lamp.Get(), 0.)
        self.serve(e)
        self.assertTrue(e.wait().success)

    @staticmethod
    def flat(e, delta=None, angle=-90.):
        seat = e.start["Plate"] @ e.task._well @ pose(z=9.5)
        seat[:3, :3] = Rotation.from_euler("y", angle, degrees=True).as_matrix()
        e.bodies["Slice"].set(seat if delta is None else delta @ seat)

    @classmethod
    def serve(cls, e):
        e.hold("Slice", height=150.)
        cls.flat(e)
        e.task.before_step()
        e.loads[CASE, "Table/tabletop"] = 13.
        e.loads["Plate", "Table/tabletop"] = 4.6
        e.loads["Slice", "Plate"] = .34

    def test_real_grasp_flat_placement_and_plate_support_all_required(self):
        e = Episode("toast_bread", 2)
        self.heat(e, 10.)
        self.flat(e)
        e.task.before_step()
        self.assertFalse(e.wait().success)
        self.serve(e)
        for problem in (pose(x=35.), pose(y=42.), pose(z=3.)):
            self.flat(e, problem)
            self.assertFalse(e.wait().success)
        self.flat(e, angle=-67.)
        self.assertFalse(e.wait().success)
        self.flat(e, angle=90.)
        e.loads["Slice", "Plate"] = -.34
        self.assertFalse(e.wait().success)
        e.loads["Slice", "Plate"] = .34
        for name in ("Slice", "Plate", CASE, RACK):
            e.fingers[name] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        e.loads.clear()
        self.assertTrue(e.wait().success, "support persists while sleeping")
        self.flat(e, pose(z=10.))
        self.assertFalse(e.tick().success)
        self.flat(e)
        self.assertFalse(e.wait().success, "a new placement requires new supporting contact")

    def test_resting_on_the_plate_while_pinched_or_moving_is_not_served(self):
        e = Episode("toast_bread", 2)
        self.heat(e, 10.)
        self.serve(e)
        e.fingers["Slice"] = 2
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        e.bodies["Slice"].data.root_lin_vel_w[0, 0] = .006
        self.assertFalse(e.wait().success)
        e.bodies["Slice"].data.root_lin_vel_w.zero_()
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        e.fingers["Slice"] = 2
        self.assertFalse(e.tick().success)

    def test_taking_the_loaded_plate_off_the_table_ends_credit(self):
        e = Episode("toast_bread", 2)
        self.heat(e, 10.)
        self.serve(e)
        self.assertTrue(e.wait().success)
        e.bodies["Plate"].set(e.start["Plate"] @ pose(z=40.))
        self.flat(e, pose(z=40.))
        self.assertFalse(e.tick().success)
        e.loads["Plate", "Table/tabletop"] = 0.
        self.flat(e)
        e.bodies["Plate"].set(e.start["Plate"])
        self.assertFalse(e.wait().success)

    def test_overdone_is_irreversible_even_after_correct_serving(self):
        e = Episode("toast_bread", 5)
        self.assertEqual(self.heat(e, 7.).failure, "overdone")
        self.serve(e)
        self.assertFalse(e.wait().success)
        self.assertEqual(e.task.outcome.failure, "overdone")
