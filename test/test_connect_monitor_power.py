"""Power inlet visibility, continuity of the flexible lead and physical seating criteria."""

from importlib.util import find_spec
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.core.contact_sensors import ContactState
from tasks.definitions import connect_monitor_power as power
from tasks.registry import load_task


def pose(x=0., y=0., z=0., *, roll=0., pitch=0.):
    result = np.eye(4)
    result[:3, 3] = np.array([x, y, z]) * .001
    result[:3, :3] = Rotation.from_euler("xy", [roll, pitch], degrees=True).as_matrix()
    return result


class LayoutTests(unittest.TestCase):
    def test_moving_the_lead_does_not_identify_the_inlet(self):
        seeds = load_task("connect_monitor_power").config.evaluation_seeds
        self.assertCountEqual([power.layout(s) for s in seeds],
                              product(("Socket0", "Socket1", "Socket2"), (-14, 0, 14)))

    def test_real_depth_and_both_axes_use_the_sloping_inlet_frame(self):
        limits = load_task("connect_monitor_power").config.success
        mouth = pose(100, 84, 940, pitch=-50.)
        for relative in (pose(15), pose(15, roll=180)):
            self.assertTrue(power.alignment(mouth, mouth @ relative, limits)["seated"])
        for relative in (pose(-15), pose(8), pose(21), pose(15, y=2), pose(15, z=2),
                         pose(15, roll=90), pose(15, pitch=180), pose(15, pitch=12)):
            self.assertFalse(power.alignment(mouth, mouth @ relative, limits)["seated"])

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_inlet_is_behind_the_lower_edge_and_outside_the_initial_wrist_images(self):
        from pxr import Usd, UsdGeom
        from env.environment import Environment
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        env = Environment()
        stage = env.compose(Usd.Stage.CreateInMemory())
        lenses = {}
        for name in ("cam_head", "cam_left_wrist", "cam_right_wrist"):
            camera = env.cameras.get_camera(stage, name)
            transform = np.asarray(UsdGeom.Xformable(camera).ComputeLocalToWorldTransform(0)).T.copy()
            transform[2, 3] -= .001 * TABLE_HEIGHT
            lens = UsdGeom.Camera(camera.GetPrim())
            aperture = np.array([lens.GetHorizontalApertureAttr().Get(), lens.GetVerticalApertureAttr().Get()])
            lenses[name] = transform, aperture / (2 * lens.GetFocalLengthAttr().Get())

        chain = offline_chains()["C"]
        views = load_views("connect_monitor_power")
        task = load_task("connect_monitor_power")
        for seed in task.config.evaluation_seeds:
            with self.subTest(seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                head, screen = lenses["cam_head"]
                mouth = task._mouth
                # At reset the eye is behind the plane of the opaque underside.
                self.assertGreater((np.linalg.solve(mouth, head))[0, 3], 0.)
                collar = UsdGeom.Mesh.Get(stage, "/World/Monitor/Inlet/Visuals/Collar")
                xyz = np.array(collar.GetPointsAttr().Get()) + mouth[:3, 3]
                for name in ("cam_left_wrist", "cam_right_wrist"):
                    camera, fov = lenses[name]
                    rays = (xyz-camera[:3, 3]) @ camera[:3, :3]
                    self.assertTrue(np.all(abs(rays[:, 0]) > -rays[:, 2]*fov[0]))
                for label in ("under display", "follow plug"):
                    camera = chain.fk(views[label]["q"][-1])
                    camera[:3, 3] *= .001
                    self.assertLess(np.linalg.solve(mouth, camera)[0, 3], 0.)
                    rays = (xyz-camera[:3, 3]) @ camera[:3, :3]
                    self.assertTrue(np.all(abs(rays[:, :2]) < -rays[:, 2:] * screen))

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_passive_cable_meets_at_every_pivot_without_initial_preload(self):
        from pxr import Usd, UsdGeom, UsdPhysics
        stage = Usd.Stage.CreateInMemory()
        load_task("connect_monitor_power").setup(stage, seed=0)
        cache = UsdGeom.XformCache()
        joints = [UsdPhysics.SphericalJoint(p) for p in stage.Traverse() if p.IsA(UsdPhysics.SphericalJoint)]
        self.assertGreater(len(joints), 2)
        for joint in joints:
            # Both origins must coincide and both cone axes must start within the limit.
            frames = []
            for index in (0, 1):
                target, = getattr(joint, f"GetBody{index}Rel")().GetTargets()
                body = stage.GetPrimAtPath(target)
                self.assertTrue(body.HasAPI(UsdPhysics.RigidBodyAPI))
                world = cache.GetLocalToWorldTransform(body)
                pos = getattr(joint, f"GetLocalPos{index}Attr")().Get()
                rotation = getattr(joint, f"GetLocalRot{index}Attr")().Get()
                frames.append((np.asarray(world.Transform(pos)),
                               np.asarray(world.TransformDir(rotation.Transform((1., 0., 0.))))))
            np.testing.assert_allclose(frames[0][0], frames[1][0], atol=1e-6)
            limit = joint.GetConeAngle0LimitAttr().Get()
            self.assertGreater(frames[0][1] @ frames[1][1], np.cos(np.deg2rad(limit)))


class SeatingTests(unittest.TestCase):
    def setUp(self):
        self.task = task = load_task("connect_monitor_power")
        task._mouth, task._tip, task._grip = pose(z=160, pitch=-50.), pose(34, z=12.5), pose(z=12.5)
        task.socket, task.offset = power.layout(0)
        self.sim = SimpleNamespace(physics_steps=0, settings=SimpleNamespace(decimation=1, dt=.01))
        still = SimpleNamespace(norm=lambda: 0.)
        data = SimpleNamespace(root_lin_vel_w=[still], root_ang_vel_w=[still])
        bodies = {"/World/"+k: SimpleNamespace(data=data, matrix=pose())
                  for k in ("Monitor", "Keyboard", "Lead/Plug")}
        self.sim.scene = SimpleNamespace(rigid_objects=bodies)
        swap = patch.object(power, "body_pose", lambda body: body.matrix)
        swap.start()
        self.addCleanup(swap.stop)
        with patch.object(power, "Contacts", return_value=SimpleNamespace()):
            task.reset(self.sim)

    def tick(self, depth, *, holding=False, force=0., steps=1, side=0.):
        task = self.task
        task._plug.matrix = task._mouth @ pose(depth, side) @ np.linalg.inv(task._tip)
        task._contacts.read = lambda _: ContactState(np.array([[0., 0., force]]), holding, holding, not holding)
        for _ in range(steps):
            self.sim.physics_steps += 1
            task.evaluate()
        return task.check_success()

    def test_lift_release_and_contact_are_all_required(self):
        self.assertFalse(self.tick(15, force=1., steps=90))
        self.assertFalse(self.tick(-10, holding=True))
        self.assertFalse(self.tick(15, holding=True, force=1., steps=90))
        self.assertFalse(self.tick(15, steps=90))
        self.assertFalse(self.tick(10, force=1., steps=90))
        self.assertFalse(self.tick(15, force=1.))
        self.assertTrue(self.tick(15, steps=80))  # A sleeping body can stop reporting force.
        self.assertFalse(self.tick(5))
        self.assertFalse(self.tick(15, steps=80))

    def test_slow_backout_and_keyboard_displacement_revoke_credit(self):
        self.tick(-10, holding=True)
        for i in range(90):
            self.assertFalse(self.tick(15.9 - i*.01, force=.5))
        self.assertTrue(self.tick(15., force=.5, steps=90))
        self.task._keyboard.matrix = pose(12)
        self.assertFalse(self.tick(15., force=.5))
        self.task._keyboard.matrix = pose()
        self.assertFalse(self.tick(15., force=.5, steps=90))
        self.assertEqual(self.task.outcome.failure, "keyboard_moved")

    def test_shifting_the_monitor_is_an_irreversible_failure(self):
        self.task._monitor.matrix = pose(y=10)
        self.tick(-10, holding=True)
        self.assertEqual(self.task.outcome.failure, "monitor_moved")
