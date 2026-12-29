"""Cable topology, hidden assignments and counterexamples for the USB desk."""

from importlib.util import find_spec
from itertools import combinations, permutations
from types import SimpleNamespace
import unittest

import numpy as np
from scipy.spatial.distance import cdist

from tasks.definitions.insert_usb import rear_labels
from tasks.definitions.unplug_mouse import connections
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


class Assignments(unittest.TestCase):
    def test_every_bay_assignment_is_possible_with_every_printed_numbering(self):
        task = load_task("unplug_mouse", check_assets=False)
        seeds = seeds_for("unplug_mouse")
        self.assertEqual({connections(s) for s in seeds}, {"".join(o) for o in permutations("MKW")})
        self.assertEqual({task.instruction_for(s) for s in seeds}, {task.config.instruction})
        self.assertEqual(task.config.cue.kind, "probe")
        self.assertEqual(len({(connections(s), rear_labels(s)) for s in range(500)}), 36)


@unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
class WiredDesktop(unittest.TestCase):
    def test_probe_view_includes_each_exposed_bend_and_all_plugs(self):
        from test.demos.kinematics import offline_chains, table
        from test.demos.views import load_views

        chains = offline_chains()
        views = load_views("unplug_mouse")
        for seed in seeds_for("unplug_mouse"):
            e = Episode("unplug_mouse", seed)
            pilot = SimpleNamespace(chains=chains, pose=lambda name: table(e.start[name]),
                                    current=lambda side: views["watch leads"]["q"][-1])
            # The head's horizontal FOV is 96 degrees at 4:3. Keep some margin.
            self.assertTrue((abs(e.task._leads(pilot)) < [1., .75]).all())
            for view in views.values():
                lens = chains["C"].fk(view["q"][-1])
                for i in range(3):
                    p = pilot.pose(f"Desk/Plug{i}")[:3, 3]
                    x, y, z = (p-lens[:3, 3]) @ lens[:3, :3]
                    self.assertLess(abs(x), -z)
                    self.assertLess(abs(y), -.75*z)

    def test_one_unbroken_free_cable_from_each_plug_to_its_peripheral(self):
        from pxr import UsdPhysics

        lengths = {}
        for seed in seeds_for("unplug_mouse"):
            e = Episode("unplug_mouse", seed)
            joints = {}
            for p in e.stage.Traverse():
                if not p.IsA(UsdPhysics.Joint):
                    continue
                joint = UsdPhysics.Joint(p)
                a, = joint.GetBody0Rel().GetTargets()
                b, = joint.GetBody1Rel().GetTargets()
                a, b = (str(path).removeprefix("/World/") for path in (a, b))
                self.assertNotIn(a, joints)
                self.assertNotIn("Desk/PC", (a, b))
                np.testing.assert_allclose(e.start[a] @ np.r_[joint.GetLocalPos0Attr().Get(), 1.],
                                           e.start[b] @ np.r_[joint.GetLocalPos1Attr().Get(), 1.],
                                           atol=1.e-7)
                if p.IsA(UsdPhysics.SphericalJoint):
                    self.assertFalse(joint.GetCollisionEnabledAttr().Get())
                    self.assertLessEqual(UsdPhysics.SphericalJoint(p).GetConeAngle0LimitAttr().Get(), 30.)
                    joints[a] = b
                else:
                    self.assertEqual((a, b), ("Desk/Keyboard", "Desk/Gland"))
            paths = []
            for i, device in enumerate(connections(seed)):
                link = f"Desk/Plug{i}"
                positions = []
                while link in joints:
                    link = joints.pop(link)
                    if link.startswith("Desk/Lead"):
                        positions.append(e.start[link][:3, 3])
                self.assertEqual(link, "Desk/"+dict(M="Mouse", K="Gland", W="Webcam")[device])
                self.assertGreater(len(positions), 12)
                self.assertEqual(len(positions), lengths.setdefault(device, len(positions)))
                positions = np.array(positions)*1000
                self.assertGreater(positions[:, 2].min(), 766.9)
                steps = np.diff(positions, axis=0)
                np.testing.assert_allclose(np.linalg.norm(steps, axis=1), 14., atol=.001)
                cosine = np.sum(steps[:-1]*steps[1:], axis=1) / 14.**2
                self.assertGreaterEqual(cosine.min(), np.cos(np.radians(30.)))
                # Sample the centrelines, including between pivots at crossings.
                span = positions[:-1, None] + steps[:, None]*np.linspace(0., 1., 23)[None, :, None]
                paths.append(span.reshape(-1, 3))
            self.assertFalse(joints)
            for first, second in combinations(paths, 2):
                self.assertGreater(cdist(first, second).min(), 4.)

    def test_correct_plug_must_stay_clear_of_all_mouths(self):
        e = Episode("unplug_mouse")
        target = f"Desk/Plug{e.task.mouse}"
        other = f"Desk/Plug{(e.task.mouse+1) % 3}"
        e.fingers[target] = 2
        for start in (e.start[target], e.start[other]):
            e.bodies[target].set(start @ pose(x=15))
            self.assertFalse(e.wait().success)
        e.bodies[target].set(e.start[target] @ pose(x=42))
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        e.bodies[target].set(e.start[target])
        self.assertFalse(e.tick().success)

    def test_a_free_plug_can_also_be_left_resting_on_the_table(self):
        e = Episode("unplug_mouse", 4)
        target = f"Desk/Plug{e.task.mouse}"
        e.bodies[target].set(pose(-210, 140, 769.2))
        self.assertFalse(e.wait().success)
        e.loads[target, "Table/tabletop"] = .05
        self.assertTrue(e.wait().success)

    def test_a_pivoting_plug_or_an_unsupported_release_is_not_settled(self):
        e = Episode("unplug_mouse")
        target = f"Desk/Plug{e.task.mouse}"
        e.fingers[target] = 2
        free = e.start[target] @ pose(x=52.)
        e.bodies[target].set(free)
        self.assertTrue(e.wait().success)
        e.bodies[target].set(free @ pose(x=-36.) @ pose(yaw=14.) @ pose(x=36.))
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        e.fingers.clear()
        self.assertFalse(e.wait().success)

    def test_disconnecting_either_other_plug_cannot_be_undone(self):
        for device in "KW":
            e = Episode("unplug_mouse", 3)
            other = f"Desk/Plug{e.task.order.index(device)}"
            e.bodies[other].set(e.start[other] @ pose(x=4))
            self.assertEqual(e.tick().failure, "wrong_plug")
            e.bodies[other].set(e.start[other])
            target = f"Desk/Plug{e.task.mouse}"
            e.fingers[target] = 2
            e.bodies[target].set(e.start[target] @ pose(x=45))
            self.assertFalse(e.wait().success)
            self.assertEqual(e.tick().failure, "wrong_plug")

    def test_dragging_the_computer_is_a_failure_even_with_the_other_cables_seated(self):
        e = Episode("unplug_mouse")
        for item in ("Desk/PC", "Desk/Plug0", "Desk/Plug1", "Desk/Plug2"):
            e.bodies[item].set(pose(y=-51) @ e.start[item])
        self.assertEqual(e.tick().failure, "case_moved")
