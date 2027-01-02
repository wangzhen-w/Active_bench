"""The three momentary keys have no fixed connection to the visible arrangement."""

from importlib.util import find_spec
from itertools import permutations, product
from unittest import TestCase, skipUnless

from tasks.definitions.light_display import KEYS, layout
from tasks.registry import load_task
from test.physics.fixtures import Episode, pose


class DisplayLayouts(TestCase):
    def test_switch_pairing_crosses_all_model_orders(self):
        choices = {layout(seed) for seed in range(1000)}
        self.assertEqual(choices, set(product(range(6), permutations(range(3)))))
        task = load_task("light_display", check_assets=False)
        self.assertEqual(len({task.instruction_for(seed) for seed in range(100)}), 1)


@skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class LightingTests(TestCase):
    @staticmethod
    def stroke(e, index, mm, contact=True):
        key = KEYS[index]
        e.bodies[key].set(e.start[key] @ pose(z=-mm))
        e.fingers[key] = int(contact)
        e.task.before_step()
        return e.tick()

    def test_fingertip_tap_switches_the_physical_source(self):
        for seed in (0, 6, 11):
            with self.subTest(seed=seed):
                e = Episode("light_display", seed)
                target = e.task._target
                channel = layout(seed)[1].index(target)
                wrong = (channel+1) % 3
                self.assertFalse(any(b.Get() for b in e.task._outputs))
                self.stroke(e, channel, .7)
                self.assertFalse(self.stroke(e, channel, .1, False).metrics["sailboat_lit"])
                self.stroke(e, channel, 2.)
                self.assertTrue(e.task._outputs[target].Get() > 0.)
                self.assertFalse(e.wait().success, "the gripper is still pressing")
                self.assertEqual(self.stroke(e, channel, 2.4).metrics["presses"], 1)
                self.stroke(e, channel, .1, False)
                self.assertTrue(e.wait().success)
                self.stroke(e, wrong, 2.)
                self.stroke(e, wrong, 0., False)
                self.assertFalse(e.wait().success, "two compartments remained lit")
                self.stroke(e, channel, 2.)
                self.stroke(e, channel, 0., False)
                self.assertFalse(e.wait().success, "the wrong model is lit")

    def test_no_credit_for_uncommanded_light_or_moved_display(self):
        e = Episode("light_display", 6)
        self.stroke(e, 0, 2.0, False)
        self.stroke(e, 0, .1, False)
        self.assertTrue(e.task._outputs[e.task._target].Get() > 0)
        self.assertFalse(e.wait().success)
        self.stroke(e, 0, 2.5)
        self.stroke(e, 0, .1, False)
        self.stroke(e, 0, 2.5)
        self.stroke(e, 0, .1, False)
        e.bodies["Display"].set(e.start["Display"] @ pose(y=24.))
        self.assertFalse(e.wait().success)
