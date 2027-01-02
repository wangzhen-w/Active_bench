"""The hidden weight is physical. Success requires a level, loaded and unsupported-by-hand caddy."""

from importlib.util import find_spec
import unittest
from unittest.mock import patch

import numpy as np

from tasks.definitions.hang_tool_caddy import BASKET, ENDS, HANDLE, packed_end
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


@unittest.skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class CaddyTests(unittest.TestCase):
    def test_swapping_the_load_reverses_the_moment_without_changing_the_exterior(self):
        from pxr import UsdPhysics

        self.assertEqual({packed_end(s) for s in seeds_for("hang_tool_caddy")}, set(ENDS))
        states = []
        for side in ENDS:
            with patch("tasks.definitions.hang_tool_caddy.packed_end", return_value=side):
                e = Episode("hang_tool_caddy", 3)
            states.append(e)
            basket = e.task.objects["Caddy"].GetChild("Basket")
            weight = UsdPhysics.MassAPI(basket)
            spare = UsdPhysics.MassAPI(e.task.objects["Pack"])
            arm = e.task._pockets[side][1, 3]
            self.assertAlmostEqual(weight.GetCenterOfMassAttr().Get()[1]*weight.GetMassAttr().Get(),
                                   arm*spare.GetMassAttr().Get(), places=7)
            joint = e.task.objects["Caddy"].GetChild("Swing")
            self.assertTrue(joint.IsA(UsdPhysics.RevoluteJoint))
            self.assertEqual(UsdPhysics.RevoluteJoint(joint).GetAxisAttr().Get(), "X")
            self.assertEqual(UsdPhysics.DriveAPI(joint, "angular").GetTargetPositionAttr().Get(), 0.)
        a, b = states
        self.assertEqual(a.task.instruction, b.task.instruction)
        for key in a.start:
            np.testing.assert_array_equal(a.start[key], b.start[key])

        def exterior(stage):
            return {str(p.GetPath()): str([(k.GetName(), k.Get()) for k in p.GetAttributes()])
                    for p in stage.Traverse() if str(p.GetPath()).startswith("/World/"+BASKET+"/")
                    and not str(p.GetPath()).startswith("/World/"+BASKET+"/Load")}

        self.assertEqual(exterior(a.stage), exterior(b.stage))

    def placement(self, *, seed=0, wrong=False, tilt=0., shift=0., distance=0., height=0.,
                  across=0., yaw=0., skip=None):
        e = Episode("hang_tool_caddy", seed)
        for name in (HANDLE, "Pack"):
            if name != skip:
                e.hold(name)
        loop = e.start["Stand"] @ pose(x=-69.+shift, z=114.+height)
        tray = loop @ pose(tilt=tilt) @ pose(z=-88.)
        side = next(end for end in ENDS if (end == e.task.packed) == wrong)
        e.bodies[HANDLE].set(loop)
        e.bodies[BASKET].set(tray)
        e.bodies["Pack"].set(tray @ e.task._pockets[side] @ pose(x=distance, y=across, yaw=yaw))
        e.loads[HANDLE, "Stand"] = 5.1
        e.loads["Pack", BASKET] = 1.03
        return e

    def test_both_pockets_require_release_and_stability(self):
        for seed in seeds_for("hang_tool_caddy")[:2]:
            e = self.placement(seed=seed)
            e.fingers[HANDLE] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
            self.assertTrue(e.wait().success)
            e.loads.clear()
            self.assertTrue(e.wait().success)  # A sleeping load stops reporting contacts.
            e.fingers["Pack"] = 1
            self.assertFalse(e.wait().success)

    def test_the_pack_must_fit_the_rectangular_pocket(self):
        self.assertTrue(self.placement(distance=12.).wait().success)
        self.assertTrue(self.placement(distance=-12., yaw=180.).wait().success)
        self.assertFalse(self.placement(across=8.5).wait().success)
        self.assertFalse(self.placement(yaw=90.).wait().success)

    def test_a_wrong_pocket_tilt_or_missed_peg_never_passes(self):
        for case in [dict(wrong=True), dict(tilt=9.), dict(shift=16.), dict(height=6.), dict(distance=15.)]:
            with self.subTest(**case):
                self.assertFalse(self.placement(**case).wait().success)

    def test_cannot_skip_a_lift_or_borrow_support_from_another_body(self):
        for name in ("Pack", HANDLE):
            with self.subTest(name=name):
                self.assertFalse(self.placement(skip=name).wait().success)
                e = self.placement()
                e.loads = {k: v for k, v in e.loads.items() if k[0] != name}
                self.assertFalse(e.wait().success)


if __name__ == "__main__":
    unittest.main()
