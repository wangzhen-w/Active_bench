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
        self.assertCountEqual([jam.layout(seed) for seed in task().config.evaluation_seeds], expected)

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
        self.bodies["Paper"].pose = self.start["Paper"] @ pose(x=-distance*self.sign, z=height)
        return self.tick(fingers=fingers)


@unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
class PrinterTests(unittest.TestCase):
    def setUp(self):
        change = patch.object(jam, "body_pose", lambda body: body.pose.copy())
        change.start()
        self.addCleanup(change.stop)

    def test_only_the_backing_switches_and_both_tails_start_under_a_roller(self):
        from pxr import UsdGeom

        front, rear = Rig(0), Rig(3)
        self.assertNotEqual(front.sign, rear.sign)
        for name in front.start:
            np.testing.assert_allclose(front.start[name], rear.start[name])
        for rig in (front, rear):
            stage = rig.stage
            for key in ("Labels", "Buckle", "Barcode"):
                visible = UsdGeom.Xformable(stage.GetPrimAtPath("/World/Paper/Visuals/"+key))
                actual = np.asarray(visible.ComputeLocalToWorldTransform(0.)).T
                np.testing.assert_allclose(actual, front.start["Paper"])
            tail = UsdGeom.Mesh(stage.GetPrimAtPath(rig.task.config.cue.paths[0]))
            transform = np.asarray(tail.ComputeLocalToWorldTransform(0.)).T
            relative = np.linalg.solve(rig.start["Printer"] @ rig.task._deck, transform)
            points = 1000*(np.asarray(tail.GetPointsAttr().Get()) @ relative[:3, :3].T + relative[:3, 3])
            x = rig.sign * points[:, 0]
            self.assertGreater(x.max(), 40)  # A direct lift intersects the roller.
            self.assertLess(points[:, 2].max(), 9.)
            self.assertLess(np.abs(x-18.5).max(), 29)  # Sliding out frees both edges.
            self.assertGreater(np.abs(x+18.5).max(), 40)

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
        for seed in task().config.evaluation_seeds:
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
        for seed in task().config.evaluation_seeds:
            with self.subTest(seed=seed):
                rig = Rig(seed)
                self.assertFalse(rig.tick().success)
                self.assertFalse(rig.open(touch=False).metrics["opened"])
                self.assertTrue(rig.open().metrics["opened"])
                self.assertFalse(rig.draw(0, fingers=1).metrics["grasped"])
                self.assertTrue(rig.draw(0).metrics["grasped"])
                for wrong in (-18.5, 0, 13.5, 22.):
                    self.assertFalse(rig.draw(wrong).metrics["freed"])
                self.assertFalse(rig.draw(18.5, height=38).metrics["extracted"])
                self.assertTrue(rig.draw(18.5).metrics["freed"])
                self.assertFalse(rig.draw(18.5, height=28).metrics["extracted"])
                self.assertTrue(rig.draw(18.5, height=68).metrics["extracted"])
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
