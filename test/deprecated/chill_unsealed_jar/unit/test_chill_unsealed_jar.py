"""The vacuum button is a passive pressure cue, and only a supported jar belongs on ice."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless

import numpy as np

from tasks.definitions.chill_unsealed_jar import BUTTONS, GLASSES, JARS, lid_height
from tasks.registry import load_task
from tasks.rounds import round_layouts
from test.physics.fixtures import Episode, pose


class JarLayouts(TestCase):
    def test_keeps_the_goal_and_varies_the_failed_seal(self):
        task = load_task("chill_unsealed_jar", check_assets=False)
        layouts = round_layouts("chill_unsealed_jar", 0)
        self.assertEqual({task.layout_key(s).variant for s in layouts}, {0, 1, 2})
        self.assertEqual(len({task.instruction_for(s) for s in layouts}), 1)
        self.assertEqual(len({task.layout_key(s).offsets_mm for s in layouts}), 50)


@skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class JarTests(TestCase):
    def test_only_the_available_stroke_reveals_the_bad_seal(self):
        cases = set()
        for seed in (0, 1, 2):
            with self.subTest(seed=seed):
                e = Episode("chill_unsealed_jar", seed)
                limits = [e.task.objects[k].GetChild("Flex").GetAttribute("physics:lowerLimit").Get()*1000
                          for k in JARS]
                flexible = int(np.argmin(limits))
                cases.add(flexible)
                self.assertEqual(e.task._item, GLASSES[flexible])
                np.testing.assert_allclose(sorted(limits), [-3.35, -.18, -.18])
                for glass, button in zip(GLASSES, BUTTONS, strict=True):
                    self.assertAlmostEqual(lid_height(e.start[glass], e.start[button]), .06235)
                b = BUTTONS[flexible]
                e.fingers[b] = 1
                e.bodies[b].set(e.start[b] @ pose(z=-2.45))
                pressed = e.tick()
                self.assertAlmostEqual(pressed.metrics["lid_travel_mm"][flexible], 2.45, places=3)
                self.assertFalse(pressed.success)
                e.bodies[b].set(e.start[b])
                e.fingers.clear()
                self.assertFalse(e.wait().success)
        self.assertEqual(cases, {0, 1, 2})

    @staticmethod
    def seat(e, delta):
        item = e.task._item
        placement = e.start["Caddy"] @ e.task._seat @ delta
        e.bodies[item].set(placement)
        lid = BUTTONS[GLASSES.index(item)]
        e.bodies[lid].set(placement @ pose(z=62.35))

    def test_requires_lift_release_footprint_support_and_stability(self):
        e = Episode("chill_unsealed_jar", 1)
        item = e.task._item
        e.loads[item, "Caddy"] = 2.04
        self.seat(e, pose())
        self.assertFalse(e.wait().success, "sliding a jar into position earns no lift")
        e.hold(item)
        for delta in (pose(x=28), pose(tilt=9), pose(z=7)):
            self.seat(e, delta)
            self.assertFalse(e.wait().success)
        self.seat(e, pose(yaw=33))
        e.fingers[item] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        e.loads.clear()
        self.assertFalse(e.wait().success)
        e.loads[item, "Caddy"] = 2.1
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)

    def test_chilling_the_wrong_jar_or_dragging_the_carrier_fails(self):
        for name, reason in ((GLASSES[0], "sealed_jar_moved"), ("Caddy", "carrier_moved")):
            e = Episode("chill_unsealed_jar", 1)
            e.bodies[name].set(e.start[name] @ pose(y=24))
            self.assertEqual(e.tick().failure, reason)
            e.bodies[name].set(e.start[name])
            e.hold(e.task._item)
            self.seat(e, pose())
            e.loads[e.task._item, "Caddy"] = 2.1
            self.assertFalse(e.wait().success)
