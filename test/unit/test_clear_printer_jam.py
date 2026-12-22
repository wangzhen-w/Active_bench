"""The two jams must look alike from above and clear in opposite directions."""

from importlib.util import find_spec
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.core.contact_sensors import ContactState
from tasks.definitions import clear_printer_jam as jam
from tasks.registry import load_task
from test.layouts.bank import seeds_for


def task():
    return load_task("clear_printer_jam")


def pose(x=0., y=0., z=0., *, opening=0.):
    result = np.eye(4)
    result[:3, 3] = np.array([x, y, z]) * .001
    result[:3, :3] = Rotation.from_euler("y", opening, degrees=True).as_matrix()
    return result


class LayoutTests(unittest.TestCase):
    def test_neither_tray_position_nor_strip_location_predicts_the_jam(self):
        expected = product(("infeed", "outfeed"), (-31, 31), (-206, 206))
        self.assertEqual({jam.layout(seed) for seed in seeds_for("clear_printer_jam")}, set(expected))

    def test_paper_must_fit_wholly_in_pocket_and_touch_floor(self):
        self.assertTrue(jam.in_tray(pose()))
        self.assertTrue(jam.in_tray(pose(z=44, opening=180)))
        for outside in (pose(y=42), pose(x=26), pose(z=2), pose(z=-2)):
            self.assertFalse(jam.in_tray(outside))


class Rig:
    """Exercise the real USD frames and scorer with synthetic forces and poses."""

    def __init__(self, seed):
        from pxr import Usd, UsdGeom

        self.stage = Usd.Stage.CreateInMemory()
        self.task = t = task()
        t.setup(self.stage, seed=seed)
        self.start = {k: np.asarray(UsdGeom.Xformable(obj).GetLocalTransformation()).T
                      for k, obj in t.objects.items()}
        zero = [SimpleNamespace(norm=lambda: 0.)]
        data = SimpleNamespace(root_lin_vel_w=zero, root_ang_vel_w=zero)
        self.bodies = {k: SimpleNamespace(data=data, pose=v.copy()) for k, v in self.start.items()}
        scene = SimpleNamespace(rigid_objects={"/World/"+k: v for k, v in self.bodies.items()})
        self.sim = SimpleNamespace(scene=scene, physics_steps=0, settings=SimpleNamespace(dt=.004, decimation=1))
        self.force = {}

        def contact(simulation, path, *supports):
            return SimpleNamespace(read=lambda threshold: self.force[path.split("/")[-1]])

        with patch.object(jam, "Contacts", contact):
            t.reset(self.sim)
        self.sign = 1 if t.roller == "infeed" else -1
        self.tray = self.start["Tray"] @ t._floor

    def vertices(self, path, frame):
        """Return the actual assembled mesh or primitive corners in mm."""
        from pxr import UsdGeom

        prim = self.stage.GetPrimAtPath("/World/"+path)
        world = np.asarray(UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(0.)).T
        transform = np.linalg.solve(frame, world)
        if prim.IsA(UsdGeom.Cube):
            points = np.array(list(product((-.5, .5), repeat=3))) * UsdGeom.Cube(prim).GetSizeAttr().Get()
        else:
            points = np.asarray(UsdGeom.Mesh(prim).GetPointsAttr().Get())
        return 1000*(points @ transform[:3, :3].T + transform[:3, 3])

    def tick(self, *, cover=False, fingers=0, support=0., repeat=1):
        for name in self.bodies:
            count = fingers if name == "Paper" else int(name == "Cover" and cover)
            self.force[name] = ContactState(np.array([[0., 0., support]]), count > 0, count == 2, count == 0)
        for _ in range(repeat):
            self.sim.physics_steps += 1
            result = self.task.evaluate()
        return result

    def open(self, *, touch=True):
        pivot = self.task._pivot
        self.bodies["Cover"].pose = self.start["Printer"] @ pivot @ pose(opening=98) @ np.linalg.inv(pivot)
        return self.tick(cover=touch)

    def draw(self, distance, height=0., *, fingers=2):
        self.bodies["Paper"].pose = pose(x=-distance*self.sign, z=height) @ self.start["Paper"]
        return self.tick(fingers=fingers)


@unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
class PrinterTests(unittest.TestCase):
    def setUp(self):
        change = patch.object(jam, "body_pose", lambda body: body.pose.copy())
        change.start()
        self.addCleanup(change.stop)

    def test_only_the_backing_switches_and_both_tails_start_under_a_roller(self):
        from pxr import UsdGeom

        # Toggle only the roller while holding the continuously sampled placement fixed.
        front = Rig(0)
        roller, strip, tray = jam.layout(0)
        other = "outfeed" if roller == "infeed" else "infeed"
        with patch.object(jam, "layout", return_value=(other, strip, tray)):
            rear = Rig(0)
        self.assertNotEqual(front.sign, rear.sign)
        for name in front.start:
            np.testing.assert_allclose(front.start[name], rear.start[name])
        for rig in (front, rear):
            stage = rig.stage
            for key in ("Labels", "Buckle", "Barcode"):
                visible = UsdGeom.Xformable(stage.GetPrimAtPath("/World/Paper/Visuals/"+key))
                actual = np.asarray(visible.ComputeLocalToWorldTransform(0.)).T
                np.testing.assert_allclose(actual, front.start["Paper"])
            points = rig.vertices(rig.task.config.cue.paths[0].removeprefix("/World/"),
                                  rig.start["Printer"] @ rig.task._deck)
            x = rig.sign * points[:, 0]
            self.assertGreater(x.max(), 40)  # A direct lift intersects the roller.
            self.assertLess(points[:, 2].max(), 9.)
            self.assertLess(np.abs(x-jam.DRAW_MM).max(), 29)
            self.assertGreater(np.abs(x+jam.DRAW_MM).max(), 40)

    def test_flat_contacts_and_clearance_of_the_entire_fold_during_extraction(self):
        for seed in seeds_for("clear_printer_jam"):
            with self.subTest(seed=seed):
                rig = Rig(seed)
                deck = rig.start["Printer"] @ rig.task._deck
                tab = rig.vertices("Cover/Collision/LiftTab", rig.start["Cover"] @ rig.task._tab)
                np.testing.assert_allclose(tab.mean(axis=0), 0., atol=1e-4)
                self.assertEqual(len(tab), 8)
                self.assertAlmostEqual(np.ptp(tab[:, 1]), 34., places=4)
                liner = rig.vertices("Paper/Backing/Collision/Tail", deck)
                crease = rig.vertices("Paper/Collision/Buckle", deck)
                stock = rig.vertices("Paper/Collision/Labels", deck)
                platen = rig.vertices("Printer/Collision/Platen", deck)
                self.assertEqual(len(liner), 8)
                self.assertAlmostEqual(liner[:, 2].min()-platen[:, 2].max(), .04, places=4)
                # The backing starts below one roller. The top folds pass
                # over both, and the lower accordion must clear the opposite
                # roller as well as the trapped end when the arm lifts.
                lower = np.vstack((liner, crease))
                drawn = lower[:, 0] - rig.sign * jam.DRAW_MM
                for index, sign in enumerate((-1, 1)):
                    roller = rig.vertices(f"Printer/Collision/Roller{index}", deck)
                    throat = (sign*roller[:, 0]).min()
                    self.assertLess(liner[:, 2].max(), roller[:, 2].min()-5)
                    self.assertGreater(stock[:, 2].min(), roller[:, 2].max()+2)
                    self.assertLess(np.abs(lower[:, 1]).max(), roller[:, 1].max())
                    self.assertEqual((sign*liner[:, 0]).max() > throat, rig.sign == sign)
                    self.assertLess((sign*drawn).max(), throat-.9)

    def test_closed_housing_has_a_seam_above_the_platen(self):
        rig = Rig(0)
        pivot = rig.start["Printer"] @ rig.task._pivot
        deck = rig.vertices("Printer/Visuals/Platen", pivot)[:, 2].max()
        rim = rig.vertices("Cover/Visuals/Housing", pivot)
        self.assertAlmostEqual(rim[:, 2].min() - deck, .2, places=4)
        # Even a small lower-stop overrun must leave the front lip clear.
        overrun = Rotation.from_euler("y", -.06, degrees=True)
        for key in ("Wall0", "Wall1", "Back", "Chin"):
            vertices = rig.vertices("Cover/Collision/" + key, pivot)
            self.assertAlmostEqual(vertices[:, 2].min() - deck, .2, places=4)
            self.assertGreater(overrun.apply(vertices)[:, 2].min(), deck)
        self.assertGreater(overrun.apply(rim)[:, 2].min(), deck)

    def test_scraps_lettering_replaces_a_layer_of_the_tray_floor(self):
        from pxr import UsdGeom
        import trimesh

        rig = Rig(0)
        floor = rig.vertices("Tray/Collision/Floor", rig.tray)[:, 2].max()

        def surface(key):
            path = "Tray/Visuals/" + key
            points = rig.vertices(path, rig.tray)
            mesh = UsdGeom.Mesh(rig.stage.GetPrimAtPath("/World/" + path))
            faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
            return trimesh.Trimesh(points, faces, process=False)

        tray, lettering = surface("Tray"), surface("Scraps")
        self.assertTrue(tray.is_volume and lettering.is_volume)
        self.assertAlmostEqual(lettering.bounds[1, 2], floor, places=5)
        self.assertAlmostEqual(lettering.bounds[0, 2], floor - .06, places=5)
        # Looking through the white top triangles without the inlay, the
        # first blue surface should be the bottom of the matching recess.
        centres = lettering.triangles_center[lettering.face_normals[:, 2] > .999]
        self.assertGreater(len(centres), 0)
        hits, indices, _ = tray.ray.intersects_location(
            centres + [0., 0., 1.], np.tile([0., 0., -1.], (len(centres), 1)), multiple_hits=False)
        self.assertEqual(len(np.unique(indices)), len(centres))
        np.testing.assert_allclose(hits[:, 2], floor - .06, atol=1e-5)

    def test_closed_lid_and_swept_front_lip_clear_the_stock_and_feed_mechanism(self):
        rig = Rig(0)
        pivot = rig.start["Printer"] @ rig.task._pivot
        front = -rig.vertices("Cover/Collision/Chin", pivot)[:, 0].max()
        top = rig.vertices("Cover/Collision/Cap", pivot)[:, 2].min()
        side = rig.vertices("Cover/Collision/Wall1", pivot)[:, 1].min()
        back = rig.vertices("Cover/Collision/Back", pivot)[:, 0].min()

        # Relative to the pivot the moving front lip is nearest at deck
        # height. Points inside that radius cannot catch on the lip at
        # any angle. The top and rear walls swing away from the stock.
        def clear(points):
            x, y, z = points.T
            self.assertLess(np.hypot(x, z).max(), front)
            self.assertLess(z.max(), top)
            self.assertLess(x.max(), back)
            self.assertLess(np.abs(y).max(), side)

        for prim in rig.task.objects["Printer"].GetChild("Collision").GetChildren():
            if prim.GetName().startswith(("Axle", "Roller", "End", "Bearing")):
                clear(rig.vertices("Printer/Collision/"+prim.GetName(), pivot))
        for seed in seeds_for("clear_printer_jam"):
            with self.subTest(seed=seed):
                rig = Rig(seed)
                pivot = rig.start["Printer"] @ rig.task._pivot
                paper_from_hinge = np.linalg.solve(pivot, rig.start["Paper"] @ rig.task._backing)
                clear((paper_from_hinge @ jam.PAPER)[:3].T)

    def test_open_printer_still_requires_a_side_view(self):
        from pxr import UsdGeom
        import trimesh

        from env.camera.config import load_config
        from test.demos.kinematics import TABLE_HEIGHT, offline_chains
        from test.demos.views import load_views

        camera = offline_chains()["C"]
        field = np.tan(np.deg2rad(load_config().cameras["cam_head"].fov) / 2)
        views = load_views("clear_printer_jam")
        # Sample the upper face of the liner between its crease and the roller.
        grid = np.array(list(product(range(10, 29), range(-14, 15), (3,)))) * .001
        for seed in seeds_for("clear_printer_jam"):
            rig = Rig(seed)
            rig.open()
            backing = rig.start["Paper"] @ rig.task._backing
            samples = grid @ backing[:3, :3].T + backing[:3, 3]
            # Only trace the physical occluders. The backing itself lives in
            # a separate variant, outside the folded stock's Visuals scope.
            blockers = []
            for name in ("Printer", "Paper", "Cover"):
                for prim in rig.task.objects[name].GetChild("Visuals").GetChildren():
                    mesh = UsdGeom.Mesh(prim)
                    transform = rig.bodies[name].pose
                    points = np.asarray(mesh.GetPointsAttr().Get()) @ transform[:3, :3].T + transform[:3, 3]
                    faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
                    blockers.append(trimesh.Trimesh(points, faces, process=False))
            model = trimesh.util.concatenate(blockers)
            suffix = " right" if rig.start["Tray"][1, 3] > 0 else ""
            for tag, bound in (("home", 0.), ("under rollers", .5), ("watch crease", .1)):
                with self.subTest(seed=seed, view=tag):
                    q = camera.home if tag == "home" else views[tag+suffix]["q"][-1]
                    frame = camera.fk(q)
                    eye = (frame[:3, 3] + [0, 0, TABLE_HEIGHT]) * .001
                    visible = ~model.ray.intersects_any(samples, eye-samples)
                    rays = (samples-eye) @ frame[:3, :3]
                    self.assertTrue((rays[:, 2] < 0).all())
                    self.assertTrue((np.abs(rays[:, :2]/rays[:, 2:]) < field).all())
                    if tag == "home":
                        self.assertFalse(visible.any())
                    else:
                        self.assertGreater(visible.mean(), bound)

    def test_every_seed_needs_real_opening_clearance_extraction_support_and_closure(self):
        for seed in seeds_for("clear_printer_jam"):
            with self.subTest(seed=seed):
                rig = Rig(seed)
                self.assertFalse(rig.tick().success)
                self.assertFalse(rig.open(touch=False).metrics["opened"])
                self.assertTrue(rig.open().metrics["opened"])
                self.assertFalse(rig.draw(0, fingers=1).metrics["grasped"])
                self.assertTrue(rig.draw(0).metrics["grasped"])
                for wrong in (-18.5, 0, 13.5, 22.):
                    self.assertFalse(rig.draw(wrong).metrics["freed"])
                self.assertFalse(rig.draw(jam.DRAW_MM, height=38).metrics["extracted"])
                self.assertTrue(rig.draw(jam.DRAW_MM).metrics["freed"])
                self.assertFalse(rig.draw(jam.DRAW_MM, height=28).metrics["extracted"])
                self.assertTrue(rig.draw(jam.DRAW_MM, height=68).metrics["extracted"])
                rig.bodies["Paper"].pose = rig.tray
                self.assertFalse(rig.tick(fingers=1, support=.2).metrics["supported"])
                self.assertFalse(rig.tick(support=-.2).metrics["supported"])
                self.assertTrue(rig.tick(support=.2).metrics["supported"])
                self.assertFalse(rig.tick(repeat=150).success)  # Cover still open.
                rig.bodies["Cover"].pose = rig.start["Cover"]
                self.assertFalse(rig.tick(cover=True).success)
                self.assertFalse(rig.tick(repeat=120).success)
                self.assertTrue(rig.tick(repeat=20).success)
                self.assertFalse(rig.tick(fingers=1).success)

    def test_moving_workstation_or_bypassing_extraction_never_passes(self):
        for name in ("Printer", "Tray"):
            rig = Rig(0)
            rig.bodies["Paper"].pose = rig.tray
            self.assertFalse(rig.tick(support=.2, repeat=150).success)
            rig.bodies[name].pose = rig.start[name] @ pose(x=9)
            rig.tick()
            rig.bodies[name].pose = rig.start[name]
            self.assertEqual(rig.tick().failure, name.lower()+"_moved")

    def test_repositioning_the_paper_after_a_forced_lift_cannot_fake_clearance(self):
        rig = Rig(1)
        rig.open()
        rig.draw(0)
        rig.draw(-18.5)
        self.assertFalse(rig.draw(0, height=68).metrics["extracted"])
        rig.bodies["Paper"].pose = rig.tray @ pose(x=-20)
        self.assertFalse(rig.tick(fingers=2).metrics["freed"])
        rig.bodies["Cover"].pose = rig.start["Cover"]
        self.assertFalse(rig.tick(support=.2, repeat=150).success)


if __name__ == "__main__":
    unittest.main()
