"""Runout should become visible in motion. The guard must clear a released full turn."""

from importlib.util import find_spec
from math import copysign, pi, radians, sin, cos
from unittest import TestCase, skipUnless

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.definitions.adjust_mudguard import GUARD, STAND, WHEEL, clearance_mm, lateral_mm, runout, turn
from test.physics.fixtures import Episode, pose


def rotation(seed, angle):
    skew = radians(runout(seed))
    return Rotation.from_rotvec(np.array([sin(skew), cos(skew), 0.])*angle).as_matrix()


class RunoutTests(TestCase):
    def test_follow_a_slow_reflector_through_the_angle_wrap(self):
        # The same short observation interval can span only part of a revolution.
        # Count signed increments even if the reflector crosses its zero twice.
        elapsed = np.arange(0., 8., .04)
        for direction, seed in ((-1, 0), (1, 1)):
            angles = direction * (-.1 + 1.5*elapsed - .043*elapsed**2)
            samples = [rotation(seed, angle) for angle in angles]
            swept = np.cumsum([turn(a, b) for a, b in zip(samples, samples[1:])])
            np.testing.assert_allclose(swept, angles[1:] - angles[0], atol=1.e-12)
            self.assertLess(abs(swept[110]), 2*pi)
            self.assertGreater(abs(swept[-1]), 2*pi)

    def test_clearance_changes_sign_only_after_the_wheel_turns(self):
        for seed in (1, 0, 3, 8):
            with self.subTest(seed=seed):
                initial = rotation(seed, 0.)
                self.assertEqual(lateral_mm(initial), 0.)
                self.assertAlmostEqual(clearance_mm(initial, 0.), 5.5)
                half_turn = rotation(seed, pi)
                sign = np.sign(runout(seed))
                self.assertGreater(sign*lateral_mm(half_turn), 6.)
                self.assertLess(clearance_mm(half_turn, 0.), 0.)
                gaps = [clearance_mm(rotation(seed, a), 3.8*sign) for a in np.linspace(0., 2*pi, 121)]
                self.assertGreater(min(gaps), .7)


@skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class WheelTests(TestCase):
    @staticmethod
    def adjust(seed, correct=True):
        e = Episode("adjust_mudguard", seed)
        slide = copysign(3.8, runout(seed)) * (1 if correct else -1)
        e.fingers[GUARD] = 2
        e.bodies[GUARD].set(e.start[GUARD] @ pose(y=slide))
        e.tick()
        e.fingers.clear()
        e.fingers[WHEEL] = 1
        e.tick()
        e.fingers.clear()
        return e

    @staticmethod
    def coast(e, start, end):
        for i in range(start, end):
            orientation = pose()
            orientation[:3, :3] = rotation(e.task.seed, i*2*pi/120.)
            e.bodies[WHEEL].set(e.start[WHEEL] @ orientation)
            result = e.tick()
        return result

    def test_both_directions_require_a_clear_unassisted_turn(self):
        for seed in (0, 1):
            with self.subTest(seed=seed):
                e = self.adjust(seed)
                self.assertFalse(e.wait().success)
                self.assertFalse(self.coast(e, 1, 105).success)
                self.assertTrue(self.coast(e, 105, 129).success)
                e.fingers[GUARD] = 1
                self.assertFalse(e.tick().success)
                self.assertFalse(self.coast(e, 129, 262).success)
                wrong = self.adjust(seed, correct=False)
                self.assertFalse(self.coast(wrong, 1, 264).success)

    def test_a_scrape_or_a_reversal_breaks_the_coast(self):
        e = self.adjust(0)
        self.coast(e, 1, 94)
        e.loads[WHEEL, GUARD] = .45
        self.assertEqual(e.tick().metrics["free_turns"], 0.)
        e.loads.clear()
        self.assertFalse(self.coast(e, 94, 180).success)
        self.assertFalse(self.coast(e, 178, 208).success)
        e.bodies[STAND].set(e.start[STAND] @ pose(y=12))
        self.assertEqual(e.tick().failure, "stand_moved")
