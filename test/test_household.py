"""Check decision pairs, sparse physical scoring and gripper contact isolation without a policy."""

from collections import Counter
from importlib.util import find_spec
from itertools import product
import unittest
from unittest.mock import Mock

import numpy as np
import torch

from tasks.core.contact_sensors import Contacts
from tasks.registry import load_task
from tasks.definitions import fit_clevis_pin, serve_tea_tin, set_dosing_volume
from test.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class LayoutTests(unittest.TestCase):
    def test_every_answer_is_paired_with_every_start(self):
        seeds = load_task("fit_clevis_pin").config.evaluation_seeds
        cases = [fit_clevis_pin.layout(seed) for seed in seeds]
        self.assertEqual({(offset, np.sign(start)) for offset, start in cases},
                         set(product((-9, 0, 9), (-1, 1))))
        self.assertGreater(min(abs(offset + start) for offset, start in cases), 16.)
        self.assertLess(max(abs(start) for _, start in cases), 30.)
        self.assertGreater(len(set(cases)), 50)

    def test_cylinder_calibration(self):
        task = load_task("set_dosing_volume")
        seeds = task.config.evaluation_seeds
        origins = np.array([set_dosing_volume.placement(seed) for seed in seeds])
        self.assertEqual(len(np.unique(origins.round(1), axis=0)), len(seeds))
        cases = Counter((*set_dosing_volume.layout(seed), set_dosing_volume.target_ml(seed)) for seed in seeds)
        self.assertEqual(set(cases), set(product((0, 13, 26), (38, 99), (40, 50, 60))))
        self.assertGreaterEqual(min(cases.values()), 3)
        for zero, start, ml in cases:
            target = zero + ml*1000/(np.pi*17**2)
            self.assertGreater(abs(target-start), 5.)
            self.assertAlmostEqual(set_dosing_volume.capacity_ml(target, zero-113), ml)
            self.assertGreater(set_dosing_volume.capacity_ml(target+2, zero-113), ml+1.5)

    def test_distant_arm_links_cannot_form_a_grasp(self):
        sensor = Contacts.__new__(Contacts)
        sensor._view = Mock()
        sensor._dt, sensor._count, sensor._pairs = .004, 1, [(1, 2), (4, 5)]
        force = torch.zeros((1, 7, 3))
        sensor._view.get_contact_force_matrix.return_value = force
        force[0, 0, 2] = 1.
        saved = sensor.read(.02)
        self.assertTrue(saved.released)
        force.zero_()
        self.assertEqual(saved.support[0, 2], 1.)  # Later PhysX updates cannot mutate this sample.
        force[0, 1, 1] = 1.  # Camera or arm link.
        single = sensor.read(.02)
        self.assertFalse(single.released or single.touched or single.pinched)
        force[0, [2, 5], 0] = 1.
        self.assertTrue(sensor.read(.02).touched)
        self.assertFalse(sensor.read(.02).pinched)
        force[0, 3, 0] = -1.
        self.assertTrue(sensor.read(.02).pinched)

    @USD
    def test_slide_rounding_at_limits(self):
        from pxr import Usd
        from tasks.core.instrument_task import set_slide_start

        for end in (34, 109, 109.01):
            stage = Usd.Stage.CreateInMemory()
            task = load_task("set_dosing_volume")
            task.setup(stage, seed=0)
            plunger = task.device.GetChild("Plunger")
            if end > 109:
                with self.assertRaises(ValueError):
                    set_slide_start(plunger, end)
            else:
                set_slide_start(plunger, end)
                self.assertAlmostEqual(plunger.GetAttribute("xformOp:translate").Get()[0], end*.001)


@USD
class ScoringTests(unittest.TestCase):
    def test_clevis_requires_contact_on_both_controls_and_a_protruding_pin(self):
        for seed in load_task("fit_clevis_pin").config.evaluation_seeds:
            e = Episode("fit_clevis_pin", seed)
            dx, _ = fit_clevis_pin.layout(seed)
            base = e.start["Clevis/Frame"]
            axis_z = 1000 * np.linalg.solve(base, e.start["Clevis/Pin"])[2, 3]
            e.bodies["Clevis/Lug"].set(base @ pose(-dx, 0, axis_z))
            e.fingers["Clevis/Lug"] = 1
            self.assertTrue(e.tick().metrics["slid"])
            e.fingers.clear()
            e.bodies["Clevis/Pin"].set(base @ pose(0, 36, axis_z))
            self.assertFalse(e.wait().success)
            e.fingers["Clevis/Pin"] = 1
            e.bodies["Clevis/Pin"].set(base @ pose(0, 31, axis_z))
            self.assertTrue(e.tick().metrics["pressed"])
            e.fingers.clear()
            self.assertFalse(e.wait().success)
            e.bodies["Clevis/Pin"].set(base @ pose(0, 36, axis_z))
            self.assertTrue(e.wait().success)

    def test_measuring_volume_uses_selected_zero_and_requires_release(self):
        for seed in load_task("set_dosing_volume").config.evaluation_seeds:
            e = Episode("set_dosing_volume", seed)
            zero, _ = set_dosing_volume.layout(seed)
            base = e.start["Measure/Frame"]
            ml = set_dosing_volume.target_ml(seed)
            self.assertIn(f" {ml} mL", e.task.instruction)
            self.assertNotIn("{", e.task.instruction)
            x = zero + ml*1000/(np.pi*17**2)
            e.bodies["Measure/Plunger"].set(base @ pose(x, 0, 64))
            self.assertFalse(e.wait().success)
            e.fingers["Measure/Plunger"] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
            e.bodies["Measure/Plunger"].set(base @ pose(x + 2., 0, 64))
            self.assertFalse(e.wait().success)
            e.bodies["Measure/Plunger"].set(base @ pose(x, 0, 64))
            result = e.wait()
            self.assertTrue(result.success, result)
            self.assertAlmostEqual(result.metrics["capacity_ml"], ml, places=4)

    def test_serve_correct_blend_then_close_drawer(self):
        for seed in load_task("serve_tea_tin").config.evaluation_seeds:
            e = Episode("serve_tea_tin", seed)
            drawer = e.task.objects["Chest"].GetChild("Drawer")
            order = drawer.GetVariantSet("Order").GetVariantSelection().split("_")
            key = serve_tea_tin.TINS[order.index("MINT")]
            for tin in serve_tea_tin.TINS:
                self.assertFalse(e.task.objects[tin].GetVariantSets().GetNames())
            e.fingers["Chest/Drawer"] = 1
            for name in ("Chest/Drawer", *serve_tea_tin.TINS):
                e.bodies[name].set(pose(x=-116) @ e.start[name])
            self.assertTrue(e.tick().metrics["opened"])
            e.fingers = {key: 2}
            e.bodies[key].set(pose(x=-116, z=75) @ e.start[key])
            self.assertTrue(e.tick().metrics["lifted"])
            e.fingers.clear()
            e.bodies[key].set(e.start["Saucer"] @ e.task._centre)
            e.loads[key, "Saucer"] = 1.
            status = e.wait()
            self.assertFalse(status.success)
            self.assertTrue(status.metrics["served"])
            e.loads.clear()
            e.bodies["Chest/Drawer"].set(e.start["Chest/Drawer"])
            self.assertFalse(e.tick().metrics["others_in_place"])
            for other in set(serve_tea_tin.TINS)-{key}:
                e.bodies[other].set(e.start[other])
            self.assertTrue(e.wait().success)

    def test_tea_rejects_overhang_wrong_tin_and_unopened_drawer(self):
        e = Episode("serve_tea_tin")
        plate = e.start["Saucer"] @ e.task._centre
        item = e.task._item
        other = next(k for k in serve_tea_tin.TINS if k != item)
        e.bodies[other].set(plate)
        self.assertFalse(e.tick().metrics["served"])
        e.bodies[other].set(e.start[other])
        e.bodies[item].set(plate @ pose(x=17))
        self.assertFalse(e.tick().metrics["served"])
        e.bodies[item].set(plate)
        e.loads[item, "Saucer"] = 1.
        self.assertFalse(e.wait().success)
