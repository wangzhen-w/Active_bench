"""Check hidden alternatives and counterexamples without using demonstration trajectories."""

from importlib.util import find_spec
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from env.simulation.liquid import water_grid
from tasks.definitions import find_album
from tasks.definitions import water_basil as basil
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


def incline(angle):
    result = np.eye(4)
    result[:3, :3] = Rotation.from_euler("y", angle, degrees=True).as_matrix()
    return result


class BranchTests(unittest.TestCase):
    def test_same_goal_in_each_physical_alternative(self):
        for name, choices, expected in (
            ("water_basil", basil.layout, {"Left", "Right", "Neither"}),
            ("find_album", lambda seed: find_album.stock(seed).index("MIRA"), set(range(3, 8))),
        ):
            task = load_task(name, check_assets=False)
            seeds = seeds_for(name)
            with self.subTest(name=name):
                self.assertEqual({choices(s) for s in seeds}, expected)
                self.assertEqual({task.instruction_for(s) for s in seeds}, {task.config.instruction})
                self.assertEqual(task.config.cue.kind, "probe")

    def test_albums_have_constant_outer_faces_and_a_real_two_way_search(self):
        starts = []
        for seed in seeds_for("find_album"):
            order = find_album.stock(seed)
            self.assertEqual(len(set(order)), 10)
            self.assertEqual((order[0], order[-1]), ("ALBA", "VALE"))
            self.assertEqual(tuple(sorted(order)), order)
            starts.append(order[5])
        self.assertLess(min(starts), "MIRA")
        self.assertGreater(max(starts), "MIRA")
        self.assertIn("MIRA", starts)
        cases = [pose(x=18.0 * i) @ incline(23.0) for i in range(10)]
        self.assertEqual(find_album.opening(cases), 0)
        for gap in (3, 5, 7):
            opened = [pose(x=18.0 * i) @ incline(-23.0) if i < gap else p for i, p in enumerate(cases)]
            self.assertEqual(find_album.opening(opened), gap)

    def test_marker_reading_is_relative_to_unburied_wood(self):
        image = np.full((480, 640, 3), 165, np.uint8)
        self.assertFalse(basil.damp_wood(image))
        image[426:441] = 60
        self.assertTrue(basil.damp_wood(image))
        self.assertTrue(basil.damp_wood(image // 2))
        with self.assertRaises(RuntimeError):
            basil.damp_wood(np.zeros_like(image))

    def test_charge_starts_in_tilted_vessel_and_is_not_tested_in_world_axes(self):
        frame = pose(x=83.0, y=130.0, z=795.0) @ incline(78.0)
        charge = np.asarray(water_grid(3.5)) * 0.001
        moved = charge @ frame[:3, :3].T + frame[:3, 3]
        self.assertTrue(basil.inside(moved, frame, 25.5, 4.0, 56.5).all())
        self.assertFalse(basil.inside(moved + np.array([0.12, 0.0, 0.0]), frame, 25.5, 4.0, 56.5).any())


@USD
class WaterTests(unittest.TestCase):
    def episode(self, seed):
        from pxr import Usd, UsdGeom

        task = load_task("water_basil")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=seed)
        cup = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(task.objects["Cup"])).T
        # Retain each particle identity when emulating a pour or spill.
        self.points = cup[:3, 3] + 0.001 * np.asarray(water_grid(3.5))
        self.enterContext(patch.object(basil.WaterBasil, "_water", object(), create=True))
        self.enterContext(patch.object(basil, "particle_positions", return_value=self.points))
        e = Episode("water_basil", seed)
        e.loads["Cup", "Table/tabletop"] = 0.33
        return e

    def check_marker(self, e, side):
        key = "Stake" + side
        e.hold(key, 43.0)
        e.bodies[key].set(e.start[key])
        e.tick()

    def pour(self, e, side, indices=slice(None)):
        self.points[indices] = (e.start["Plant" + side] @ pose(z=80.0))[:3, 3]

    def test_two_wet_pots_require_two_checks_and_no_pour(self):
        e = self.episode(0)
        self.assertEqual(basil.layout(0), "Neither")
        self.assertFalse(e.wait().success)
        self.check_marker(e, "Right")
        self.assertFalse(e.wait().success)
        self.check_marker(e, "Left")
        self.assertTrue(e.wait().success)
        water = self.points.copy()
        self.pour(e, "Right", 0)
        self.assertFalse(e.tick().success)
        self.points[:] = water
        self.assertFalse(e.wait().success)

    def test_correct_pour_requires_check_before_water_and_returned_marker(self):
        e = self.episode(9)
        self.assertEqual(basil.layout(9), "Right")
        self.pour(e, "Right")
        self.check_marker(e, "Right")
        self.assertFalse(e.wait().success)
        self.assertFalse(e.task.outcome.metrics["checked_right"])

    def test_first_dry_marker_is_sufficient_and_spill_counts(self):
        e = self.episode(1)
        self.assertEqual(basil.layout(1), "Left")
        self.check_marker(e, "Left")
        self.pour(e, "Left")
        e.bodies["StakeLeft"].set(e.start["StakeLeft"] @ pose(z=8.0))
        self.assertFalse(e.wait().success)
        e.bodies["StakeLeft"].set(e.start["StakeLeft"])
        self.assertTrue(e.wait().success)
        self.points[: len(self.points) // 24] = [0.0, 0.0, 0.76]
        self.assertFalse(e.tick().success)

    def test_buried_tips_and_both_unburied_shafts(self):
        from pxr import Usd

        e = self.episode(9)
        for side, state in (("Left", "damp"), ("Right", "dry")):
            stake = e.task.objects["Stake" + side]
            self.assertEqual(stake.GetVariantSet("moisture").GetVariantSelection(), state)
            self.assertTrue(stake.GetChild("Visuals").GetChild("Wood").IsValid())
            root = e.start["Stake" + side]
            pot = e.start["Plant" + side]
            for part in Usd.PrimRange(stake):
                if part.GetName() != "End" and not part.GetName().startswith("Soil"):
                    continue
                pts = np.asarray(part.GetAttribute("points").Get())
                self.assertLess(pts[:, 2].max() + root[2, 3] - pot[2, 3], 0.086)


@USD
class ManipulationTests(unittest.TestCase):
    def test_album_requires_the_matching_bare_disc_and_a_supported_release(self):
        e = Episode("find_album", 8)
        target = "Disc" + str(find_album.stock(8).index("MIRA"))
        seated = e.start["Player"] @ e.task._seat @ pose(z=0.6) @ incline(-90)
        e.hold("Disc1", height=170)
        e.bodies["Disc1"].set(seated)
        e.loads["Disc1", "Player"] = 0.16
        self.assertFalse(e.wait().success)
        e.bodies["Disc1"].set(e.start["Disc1"])
        e.hold(target, height=170)
        self.assertTrue(e.tick().metrics["lifted"])
        self.assertFalse(e.wait().success)  # Merely extracting the CD is insufficient.
        e.bodies[target].set(seated)
        self.assertFalse(e.wait().success)
        e.loads[target, "Player"] = 0.16
        e.fingers[target] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        for offset in (pose(y=3), pose(x=2.5), incline(180), incline(5)):
            e.bodies[target].set(seated @ offset)
            self.assertFalse(e.tick().success)
        e.bodies[target].set(seated)
        self.assertTrue(e.wait().success)
        e.bodies["Disc1"].set(e.start["Disc1"] @ pose(z=30))
        self.assertFalse(e.tick().success)
        e.bodies["Disc1"].set(e.start["Disc1"])
        e.bodies["Sleeve1"].set(e.start["Sleeve2"])
        e.bodies["Sleeve2"].set(e.start["Sleeve1"])
        self.assertFalse(e.tick().success)

    def test_album_cannot_be_scored_by_moving_the_player_under_an_ungrasped_disc(self):
        e = Episode("find_album", 1)
        target = "Disc" + str(find_album.stock(1).index("MIRA"))
        seat = e.start["Player"] @ e.task._seat @ pose(z=0.6) @ incline(-90)
        e.loads[target, "Player"] = 0.16
        e.bodies[target].set(seat)
        self.assertFalse(e.wait().success)
        e.hold(target, height=170)
        e.bodies[target].set(pose(x=20) @ seat)
        e.bodies["Player"].set(pose(x=20) @ e.start["Player"])
        self.assertFalse(e.wait().success)
