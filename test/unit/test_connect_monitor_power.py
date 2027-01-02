"""Power inlet visibility, continuity of the flexible lead and physical seating criteria."""

from importlib.util import find_spec
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from env.object_language import descriptions
from tasks.core.contact_sensors import ContactState
from tasks.definitions import connect_monitor_power as power
from tasks.registry import load_task
from test.layouts.bank import seeds_for


def pose(x=0., y=0., z=0., *, roll=0., pitch=0.):
    result = np.eye(4)
    result[:3, 3] = np.array([x, y, z]) * .001
    result[:3, :3] = Rotation.from_euler("xy", [roll, pitch], degrees=True).as_matrix()
    return result


class LayoutTests(unittest.TestCase):
    def test_all_public_phrases_match_the_installed_model(self):
        task = load_task("connect_monitor_power", check_assets=False)
        spec = task.config.objects["Monitor"]
        choices = ("desktop_monitor/graphite", "desktop_monitor/ivory", "desktop_monitor/teal")
        self.assertCountEqual(spec.asset_ids, choices)
        expected = {(asset, task.config.instruction.format(monitor=phrase), socket, offset)
                    for asset in choices for phrase in descriptions()[asset]["description"]
                    for socket in ("Socket0", "Socket1", "Socket2") for offset in (-14, 0, 14)}
        actual = {(spec.resolve("Monitor", seed).asset, task.instruction_for(seed), *power.layout(seed))
                  for seed in seeds_for("connect_monitor_power")}
        self.assertLessEqual(actual, expected)
        self.assertEqual({a[:2] for a in actual}, {e[:2] for e in expected})

    def test_moving_the_lead_does_not_identify_the_inlet(self):
        seeds = seeds_for("connect_monitor_power")
        self.assertEqual({power.layout(s) for s in seeds},
                         set(product(("Socket0", "Socket1", "Socket2"), (-14, 0, 14))))

    def test_real_depth_and_both_axes_use_the_sloping_inlet_frame(self):
        limits = load_task("connect_monitor_power").config.success
        mouth = pose(100, 84, 940, pitch=-50.)
        for relative in (pose(15), pose(15, roll=180)):
            self.assertTrue(power.alignment(mouth, mouth @ relative, limits)["seated"])
        for relative in (pose(-15), pose(8), pose(21), pose(15, y=2), pose(15, z=2),
                         pose(15, roll=90), pose(15, pitch=180), pose(15, pitch=12)):
            self.assertFalse(power.alignment(mouth, mouth @ relative, limits)["seated"])

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_springs_keep_their_thickness_and_guides_fit_the_plug(self):
        from pxr import Usd, UsdGeom

        task = load_task("connect_monitor_power")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        inlet = task.objects["Monitor"].GetChild("Inlet")
        corners = np.array(list(product((-.5, .5), repeat=3)))

        def box(name):
            shape = inlet.GetChild("Collision").GetChild(name)
            self.assertTrue(shape.IsA(UsdGeom.Cube))
            cube = UsdGeom.Cube(shape)
            transform = np.asarray(cube.GetLocalTransformation()).T
            return (corners * cube.GetSizeAttr().Get()) @ transform[:3, :3].T + transform[:3, 3]

        for i, sign in enumerate((-1, 1)):
            # A thin cooked hull can expand beyond the sloped metal surface.
            leaf = box(f"Leaf{i}")
            mesh = UsdGeom.Mesh(inlet.GetChild("Visuals").GetChild(f"Leaf{i}"))
            metal = np.asarray(mesh.GetPointsAttr().Get())
            distance = np.linalg.norm(leaf[:, None] - metal, axis=2)
            self.assertLess(distance.min(axis=0).max(), 1.e-7)
            self.assertLess(distance.min(axis=1).max(), 1.e-7)
            # The 10 mm plug must clear both broad faces by half a millimetre.
            guide = box(f"Edge{i}") @ task._mouth[:3, :3]
            self.assertAlmostEqual(np.min(sign*guide[:, 2])*1000 - 5., .5, places=5)

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_real_pins_clear_the_barrel_and_copper_liners(self):
        """The hollow terminals share an outer collider. Test their actual inner surfaces."""
        from manifold3d import Manifold, Mesh
        from pxr import Usd, UsdGeom

        task = load_task("connect_monitor_power")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        cache = UsdGeom.XformCache()

        def solid(root, frame, path):
            mesh = UsdGeom.Mesh.Get(stage, root + "/" + path)
            base = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(root))
            local = np.linalg.solve(np.asarray(base).T @ frame,
                                    np.asarray(cache.GetLocalToWorldTransform(mesh.GetPrim())).T)
            points = np.asarray(mesh.GetPointsAttr().Get()) @ local[:3, :3].T + local[:3, 3]
            faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
            part = Manifold(Mesh((1000 * points).astype("float32"), faces.astype("uint32")))
            self.assertGreater(part.volume(), 0.)
            return part

        pins = solid("/World/Monitor", task._mouth, "Inlet/Visuals/Pins")
        barrel = solid("/World/Lead/Plug", task._tip, "Visuals/Connector")
        liners = solid("/World/Lead/Plug", task._tip, "Visuals/Terminals")
        # Approach the lower lip, seat, then tip under the weight of the hanging cord.
        for x, y, z, pitch in [(10.2, .04, -.98, .2), (14.55, -.06, -.87, .22),
                               (14.45, .05, -.4, -2.2), (14.17, .05, .40, -5.32)]:
            with self.subTest(depth=x, height=z, pitch=pitch):
                tf = pose(x, y, z, pitch=pitch)
                tf[:3, 3] *= 1000
                self.assertGreater(pins.min_gap(barrel.transform(tf[:3]), 1.), .30)
                self.assertGreater(pins.min_gap(liners.transform(tf[:3]), 1.), .04)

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
        for seed in seeds_for("connect_monitor_power"):
            with self.subTest(seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                model = task.config.objects["Monitor"].resolve("Monitor", seed)
                reference = task.objects["Monitor"].GetMetadata("references").GetAddedOrExplicitItems()[0]
                self.assertEqual(reference.assetPath, str(model.entry))
                shift = {"graphite": 0, "ivory": -6, "teal": 6}[model.entry.parent.name]
                self.assertAlmostEqual(task._mouth[1, 3]*1000, 54 + 43*int(task.socket[-1]) + shift)
                self.assertEqual(task.instruction, task.instruction_for(seed))
                head, screen = lenses["cam_head"]
                display = np.asarray(UsdGeom.Xformable(task.objects["Monitor"]).GetLocalTransformation()).T.copy()
                display[2, 3] -= .001 * TABLE_HEIGHT
                mouth = display @ task._mouth
                # At reset the eye is behind the plane of the opaque underside.
                self.assertGreater((np.linalg.solve(mouth, head))[0, 3], 0.)
                collar = UsdGeom.Mesh.Get(stage, "/World/Monitor/Inlet/Visuals/Collar")
                transform = np.asarray(collar.ComputeLocalToWorldTransform(0)).T
                xyz = np.array(collar.GetPointsAttr().Get()) @ transform[:3, :3].T + transform[:3, 3]
                xyz[:, 2] -= .001 * TABLE_HEIGHT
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
    def test_continuous_cord_resists_bending_and_twisting(self):
        from pxr import Usd, UsdGeom, UsdPhysics

        stage = Usd.Stage.CreateInMemory()
        load_task("connect_monitor_power").setup(stage, seed=0)
        lead = stage.GetPrimAtPath("/World/Lead")
        cord = sorted(child.GetName() for child in lead.GetChildren() if child.GetName().startswith("Cord"))
        self.assertGreater(len(cord), 2)
        cache = UsdGeom.XformCache()
        bends = []
        for first, second in zip(["Plug", *cord], [*cord, "Adapter"], strict=True):
            joint = UsdPhysics.Joint(lead.GetChild(second).GetChild("Flex"))
            frames = []
            for index, name in enumerate((first, second)):
                body = lead.GetChild(name)
                target, = getattr(joint, f"GetBody{index}Rel")().GetTargets()
                self.assertEqual(target, body.GetPath())
                self.assertTrue(body.HasAPI(UsdPhysics.RigidBodyAPI))
                world = cache.GetLocalToWorldTransform(body)
                pos = getattr(joint, f"GetLocalPos{index}Attr")().Get()
                rotation = getattr(joint, f"GetLocalRot{index}Attr")().Get()
                axes = [world.TransformDir(rotation.Transform(tuple(axis))) for axis in np.eye(3)]
                frames.append((np.asarray(world.Transform(pos)), np.array(axes).T))
            np.testing.assert_allclose(frames[0][0], frames[1][0], atol=1e-6)
            # The exit ramps can bend under gravity. No joint starts against a stop.
            angles = Rotation.from_matrix(frames[0][1].T @ frames[1][1]).as_rotvec(degrees=True)
            for axis, angle in zip("XYZ", angles, strict=True):
                lock = UsdPhysics.LimitAPI(joint.GetPrim(), "trans"+axis)
                self.assertGreater(lock.GetLowAttr().Get(), lock.GetHighAttr().Get())
                limit = UsdPhysics.LimitAPI(joint.GetPrim(), "rot"+axis)
                self.assertLess(limit.GetLowAttr().Get(), angle)
                self.assertGreater(limit.GetHighAttr().Get(), angle)
                drive = UsdPhysics.DriveAPI(joint.GetPrim(), "rot"+axis)
                self.assertGreater(drive.GetStiffnessAttr().Get(), 0.)
                self.assertGreater(drive.GetDampingAttr().Get(), 0.)
                if axis == "Y":
                    bends.append((drive.GetStiffnessAttr().Get(), drive.GetDampingAttr().Get()))
        # The moulded sleeve at each end spreads the bend over several links.
        for end in (bends, bends[::-1]):
            self.assertTrue(np.all(np.diff(end[:4], axis=0) < 0.))
        np.testing.assert_allclose(bends[3:-3], np.broadcast_to(bends[3], (len(bends)-6, 2)))

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_cable_rolls_on_its_jacket_and_each_pivot_is_counted_once(self):
        from pxr import Usd, UsdGeom, UsdPhysics

        stage = Usd.Stage.CreateInMemory()
        load_task("connect_monitor_power").setup(stage, seed=0)
        radius, pitch = .00245, .013
        jacket = UsdGeom.Capsule.Get(stage, "/World/Lead/Cord00/Collision/Cable")
        self.assertTrue(jacket.GetPrim().HasAPI(UsdPhysics.CollisionAPI))
        self.assertEqual(jacket.GetAxisAttr().Get(), "X")
        self.assertAlmostEqual(jacket.GetRadiusAttr().Get(), radius)
        self.assertAlmostEqual(jacket.GetHeightAttr().Get(), pitch)
        centre = jacket.GetLocalTransformation().ExtractTranslation()
        np.testing.assert_allclose(centre, [-pitch / 2, 0., 0.], atol=1e-7)
        body = stage.GetPrimAtPath("/World/Lead/Cord00")
        self.assertAlmostEqual(body.GetAttribute("cable:radius").Get(), jacket.GetRadiusAttr().Get())
        self.assertAlmostEqual(body.GetAttribute("cable:pitch").Get(), jacket.GetHeightAttr().Get())
        mass = UsdPhysics.MassAPI(body).GetMassAttr().Get()
        # The hemispherical end fits into the concave end of the next link.
        # Allow the cross-section error of the 40-sided visible cylinder.
        cylinder = 1460 * np.pi * radius**2 * pitch
        self.assertAlmostEqual(mass, cylinder, delta=cylinder * .005)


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
