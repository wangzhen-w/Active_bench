"""Geometry, mass, visibility and scoring checks without a simulator."""

from itertools import permutations, product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation
import torch

from tasks.definitions.insert_usb import Insertion
from tasks.registry import load_task
from test.layouts.bank import seeds_for


class USBTests(unittest.TestCase):
    def test_final_feed_uses_the_measured_depth_and_stays_on_axis(self):
        task = load_task("insert_usb")
        task._mouth = task._tip = np.eye(4)
        mouth = np.eye(4)
        mouth[:3, :3] = Rotation.from_euler("xyz", [2., -1., 165.], degrees=True).as_matrix()
        mouth[:3, 3] = [-254., 137., 104.]

        def run(depths, lateral=0., vertical=0.):
            samples = iter(depths)
            command = np.eye(4)
            steps = []

            def fixture(name, _):
                if name == "MiniPC":
                    return mouth
                tip = mouth.copy()
                tip[:3, 3] += mouth[:3, :3] @ [-next(samples), lateral, vertical]
                return tip

            def move(side, xyz, **kw):
                self.assertEqual(side, "L")
                self.assertTrue(kw["linear"])
                displacement = (command[:3, 3] - xyz) @ mouth[:3, :3]
                np.testing.assert_allclose(displacement[1:], 0., atol=1.e-12)
                self.assertLessEqual(displacement[0] / kw["t"], 1.00001)
                self.assertGreaterEqual(kw["wait"], .12)
                steps.append(displacement[0])
                command[:3, 3] = xyz

            chain = SimpleNamespace(fk=lambda _: command.copy())
            task._finish_press(SimpleNamespace(fixture=fixture, move=move, chains={"L": chain},
                                               current=lambda _: np.zeros(7)))
            return steps

        np.testing.assert_allclose(run([9.05, 10.24]), [.36])
        np.testing.assert_allclose(run([9.05, 9.9, 10.1]), [.36, .216])
        self.assertAlmostEqual(sum(run([9.05] * 4)), 1.32)
        for depth, y, z in ((10.2, 0., 0.), (4., 0., 0.), (9., -.32, 0.), (9., 0., .37)):
            self.assertEqual(run([depth], y, z), [])

    def test_release_regrips_only_if_the_plug_springs_back_in_its_socket(self):
        task = load_task("insert_usb")
        task._mouth = task._tip = np.eye(4)

        def release(depth, lateral):
            tip = np.eye(4)
            tip[:3, 3] = [-depth, lateral, 0.]
            gaps = []
            pilot = SimpleNamespace(fixture=lambda name, _: np.eye(4) if name == "MiniPC" else tip,
                                    grip=lambda side, gap, **kw: gaps.append(gap))
            with patch.object(task, "_finish_press") as press:
                task._release_drive(pilot)
            return press.call_count, gaps

        for depth, lateral, retry in ((10.24, 0., False), (9.375, .15, True),
                                      (9.375, .36, False), (3., 0., False)):
            with self.subTest(depth=depth, lateral=lateral):
                presses, gaps = release(depth, lateral)
                self.assertEqual(presses, int(retry))
                # The rubber strips span 19 mm. The last position clears them.
                self.assertEqual(min(gaps) < 19., retry)
                self.assertGreater(gaps[-1], 19.)

    def test_measure_in_the_moving_socket_frame(self):
        limits = load_task("insert_usb").config.success
        socket = np.eye(4)
        socket[:3, :3] = Rotation.from_euler("xyz", [43, -21, 87], degrees=True).as_matrix()
        socket[:3, 3] = [-.23, .62, .83]
        for x, y, z, roll, expected in ((10.25, .23, -.20, 1.5, True), (9.5, 0, 0, 0, False),
                                        (10.6, 0, 0, 0, False), (10, -.31, 0, 0, False),
                                        (10, 0, .36, 0, False), (10, 0, 0, -2.6, False),
                                        (10, 0, 0, 180, False)):
            with self.subTest(x=x, y=y, z=z, roll=roll):
                local = np.eye(4)
                local[:3, 3] = np.array([-x, y, z]) / 1000
                local[:3, :3] = Rotation.from_euler("x", roll, degrees=True).as_matrix()
                result = Insertion.measure(socket, socket @ local)
                self.assertAlmostEqual(result.depth_mm, x)
                self.assertAlmostEqual(result.lateral_mm, y)
                self.assertAlmostEqual(result.vertical_mm, z)
                self.assertAlmostEqual(result.rotation_deg, abs(roll))
                self.assertEqual(result.seated(limits), expected)

    @patch("tasks.core.contact_sensors.robot_links", return_value=(["finger_a", "finger_b"], [(0, 1)]))
    @patch("tasks.definitions.insert_usb.body_pose", side_effect=lambda body: body.pose)
    def test_grasp_support_release_and_clock(self, *_):
        def body():
            data = SimpleNamespace(root_lin_vel_w=torch.zeros((1, 3)), root_ang_vel_w=torch.zeros((1, 3)))
            return SimpleNamespace(data=data, pose=np.eye(4))

        task, drive, case = load_task("insert_usb"), body(), body()
        task._mouth = task._tip = np.eye(4)
        task.port = 2
        task.layout = "ports_123"
        task.case_offset = task.drive_offset = (0., 0.)
        force = torch.zeros((1, 3, 3))
        contacts = SimpleNamespace(get_contact_force_matrix=lambda dt: force)
        view = SimpleNamespace(create_rigid_contact_view=lambda *args, **kwargs: contacts)
        scene = SimpleNamespace(articulations={}, rigid_objects={"/World/MiniPC": case, "/World/USBDrive": drive})
        clock = SimpleNamespace(physics_steps=0, settings=SimpleNamespace(dt=.004, decimation=1), scene=scene,
                                context=SimpleNamespace(physics_sim_view=view))
        drive.pose[2, 3] = .7698
        task.reset(clock)
        self.assertEqual(task._start_z, .7698)
        case.pose[2, 3] = drive.pose[2, 3] = .8198
        force[0, 1, 1] = 2.
        self.assertFalse(task.evaluate().metrics["lifted"])
        force[0, 2, 1] = -2.
        self.assertTrue(task.evaluate().metrics["lifted"])
        drive.pose[0, 3] = -.010
        self.assertFalse(task.evaluate().metrics["released"])
        force.zero_()
        self.assertFalse(task.evaluate().success)
        self.assertFalse(task.evaluate().metrics["supported"])
        force[0, 0, 2] = .07
        # A physically seated and supported drive in a different port earns no credit.
        drive.pose[1, 3] = .026
        self.assertFalse(task.evaluate().metrics["seated"])
        self.assertFalse(task.evaluate().metrics["supported"])
        drive.pose[1, 3] = 0.
        drive.data.root_ang_vel_w[0, 1] = .10
        self.assertEqual(task.evaluate().metrics["stable_seconds"], 0)
        force.zero_()
        drive.data.root_ang_vel_w.zero_()
        self.assertEqual(task.evaluate().metrics["stable_seconds"], 0)
        for clock.physics_steps in range(1, 121):
            self.assertFalse(task.evaluate().success)
        self.assertAlmostEqual(task.evaluate().metrics["stable_seconds"], .48)
        for clock.physics_steps in range(121, 125):
            self.assertFalse(task.evaluate().success)
        clock.physics_steps = 125
        self.assertTrue(task.evaluate().success)
        force[0, 1, 1] = .3
        self.assertFalse(task.evaluate().success)
        force.zero_()
        self.assertFalse(task.evaluate().success)
        force[0, 0, 2] = .07
        self.assertEqual(task.evaluate().metrics["stable_seconds"], 0)
        force.zero_()
        case.data.root_lin_vel_w[0, 1] = .003
        self.assertFalse(task.evaluate().success)
        case.data.root_lin_vel_w.zero_()
        self.assertEqual(task.evaluate().metrics["stable_seconds"], 0)
        clock.physics_steps += 150
        self.assertFalse(task.evaluate().success)
        drive.pose[0, 3] = -.008
        self.assertFalse(task.evaluate().success)
        drive.pose[0, 3] = -.010
        self.assertFalse(task.evaluate().success)
        self.assertFalse(task.evaluate().metrics["supported"])
        clock.physics_steps = 0
        task.reset(clock)
        self.assertFalse(task.evaluate().metrics["lifted"])


class ObjectTests(unittest.TestCase):
    def setUp(self):
        try:
            import pxr.Usd  # noqa: F401 - probe the optional USD bindings
        except ImportError:
            self.skipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_three_numbered_ports_and_reproducible_layout(self):
        from pxr import Usd, UsdGeom

        task = load_task("insert_usb")
        seeds = seeds_for("insert_usb")
        layouts, positions = [], set()
        for seed in [*seeds, seeds[0]]:
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            self.assertEqual(task.instruction, task.config.instruction.format(port=task.port))
            self.assertIn(f"port {task.port} ", task.instruction)
            for path in task.config.cue.paths:
                self.assertTrue(UsdGeom.Gprim.Get(stage, path), path)
            for name, offset, limits in (("USBDrive", task.drive_offset, task.config.drive_range_mm),
                                         ("MiniPC", task.case_offset, task.config.case_range_mm)):
                start = UsdGeom.Xformable(task.objects[name]).GetLocalTransformation().ExtractTranslation()
                self.assertTrue(np.all(np.abs(offset) <= limits))
                np.testing.assert_allclose(start, task.config.objects[name].position + np.r_[offset, 0] / 1000)
            positions.add((task.case_offset, task.drive_offset))
            case = task.objects["MiniPC"]
            order = case.GetVariantSet("wiring").GetVariantSelection().removeprefix("ports_")
            self.assertCountEqual(order, "123")
            index = order.index(str(task.port))
            views = task.camera_offsets(seed)
            dx, dy = task.case_offset
            self.assertEqual(views["back panel"], (dx, dy, 0.))
            self.assertNotIn("drive and chassis", views)
            axis = np.asarray(UsdGeom.Xformable(case).GetLocalTransformation())[1, :3]
            np.testing.assert_allclose(views["follow connector"], np.r_[dx, dy, 0.] + axis*1000*task._mouth[1, 3])
            layouts.append((order, task.port, index, task.case_offset, task.drive_offset))
            np.testing.assert_allclose(task._mouth[:3, 3], [.070, (index-1)*.026, .104])
            np.testing.assert_allclose(task._mouth[:3, :3], np.eye(3), atol=1e-7)
            np.testing.assert_allclose(task._tip[:3, 3], [-.036, 0., 0.])
            self.assertTrue(stage.GetPrimAtPath("/World/USBDrive/Visuals/Shield"))
            for digit, y in zip(order, (-.026, 0., .026)):
                port = case.GetChild("Port" + digit)
                module = np.asarray(UsdGeom.Xformable(port).GetLocalTransformation()).T
                np.testing.assert_allclose(module[:3, 3], [.070, y, .104])
                for name in ("Number", "Shield", "Tongue", "Contacts", "Retainers"):
                    self.assertTrue(UsdGeom.Mesh.Get(stage, f"{port.GetPath()}/Visuals/{name}"))
        self.assertEqual(layouts[0], layouts[-1])
        self.assertEqual(len(positions), len(seeds))
        self.assertSetEqual({a for a, *_ in layouts}, {"".join(p) for p in permutations("123")})
        self.assertSetEqual({(p, i) for _, p, i, *_ in layouts}, set(product((1, 2, 3), range(3))))

    def test_computer_rests_directly_on_all_four_feet(self):
        from pxr import Usd, UsdPhysics

        from test.checks.check_reading_views import frame, vertices

        stage = Usd.Stage.CreateInMemory()
        task = load_task("insert_usb")
        task.setup(stage, seed=1)
        self.assertEqual(set(task.objects), {"MiniPC", "USBDrive"})
        self.assertTrue(task.objects["MiniPC"].HasAPI(UsdPhysics.RigidBodyAPI))
        self.assertFalse(any(prim.IsA(UsdPhysics.Joint) for prim in stage.Traverse()))

        case = frame(stage, "MiniPC")
        np.testing.assert_allclose(case[:3, 2], [0, 0, 1], atol=1.e-6)
        feet = vertices(stage, "MiniPC/Visuals/Feet")
        local = (feet - case[:3, 3]) @ case[:3, :3]
        for x, y in product((-52, 52), (-43, 43)):
            foot = feet[(abs(local[:, 0]-x) < 9) & (abs(local[:, 1]-y) < 8)]
            self.assertGreater(len(foot), 10)
            self.assertAlmostEqual(foot[:, 2].min(), .04, places=3)
        for number in (1, 2, 3):
            port = frame(stage, f"MiniPC/Port{number}")
            self.assertAlmostEqual(port[2, 3], 104.04, places=3)
            self.assertAlmostEqual(port[2, 0], 0., places=6)

        # From behind the case the flat bar of the 2 belongs at the bottom.
        digit = vertices(stage, "MiniPC/Port2/Visuals/Number")
        across = digit @ case[:3, 1]
        bottom = digit[:, 2] < digit[:, 2].min() + .1
        top = digit[:, 2] > digit[:, 2].max() - .1
        self.assertGreater(np.ptp(across[bottom]), np.ptp(across[top]))
