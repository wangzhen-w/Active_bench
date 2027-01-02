"""The camera sees a shared shell. Only the internal joint and supported outcome differ."""

from importlib.util import find_spec
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.definitions.serve_boiled_egg import EGGS, boiled_egg
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


@unittest.skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class BreakfastTests(unittest.TestCase):
    def test_swapping_eggs_changes_only_the_passive_rotation(self):
        from pxr import UsdPhysics

        self.assertEqual({boiled_egg(seed) for seed in seeds_for("serve_boiled_egg")}, set(EGGS))
        pairs = []
        for name in EGGS:
            with patch("tasks.definitions.serve_boiled_egg.boiled_egg", return_value=name):
                e = Episode("serve_boiled_egg", 3)
            pairs.append(e)
            for key in EGGS:
                link = e.task.objects[key].GetChild("Coupling")
                for axis in "XYZ":
                    linear = UsdPhysics.LimitAPI(link, "trans"+axis)
                    self.assertLess(linear.GetHighAttr().Get(), linear.GetLowAttr().Get())
                    spin = "rot"+axis
                    if key == name:
                        lock = UsdPhysics.LimitAPI(link, spin)
                        self.assertLess(lock.GetHighAttr().Get(), lock.GetLowAttr().Get())
                    else:
                        drag = UsdPhysics.DriveAPI(link, spin)
                        self.assertGreater(drag.GetDampingAttr().Get(), 0)
                        self.assertEqual(drag.GetStiffnessAttr().Get(), 0)
                        self.assertEqual(drag.GetTargetVelocityAttr().Get(), 0)
        a, b = pairs
        self.assertEqual(a.task.instruction, b.task.instruction)
        for key in a.start:
            np.testing.assert_array_equal(a.start[key], b.start[key])
            # Compare the composed bulk, optics, mass and contacts of each rigid link.
            path = "/World/"+key
            def link_data(stage):
                return {str(p.GetPath()): str([(k.GetName(), k.Get()) for k in p.GetAttributes()])
                        for p in stage.Traverse() if str(p.GetPath()).startswith(path+"/")}
            self.assertEqual(link_data(a.stage), link_data(b.stage))

    def placement(self, *, seed=3, wrong=False, height=78, angle=-90, dx=0):
        e = Episode("serve_boiled_egg", seed)
        served, spare = e.task.boiled, e.task.raw
        if wrong:
            served, spare = spare, served
        egg = served+"/Shell"
        e.hold(egg)
        goal = pose(x=dx, z=height)
        goal[:3, :3] = Rotation.from_euler("y", angle, degrees=True).as_matrix()
        e.bodies[egg].set(e.start["Cup"] @ goal)
        e.loads[egg, "Cup"] = .59
        e.loads[spare+"/Shell", "Table/tabletop"] = .59
        return e, egg

    def test_both_cooked_choices_require_a_real_seat_and_release(self):
        for seed in seeds_for("serve_boiled_egg")[:2]:
            e, egg = self.placement(seed=seed)
            e.fingers[egg] = 1
            self.assertFalse(e.wait().success)
            e.fingers.clear()
            self.assertTrue(e.wait().success)
            e.loads.clear()
            self.assertTrue(e.wait().success)  # Sleeping bodies no longer send loads.
            e.hold(egg)
            self.assertFalse(e.wait().success)

    def test_wrong_egg_laid_sideways_or_off_centre_never_pass(self):
        for bad in [dict(wrong=True), dict(height=88), dict(angle=0), dict(dx=6)]:
            with self.subTest(**bad):
                e, _ = self.placement(**bad)
                self.assertFalse(e.wait().success)

    def test_rest_uses_shell_motion_even_when_contact_solver_reports_residual_speed(self):
        e, egg = self.placement()
        e.bodies[egg].data.root_lin_vel_w[0, 0] = .011
        e.bodies[egg].data.root_ang_vel_w[0, 2] = .17
        self.assertTrue(e.wait().success)

    def test_sliding_or_rocking_inside_the_cup_restarts_the_timer(self):
        for mode in ("drift", "rock", "spin"):
            with self.subTest(mode=mode):
                e, egg = self.placement()
                self.assertTrue(e.wait().success)
                start = e.start["Cup"] @ pose(z=78.)
                start[:3, :3] = Rotation.from_euler("y", -90., degrees=True).as_matrix()
                for tick in range(160):
                    sign = (-1)**tick
                    # Always seated. Even the small alternating motions exceed
                    # the physical speed limits despite zero net displacement.
                    delta = dict(drift=pose(x=.015*tick), spin=pose(tilt=.025*sign),
                                 rock=pose(yaw=.025*sign))[mode]
                    e.bodies[egg].set(start @ delta if mode != "drift" else delta @ start)
                    outcome = e.tick()
                    self.assertTrue(outcome.metrics["seated"])
                    if tick >= 20:
                        self.assertFalse(outcome.success)
                e.tick(20)  # Let the previous speed samples leave the 80 ms window.
                self.assertTrue(e.wait().success)

    def test_support_cannot_be_borrowed_from_a_different_placement(self):
        for support in ("Cup", "Table/tabletop"):
            e, _ = self.placement()
            e.loads = {k: v for k, v in e.loads.items() if k[1] != support}
            self.assertFalse(e.wait().success)


if __name__ == "__main__":
    unittest.main()
