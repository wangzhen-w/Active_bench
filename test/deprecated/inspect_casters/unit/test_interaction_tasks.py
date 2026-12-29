"""Check hidden alternatives and counterexamples without using demonstration trajectories."""

from importlib.util import find_spec
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.definitions import inspect_casters
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


def incline(angle):
    result = np.eye(4)
    result[:3, :3] = Rotation.from_euler("y", angle, degrees=True).as_matrix()
    return result


class BranchTests(unittest.TestCase):

    def test_both_caster_failure_modes_and_all_four_corners(self):
        choices = [inspect_casters.layout(s) for s in seeds_for("inspect_casters")]
        self.assertEqual({c for c, f in choices}, set(inspect_casters.CORNERS))
        self.assertEqual({f for c, f in choices}, {"Axle", "Swivel"})
        self.assertTrue(
            any(len({f for corner, f in choices if corner == c}) == 2 for c in inspect_casters.CORNERS)
        )
        deck = pose(yaw=26.0)
        fork = deck @ pose(yaw=-18.0)
        wheel = fork @ incline(45.0)
        np.testing.assert_allclose(inspect_casters.angles(deck, fork, wheel), [45.0, -18.0])


@USD
class ManipulationTests(unittest.TestCase):
    def test_jam_is_a_joint_limit_and_only_the_faulty_corner_counts(self):
        from pxr import UsdPhysics

        e = Episode("inspect_casters")
        corner, kind = inspect_casters.layout(0)
        dolly = e.task.objects["Dolly"]
        for c in inspect_casters.CORNERS:
            for k in ("Axle", "Swivel"):
                joint = UsdPhysics.RevoluteJoint(dolly.GetChild(k + c))
                limits = [joint.GetLowerLimitAttr().Get(), joint.GetUpperLimitAttr().Get()]
                self.assertEqual(np.allclose(limits, [-0.6, 0.6]), (k, c) == (kind, corner))

        def mark(name):
            return e.start["Dolly/Fork" + name] @ pose(x=-11.0, z=-1.0)

        e.loads["Tag", "Dolly/Deck"] = 0.19
        e.bodies["Tag"].set(mark(inspect_casters.CORNERS[1]))
        self.assertFalse(e.wait().success)
        e.bodies["Tag"].set(mark(corner))
        e.fingers["Tag"] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        e.bodies["Tag"].set(mark(corner) @ pose(z=9.0))
        self.assertFalse(e.tick().success)
