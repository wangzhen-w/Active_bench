"""Counterfactuals retain the request and every unrelated prop."""

from importlib.util import find_spec
import unittest

import numpy as np

from tasks.registry import load_task
from test.demos.catalog import CATALOG
from test.physics.check_response_pairs import TARGET_AXES, other_answer


@unittest.skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class ResponsePairs(unittest.TestCase):
    @staticmethod
    def assemble(name, seed):
        from pxr import Usd, UsdGeom

        task = load_task(name)
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=seed)
        transforms = UsdGeom.XformCache()
        poses = {k: np.asarray(transforms.GetLocalToWorldTransform(obj)).copy()
                 for k, obj in task.objects.items()}
        return task, poses

    def test_target_pairs_keep_the_same_request_and_unrelated_placements(self):
        for name, axis in TARGET_AXES.items():
            with self.subTest(task=name):
                seed = CATALOG[name]["seed"]
                task, poses = self.assemble(name, seed)
                with other_answer(name):
                    other, changed = self.assemble(name, seed)
                self.assertEqual(other.instruction, task.instruction)
                self.assertEqual(poses.keys(), changed.keys())
                moved = {k for k in poses if not np.array_equal(poses[k], changed[k])}
                if axis == "crane.seat":
                    from tasks.definitions.play_claw_machine import FRONT, layout

                    seat = layout(seed)
                    # Each seat assignment swaps its occupant with the first
                    # seat. The two displaced toys can be different.
                    self.assertEqual(moved, {"Bear", FRONT[seat], FRONT[seat ^ 2]})
                    delta = abs(changed["Bear"][3, :3] - poses["Bear"][3, :3])
                    self.assertGreater(delta[0], .12)
                    self.assertLess(delta[1], .005)
                elif axis == "Nut.y":
                    self.assertEqual(moved, {"Nut"})
                    self.assertGreater(abs(changed["Nut"][3, 1] - poses["Nut"][3, 1]), .09)
                elif axis == "monitor.socket":
                    self.assertFalse(moved)
                    self.assertEqual(task.offset, other.offset)
                    self.assertNotEqual(task.socket, other.socket)
                elif axis == "usb.connections":
                    self.assertFalse(moved)
                    self.assertEqual(task.order.index("W"), other.order.index("W"))
                    self.assertEqual(task.order.index("K"), other.mouse)
                    self.assertEqual(other.order.index("K"), task.mouse)
