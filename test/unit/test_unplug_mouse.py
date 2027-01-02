"""Cable topology, hidden assignments and counterexamples for the USB desk."""

from importlib.util import find_spec
from itertools import combinations, permutations, product
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import numpy as np
from scipy.spatial import ConvexHull
from scipy.spatial.distance import cdist

from tasks.definitions.insert_usb import rear_labels
from tasks.definitions.unplug_mouse import UnplugMouse, connections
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


class PlugGrasp(unittest.TestCase):
    def extract(self, *openings):
        pilot = Mock()
        pilot.rotation.return_value = pilot.vertical.return_value = np.eye(3)
        pilot.chains = {"L": SimpleNamespace(home=np.zeros(6))}
        pilot.current.return_value = np.zeros(7)
        pilot.fingers.side_effect = [np.full(2, gap / 2) for gap in openings]
        plug = np.eye(4)
        plug[0, 3] = 90.

        def locate(name):
            if name == "Desk/PC":
                return np.eye(4)
            self.assertEqual(name, "Desk/Plug1")
            # The first straight pull moved the housing slightly in the socket.
            plug[0, 3] += .8
            return plug.copy()

        pilot.pose.side_effect = locate
        UnplugMouse._extract(pilot, 1)
        return [(c.kwargs["tag"], c.args[1]) for c in pilot.move.call_args_list]

    def test_retry_only_after_slip_and_recentre_before_pulling(self):
        success = self.extract(15.6)
        self.assertNotIn("realign", dict(success))
        retry = self.extract(10.8, 15.6)
        tags = [tag for tag, _ in retry]
        self.assertEqual(tags[tags.index("unplug"):][:4], ["unplug", "realign", "unplug", "separate plug"])
        positions = dict(retry)
        np.testing.assert_allclose(positions["realign"] - positions["straddle housing"], [.8, 0., 0.])

    def test_do_not_lift_through_other_cables_after_two_slips(self):
        moves = self.extract(10.8, 9.5)
        self.assertEqual(sum(tag == "unplug" for tag, _ in moves), 2)
        self.assertNotIn("separate plug", dict(moves))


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

    def test_desktop_is_usable_from_the_keyboard_side(self):
        from pxr import UsdPhysics

        for seed in seeds_for("unplug_mouse"):
            e = Episode("unplug_mouse", seed)
            pc = e.start["Desk/PC"]
            keyboard = e.start["Desk/Keyboard"]
            display = e.start["Desk/Display"]
            # Case, keyboard and screen face the same person. Leave the left
            # edge of the keyboard and the space in front of the display free.
            np.testing.assert_allclose(pc[:3, :3], keyboard[:3, :3], atol=1.e-6)
            np.testing.assert_allclose(pc[:3, :3], display[:3, :3], atol=1.e-6)
            separation = np.linalg.solve(pc, keyboard)[:3, 3]*1000.
            self.assertGreater(-separation[1]-60.-140.5, 45.)
            # Both products stand in the back row. The screen plane
            # overlaps the case footprint in depth, with a gap at its side.
            self.assertGreater(-separation[0]-89.-51.5, 80.)
            panel = np.linalg.solve(pc, display)[:3, 3]*1000.
            self.assertLess(-89., panel[0])
            self.assertLess(panel[0], 70.)
            self.assertLess(45., -panel[1]-196.-60.)
            self.assertLess(-panel[1]-196.-60., 160.)
            screen = np.linalg.solve(keyboard, display)
            self.assertGreater(screen[0, 3], .30)
            self.assertAlmostEqual(screen[1, 3], 0., places=6)
            # A palm-width strip beside the keyboard stays free for the mouse.
            mouse = np.linalg.solve(keyboard, e.start["Desk/Mouse"])[:3, 3]*1000.
            self.assertGreater(-mouse[1]-140.5, 45.)
            self.assertLess(-mouse[1]-140.5, 120.)
            desk = e.task.objects["Desk"]
            for prim in desk.GetChildren():
                if prim.HasAPI(UsdPhysics.RigidBodyAPI):
                    fixed = UsdPhysics.RigidBodyAPI(prim).GetKinematicEnabledAttr().Get()
                    self.assertEqual(fixed, prim.GetName() == "Grommet")

    def test_both_speaker_feet_rest_on_the_monitor_base(self):
        from pxr import UsdGeom

        # Use the flat top of the plate, excluding the bevel and rounded corners.
        episode = Episode("unplug_mouse")
        desk = episode.task.objects["Desk"]
        cache = UsdGeom.XformCache()

        def world(prim, points):
            matrix = np.array(cache.GetLocalToWorldTransform(prim))
            return 1000. * (points @ matrix[:3, :3] + matrix[3, :3])

        base = desk.GetPrimAtPath("Display/Collision/Base")
        plate = world(base, np.array(UsdGeom.Mesh(base).GetPointsAttr().Get()))
        top = plate[:, 2].max()
        hull = ConvexHull(plate[plate[:, 2] > top - .001, :2])
        for i in range(2):
            pad = desk.GetPrimAtPath(f"Soundbar/Collision/Foot{i}")
            half = .5 * UsdGeom.Cube(pad).GetSizeAttr().Get()
            corners = world(pad, np.array(list(product((-half, half), (-half, half), (-half,)))))
            np.testing.assert_allclose(corners[:, 2], top, atol=.001)
            gaps = -(corners[:, :2] @ hull.equations[:, :2].T + hull.equations[:, 2])
            self.assertGreater(gaps.min(), 0.)

    def test_every_cable_runs_between_real_attachments(self):
        from pxr import UsdGeom, UsdPhysics

        lengths = {}
        for seed in seeds_for("unplug_mouse"):
            e = Episode("unplug_mouse", seed)
            joints, installed, gains = {}, set(), {}
            for p in e.stage.Traverse():
                if not p.IsA(UsdPhysics.Joint):
                    continue
                joint = UsdPhysics.Joint(p)
                a, = joint.GetBody0Rel().GetTargets()
                b, = joint.GetBody1Rel().GetTargets()
                a, b = (str(path).removeprefix("/World/") for path in (a, b))
                np.testing.assert_allclose(e.start[a] @ np.r_[joint.GetLocalPos0Attr().Get(), 1.],
                                           e.start[b] @ np.r_[joint.GetLocalPos1Attr().Get(), 1.],
                                           atol=1.e-7)
                self.assertFalse(joint.GetCollisionEnabledAttr().Get())
                if p.IsA(UsdPhysics.FixedJoint):
                    installed.add((a, b))
                    continue
                self.assertNotIn(a, joints)
                self.assertNotIn("Desk/PC", (a, b))
                for axis in "XYZ":
                    lock = UsdPhysics.LimitAPI.Get(p, "trans"+axis)
                    self.assertGreater(lock.GetLowAttr().Get(), lock.GetHighAttr().Get())
                    drive = UsdPhysics.DriveAPI.Get(p, "rot"+axis)
                    self.assertGreater(drive.GetDampingAttr().Get(), 0.)
                    self.assertGreater(drive.GetStiffnessAttr().Get(), 0.)
                    swing = UsdPhysics.LimitAPI.Get(p, "rot"+axis)
                    limit = 36. if axis == "X" else 19.
                    self.assertGreaterEqual(swing.GetLowAttr().Get(), -limit)
                    self.assertLessEqual(swing.GetHighAttr().Get(), limit)
                    if axis in "YZ":
                        self.assertEqual(drive.GetTargetPositionAttr().Get(), 0.)
                        pair = (drive.GetStiffnessAttr().Get(), drive.GetDampingAttr().Get())
                        self.assertEqual(pair, gains.setdefault(a, pair))
                joints[a] = b
            self.assertEqual(installed, {
                ("Desk/Keyboard", "Desk/Gland"), ("Desk/Display", "Desk/Webcam"),
                ("Desk/PC", "Desk/Fascia"), ("Desk/PC", "Desk/PowerElbow"), ("Desk/PC", "Desk/VideoElbow"),
            })
            cables = [
                ("PowerElbow", "Grommet", "CasePower", 19., 2.5),
                ("VideoElbow", "Display", "Video", 19., 2.5),
                ("Display", "Grommet", "ScreenPower", 19., 2.5),
            ]
            for i, device in enumerate(connections(seed)):
                end = dict(M="Mouse", K="Gland", W="Webcam")[device]
                cables.append((f"Plug{i}", end, f"Lead{i}", 14., 1.9))
            paths = []
            speaker = e.start["Desk/Soundbar"]
            for start, end, prefix, pitch, radius in cables:
                link = "Desk/"+start
                positions, drives = [], []
                while True:
                    drives.append(gains[link])
                    link = joints.pop(link)
                    if link == "Desk/"+end:
                        break
                    self.assertEqual(link, f"Desk/{prefix}_{len(positions):02}")
                    positions.append(e.start[link][:3, 3])
                first = e.stage.GetPrimAtPath(f"/World/Desk/{prefix}_00")
                self.assertAlmostEqual(first.GetAttribute("cable:pitch").Get(), pitch*.001)
                self.assertAlmostEqual(first.GetAttribute("cable:radius").Get(), radius*.001)
                core = first.GetPrimAtPath("Collision/Core")
                self.assertTrue(core.IsA(UsdGeom.Mesh))
                self.assertEqual(UsdPhysics.MeshCollisionAPI(core).GetApproximationAttr().Get(), "convexHull")
                self.assertGreater(len(positions), 12)
                self.assertEqual(len(positions), lengths.setdefault(end if pitch == 14. else prefix, len(positions)))
                # Stiffness and damping vary only by stock and distance
                # from the two strain reliefs, independently of the device.
                material = np.array([.0064, .000058]) * (1. if pitch == 14. else 2.)
                relief = np.ones(len(drives))
                relief[:3] = relief[:-4:-1] = (1.8, 1.4, 1.15)
                np.testing.assert_allclose(np.degrees(drives), relief[:, None]*material, rtol=1.e-6)
                tail = e.start[f"Desk/{prefix}_{len(positions)-1:02}"]
                points = np.array([*positions, tail[:3, 3]+pitch*.001*tail[:3, 0]])*1000.
                self.assertGreater(points[:, 2].min(), 765.+radius)
                steps = np.diff(points, axis=0)
                np.testing.assert_allclose(np.linalg.norm(steps, axis=1), pitch, atol=.001)
                cosine = np.sum(steps[:-1]*steps[1:], axis=1)/pitch**2
                self.assertGreaterEqual(cosine.min(), np.cos(np.radians(25.)))
                span = points[:-1, None] + steps[:, None]*np.linspace(0., 1., 23)[None, :, None]
                centres = span.reshape(-1, 3)
                paths.append((centres, radius))
                # Keep the free leads clear of both skids and the speaker housing.
                local = (centres-1000.*speaker[:3, 3]) @ speaker[:3, :3]
                for y, z, size in ((0., 36., (62., 259., 52.)), (-72., 5., (44., 15., 10.)),
                                   (72., 5., (44., 15., 10.))):
                    outside = abs(local-[0., y, z]) - .5*np.array(size)
                    gap = np.linalg.norm(np.maximum(0., outside), axis=1).min()
                    self.assertGreater(gap, radius+.2, (prefix, y, gap))
            self.assertFalse(joints)
            for (first, a), (second, b) in combinations(paths, 2):
                self.assertGreater(cdist(first, second).min(), a+b+.2)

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
