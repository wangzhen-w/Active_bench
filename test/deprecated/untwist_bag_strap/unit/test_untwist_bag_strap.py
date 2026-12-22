"""Strap handedness, the passive webbing chain and mechanical capture of the tab."""

from importlib.util import find_spec
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.core.contact_sensors import ContactState
from tasks.definitions import untwist_bag_strap as strap
from tasks.registry import load_task
from test.layouts.bank import seeds_for


def pose(x=0., y=0., z=0., *, roll=0.):
    result = np.eye(4)
    result[:3, 3] = np.array([x, y, z]) * .001
    result[:3, :3] = Rotation.from_euler("x", roll, degrees=True).as_matrix()
    return result


class WebbingTests(unittest.TestCase):
    def setUp(self):
        self.task = load_task("untwist_bag_strap")
        self.limits = self.task.config.success

    def test_twist_direction_is_independent_of_the_side_of_the_stud(self):
        seeds = seeds_for("untwist_bag_strap")
        layouts = [(strap.layout(seed), strap.placement(seed)) for seed in seeds]
        self.assertEqual(len(set(layouts)), len(seeds))
        self.assertGreaterEqual(len({pose for _, pose in layouts}), 30)
        # At each physical placement an identical tab can require either action.
        for first, rest in product(("Left", "Right"), ("Inside", "Outside")):
            positions = [{p for case, p in layouts if case == (first, twist, rest)}
                         for twist in ("Same", "Opposed")]
            self.assertEqual(positions[0], positions[1])
            self.assertGreaterEqual(len(positions[0]), 8)

    def test_second_grip_closes_normal_to_the_resting_leather(self):
        from test.demos.driver import Pilot

        self.task._grip = np.eye(4)
        chain = SimpleNamespace(fixed=np.eye(4)[None])
        for sign in (-1, 1):
            with self.subTest(sign=sign):
                tab = np.eye(4)
                tab[:3, 3] = [240., -35., 170.]
                tab[:3, :3] = Rotation.from_euler("xy", [179., .7], degrees=True).as_matrix()
                pilot = SimpleNamespace(chains={"L": chain}, rotation=Pilot.rotation,
                                        fixture=Mock(return_value=tab), move=Mock(), grip=Mock())
                palm = Pilot.rotation("x", sign*90.) @ Pilot.rotation("y", 90.)
                heading = self.task._pinch(pilot, palm, "again ")
                wrist = pilot.move.call_args.kwargs["rot"]
                self.assertAlmostEqual(np.linalg.det(wrist), 1.)
                self.assertAlmostEqual(abs(wrist[:, 1] @ tab[:3, 2]), 1.)
                self.assertGreater(wrist[:, 2] @ (heading @ palm)[:, 2], .999)
                self.assertGreater(wrist[:, 1] @ (heading @ palm)[:, 1], .999)

    def test_equivalent_end_poses_do_not_identify_a_flat_strap(self):
        forward = np.linspace(0., 180., 11)
        turns = (np.linspace(0., 360., 21), np.r_[forward, forward[-2::-1]])
        for angles in turns:
            frames = Rotation.from_euler("x", angles, degrees=True).as_matrix()
            np.testing.assert_allclose(frames[0], frames[-1], atol=1e-12)
            result = strap.webbing(frames, self.limits)
            self.assertAlmostEqual(result["total_twist_deg"], 360.)
            self.assertFalse(result["flat"])
        self.assertAlmostEqual(result["net_twist_deg"], 0.)

    def test_bending_is_allowed_but_a_fold_back_or_local_kink_is_not(self):
        bend = np.r_[0., -18., -28., -9., 14., 20., 7., 0.]
        frames = Rotation.from_euler("y", bend, degrees=True).as_matrix()
        tilt = Rotation.from_euler("zyx", [35., 48., -96.], degrees=True).as_matrix()
        self.assertTrue(strap.webbing(tilt @ frames, self.limits)["flat"])
        folded = Rotation.from_euler("y", np.r_[0:101:20, 80:-1:-20], degrees=True).as_matrix()
        self.assertFalse(strap.webbing(folded, self.limits)["flat"])
        kink = Rotation.from_euler("x", [0., 9., -15., 0.], degrees=True).as_matrix()
        self.assertFalse(strap.webbing(kink, self.limits)["flat"])

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_strap_bears_on_the_visible_back_and_cushion_slopes(self):
        from pxr import Usd, UsdGeom
        from scipy.spatial import ConvexHull

        def vertices(prim):
            mesh = UsdGeom.Mesh(prim)
            pose = np.asarray(mesh.GetLocalTransformation())
            points = np.asarray(mesh.GetPointsAttr().Get(), dtype=float)
            return (points @ pose[:3, :3] + pose[3, :3])*1000

        def outside(hull, points):
            planes = hull.equations
            return (points @ planes[:, :3].T + planes[:, 3]).max(axis=1)

        stage = Usd.Stage.CreateInMemory()
        self.task.setup(stage, seed=0)
        pack = self.task.objects["Bag"].GetChild("Pack")
        for name in ("Back", "Wing0", "Wing1"):
            with self.subTest(panel=name):
                visible = vertices(pack.GetChild("Visuals").GetChild(name))
                parts = [ConvexHull(vertices(p)) for p in pack.GetChild("Collision").GetChildren()
                         if p.GetName().startswith(name)]
                # Keep each piece inside the textile and preserve the full bearing
                # profile above the rounded 0.8 mm lip on the 177 mm back panel.
                envelope = ConvexHull(visible)
                for piece in parts:
                    self.assertLess(outside(envelope, piece.points).max(), .001)
                surface = visible if name == "Back" else visible[visible[:, 2] >= 177.799]
                gap = np.min([outside(piece, surface) for piece in parts], axis=0)
                self.assertLess(gap.max(), .001)
                self.assertAlmostEqual(sum(p.volume for p in parts)/envelope.volume, 1., delta=.001)

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_physical_seams_and_the_same_end_fitting_for_opposite_twists(self):
        from pxr import Usd, UsdGeom, UsdPhysics

        initial = {}
        for seed in seeds_for("untwist_bag_strap"):
            stage = Usd.Stage.CreateInMemory()
            self.task.setup(stage, seed=seed)
            cache = UsdGeom.XformCache()
            bodies = self.task.objects["Bag"].GetChildren()
            ribbon = sorted((p for p in bodies if p.GetName().startswith("Web")), key=lambda p: p.GetName())
            self.assertGreater(len(ribbon), 10)
            pack = stage.GetPrimAtPath("/World/Bag/Pack")
            tab = stage.GetPrimAtPath("/World/Bag/Tab")
            frames = [pack, *ribbon, tab]
            matrices = np.array([np.asarray(cache.GetLocalToWorldTransform(p)).T for p in frames])
            for parent, child in zip(frames, frames[1:]):
                self.assertTrue(child.HasAPI(UsdPhysics.RigidBodyAPI))
                joint = UsdPhysics.Joint(child.GetChild("Weave"))
                self.assertEqual(joint.GetBody0Rel().GetTargets(), [parent.GetPath()])
                self.assertEqual(joint.GetBody1Rel().GetTargets(), [child.GetPath()])
                start = cache.GetLocalToWorldTransform(parent).Transform(joint.GetLocalPos0Attr().Get())
                end = cache.GetLocalToWorldTransform(child).Transform(joint.GetLocalPos1Attr().Get())
                np.testing.assert_allclose(start, end, atol=1e-7)
            turn, pair, rest = strap.layout(seed)
            metrics = strap.webbing(matrices[:, :3, :3], self.limits)
            self.assertFalse(metrics["flat"])
            bend = len(ribbon)//5
            direction = strap.turn_direction(matrices[0], matrices[bend+1], matrices[-2-bend])
            self.assertEqual(direction, (1 if turn == "Left" else -1, pair == "Same"))
            # Check all eight vertices of every contact patch against the back panel.
            corners = np.array(list(product((-.5, .5), repeat=3)))
            for segment in ribbon:
                tape = segment.GetChild("Collision").GetChild("Tape")
                local = np.linalg.solve(matrices[0], np.asarray(cache.GetLocalToWorldTransform(tape)).T)
                self.assertGreaterEqual(float((corners @ local[2, :3]).min() + local[2, 3]), .177)
            expected = 360. if turn == "Left" else -360.
            self.assertAlmostEqual(metrics["net_twist_deg"], expected if pair == "Same" else 0., delta=5.)
            initial[turn, pair, rest] = np.linalg.solve(matrices[0], matrices[-1])
        for turn, pair, rest in initial:
            np.testing.assert_allclose(initial[turn, pair, rest], initial["Left", "Same", rest], atol=1e-7)

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_cap_clears_the_wide_eye_and_cannot_back_out_through_the_slot(self):
        from pxr import Usd, UsdGeom

        stage = Usd.Stage.CreateInMemory()
        self.task.setup(stage, seed=0)
        pack, tab = (self.task.objects["Bag"].GetChild(k) for k in ("Pack", "Tab"))
        boxes = []
        corners = np.array(list(product((-.5, .5), repeat=3)))
        for prim in tab.GetChild("Collision").GetChildren():
            matrix = np.asarray(UsdGeom.Xformable(prim).GetLocalTransformation()).T
            points = corners @ matrix[:2, :3].T + matrix[:2, 3]
            boxes.append((points.min(axis=0), points.max(axis=0)))

        def radius(name):
            mesh = UsdGeom.Mesh(pack.GetChild("Collision").GetChild(name))
            points = np.asarray(mesh.GetPointsAttr().Get())[:, :2]
            return np.linalg.norm(points - self.task._stud[:2, 3], axis=1).max()

        # The stem needs clearance throughout the slide, even when the cap is captive.
        path = np.linspace([0., 0.], self.task._catch[:2, 3], 41)
        clearance = np.min([np.linalg.norm(path - np.clip(path, lo, hi), axis=1)
                            for lo, hi in boxes], axis=0)
        self.assertGreater(clearance[0], radius("Cap1"))
        self.assertLess(clearance[-1], radius("Cap1"))
        self.assertGreater(clearance.min(), radius("Stem1"))

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_the_head_brings_both_fold_edges_into_view_together(self):
        from pxr import Usd, UsdGeom
        from env.environment import Environment
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        env = Environment()
        stage = env.compose(Usd.Stage.CreateInMemory())
        cameras = {}
        for name in ("cam_head", "cam_left_wrist", "cam_right_wrist"):
            lens = env.cameras.get_camera(stage, name)
            world = np.asarray(UsdGeom.Xformable(lens).ComputeLocalToWorldTransform(0)).T
            sensor = UsdGeom.Camera(lens.GetPrim())
            size = np.array([sensor.GetHorizontalApertureAttr().Get(), sensor.GetVerticalApertureAttr().Get()])
            cameras[name] = world, size / (2. * sensor.GetFocalLengthAttr().Get())
        stop = load_views("untwist_bag_strap")["trace edge"]["q"][-1]
        eye = offline_chains()["C"].fk(np.array(stop))
        eye[2, 3] += TABLE_HEIGHT
        eye[:3, 3] *= .001

        for seed in seeds_for("untwist_bag_strap"):
            stage = Usd.Stage.CreateInMemory()
            self.task.setup(stage, seed=seed)
            cache = UsdGeom.XformCache()
            tape = sorted((p for p in self.task.objects["Bag"].GetChildren() if p.GetName().startswith("Web")),
                          key=lambda p: p.GetName())
            bend = len(tape)//5
            folds = [tape[bend], tape[-1-bend]]
            points = np.array([[cache.GetLocalToWorldTransform(p).Transform((-.0036, y, 0.))
                                for y in (-.0105, .0105)] for p in folds])

            def project(lens):
                rays = (points - lens[:3, 3]) @ lens[:3, :3]
                return rays[:, :, :2] / -rays[:, :, 2:]

            def span(lens):
                pixels = project(lens)
                return np.linalg.norm(pixels[:, 1]-pixels[:, 0], axis=1)

            head, bounds = cameras["cam_head"]
            self.assertTrue(np.all(np.abs(project(eye)) < bounds))
            self.assertTrue(np.all(span(eye) > 2.5 * span(head)))
            # Neither parked wrist includes both edges of both folds.
            for name in ("cam_left_wrist", "cam_right_wrist"):
                wrist, bounds = cameras[name]
                self.assertTrue(np.any(np.abs(project(wrist)) > bounds))


class FastenerTests(unittest.TestCase):
    def setUp(self):
        self.task = task = load_task("untwist_bag_strap")
        task._pack_base, task._tab_base = pose(244), pose(-22, z=-5)
        task._stud, task._grip, task._catch = pose(), pose(-64), pose(-19)
        task.turn, task.pair, task.rest = strap.layout(0)
        still = SimpleNamespace(norm=lambda: 0.)
        data = SimpleNamespace(root_lin_vel_w=[still], root_ang_vel_w=[still])
        bodies = {"/World/Bag/"+name: SimpleNamespace(data=data, matrix=pose()) for name in ("Pack", "Tab")}
        self.transforms = np.zeros((32, 7))
        self.transforms[:, 6] = 1.
        array = SimpleNamespace(numpy=lambda: self.transforms)
        tensor = SimpleNamespace(detach=lambda: SimpleNamespace(cpu=lambda: array))
        links = SimpleNamespace(prim_paths=[f"Web{i:02}" for i in range(len(self.transforms))],
                                get_transforms=lambda: tensor)
        view = SimpleNamespace(create_rigid_body_view=lambda _: links)
        self.sim = SimpleNamespace(physics_steps=0, settings=SimpleNamespace(decimation=1, dt=.01),
                                   context=SimpleNamespace(physics_sim_view=view),
                                   scene=SimpleNamespace(rigid_objects=bodies))
        swap = patch.object(strap, "body_pose", lambda body: body.matrix)
        swap.start()
        self.addCleanup(swap.stop)
        with patch.object(strap, "Contacts", return_value=SimpleNamespace()):
            task.reset(self.sim)

    def tick(self, tab, *, holding=False, force=0., steps=1):
        self.task._tab.matrix = tab
        contact = ContactState(np.array([[0., 0., force]]), holding, holding, not holding)
        self.task._contacts.read = lambda _: contact
        for _ in range(steps):
            self.sim.physics_steps += 1
            self.task.evaluate()
        return self.task.check_success()

    def test_capture_needs_lift_entry_support_and_release(self):
        self.assertFalse(self.tick(pose(19), force=1., steps=80))
        self.tick(pose(z=30), holding=True)
        self.assertFalse(self.tick(pose(19), force=1., steps=80))
        self.tick(pose(z=1), holding=True)
        self.assertFalse(self.tick(pose(19), force=1., holding=True, steps=80))
        self.assertFalse(self.tick(pose(19), steps=80))
        self.assertFalse(self.tick(pose(19), force=1.))
        self.assertTrue(self.tick(pose(19), steps=80))
        for wrong in (pose(19, y=4), pose(19, z=5), pose(19, roll=180), pose(12), pose()):
            self.assertFalse(self.tick(wrong, force=1., steps=80))

    def test_either_face_can_engage_but_residual_half_full_and_double_turns_fail(self):
        self.tick(pose(z=32), holding=True)
        for roll in (-720., -360., -180., 180., 360., 720.):
            with self.subTest(roll=roll):
                angles = np.linspace(0., roll, len(self.transforms)+2)[1:-1]
                self.transforms[:, 3:] = Rotation.from_euler("x", angles, degrees=True).as_quat()
                self.tick(pose(z=1, roll=roll), holding=True)
                self.assertTrue(self.task.outcome.metrics["aperture"])
                self.assertFalse(self.tick(pose(19, roll=roll), force=1., steps=80))
                metrics = self.task.outcome.metrics
                self.assertTrue(metrics["seated"])
                self.assertFalse(metrics["flat"])
                self.assertAlmostEqual(metrics["net_twist_deg"], roll)
        self.transforms[:, 3:] = [0., 0., 0., 1.]
        self.assertTrue(self.tick(pose(19), force=1., steps=80))

    def test_displaced_pack_fails_permanently(self):
        self.tick(pose(z=32), holding=True)
        self.tick(pose(), holding=True)
        self.tick(pose(19, z=2.5), holding=True, force=-.4)
        self.assertTrue(self.tick(pose(19), force=1., steps=80))
        self.assertAlmostEqual(self.task.outcome.metrics["peak_cap_load_n"], .4)
        self.task._pack.matrix = pose(25)
        self.assertFalse(self.tick(pose(44), force=1.))
        self.task._pack.matrix = pose()
        self.assertFalse(self.tick(pose(19), force=1., steps=80))
        self.assertEqual(self.task.outcome.failure, "bag_moved")
