"""Check hidden alternatives and counterexamples without using demonstration trajectories."""

from importlib.util import find_spec
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.spatial.transform import Rotation

from env.simulation.liquid import water_grid
from tasks.definitions import find_album, inspect_casters, load_device_stands, separate_hangers
from tasks.definitions import select_acrylic_sheet as acrylic
from tasks.definitions import water_basil as basil
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.layouts.poses import same_placement
from test.physics.check_probe_pairs import acrylic_layers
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
            ("select_acrylic_sheet", acrylic.layout, {"Left", "Right"}),
            ("load_device_stands", load_device_stands.weak_stand, {"Left", "Right"}),
            ("separate_hangers", separate_hangers.layout, {"free", "resting", "hooked"}),
            ("find_album", lambda seed: find_album.stock(seed).index("MIRA"), set(range(3, 8))),
        ):
            task = load_task(name, check_assets=False)
            seeds = seeds_for(name)
            with self.subTest(name=name):
                self.assertEqual({choices(s) for s in seeds}, expected)
                self.assertEqual({task.instruction_for(s) for s in seeds}, {task.config.instruction})
                self.assertEqual(task.config.cue.kind, "probe")

    def test_both_caster_failure_modes_and_all_four_corners(self):
        choices = [inspect_casters.layout(s) for s in seeds_for("inspect_casters")]
        self.assertEqual({c for c, f in choices}, set(inspect_casters.CORNERS))
        self.assertEqual({f for c, f in choices}, {"Axle", "Swivel"})
        self.assertTrue(
            any(len({f for corner, f in choices if corner == c}) == 2 for c in inspect_casters.CORNERS)
        )
        deck = pose(yaw=26.0)
        fork = deck @ pose(yaw=-18.0)
        wheel = fork @ incline(45.0)
        np.testing.assert_allclose(inspect_casters.angles(deck, fork, wheel), [45.0, -18.0])

    def test_only_a_moving_edge_exposing_a_second_edge_identifies_the_stack(self):
        before = (-56.0, -56.0, 109.0)
        self.assertFalse(acrylic.exposed_layer(before, before))
        self.assertFalse(acrylic.exposed_layer(before, (-30.0, -30.0, 109.0)))
        self.assertFalse(acrylic.exposed_layer(before, (-56.0, -50.0, 109.0)))
        self.assertTrue(acrylic.exposed_layer(before, (-56.0, -30.0, 109.0)))

    def test_swapping_sheets_keeps_outer_placement_only_when_both_layers_match(self):
        def stock(side):
            frames = {}
            for piece, y, z in (("Blank", side, 7), ("Lower", -side, 5.5), ("Upper", -side, 8.5)):
                matrix = np.eye(4)
                matrix[:3, 3] = [-.05, y * .11, z * .001]
                frames["/World/" + piece] = matrix
            frames["/World/Tray"] = np.eye(4)
            return frames

        original, swapped = stock(1), stock(-1)
        self.assertFalse(same_placement(original, swapped))
        self.assertTrue(same_placement(acrylic_layers(original), acrylic_layers(swapped)))
        for name in ("Upper", "Lower", "Blank", "Tray"):
            moved = stock(-1)
            moved["/World/" + name][0, 3] += .001
            self.assertFalse(same_placement(acrylic_layers(original), acrylic_layers(moved)))

    def test_sheet_probe_stops_only_after_positive_evidence_of_a_stack(self):
        task = load_task("select_acrylic_sheet", check_assets=False)
        for stack, slides, sequence in (("R", True, "R"), ("L", True, "RL"), ("L", False, "RL")):
            with self.subTest(stack=stack, slides=slides):
                y = -109.0 if stack == "R" else 109.0
                pieces = {"Blank": -y, "Upper": y, "Lower": y}
                frames = {name: np.eye(4) for name in (*pieces, "Tray")}
                for name, side in pieces.items():
                    frames[name][:2, 3] = (-56.0, side)  # The pilot uses millimetres.
                p = Mock()
                p.pose.side_effect = frames.__getitem__
                p.chains = {k: Mock() for k in "LR"}
                for chain in p.chains.values():
                    chain.solve.return_value = np.zeros(6)
                tried = []

                def push(pilot, arm, profile):
                    tried.append(arm)
                    for name, side in pieces.items():
                        if (side < 0) == (arm == "R") and (name != "Lower" or not slides):
                            frames[name][0, 3] += 21.0

                with patch.object(task, "push_edge", side_effect=push):
                    if slides:
                        task.play_once(p)
                        self.assertEqual(p.grip.call_args_list[0].args[0], "R" if stack == "L" else "L")
                    else:
                        with self.assertRaisesRegex(RuntimeError, "No second layer"):
                            task.play_once(p)
                        p.grip.assert_not_called()
                self.assertEqual("".join(tried), sequence)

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
    def test_equal_total_gauge_is_not_accepted_as_a_single_blank(self):
        from pxr import UsdPhysics

        e = Episode("select_acrylic_sheet")

        def mass(k):
            return UsdPhysics.MassAPI(e.task.objects[k]).GetMassAttr().Get()

        self.assertAlmostEqual(mass("Blank"), mass("Lower") + mass("Upper"), delta=0.0001)
        tray = e.start["Tray"]
        for name, z in (("Lower", 9.5), ("Upper", 12.5)):
            e.bodies[name].set(tray @ pose(z=z))
            e.loads[name, "Tray"] = 0.15
        self.assertFalse(e.wait().success)
        for name in ("Lower", "Upper"):
            e.bodies[name].set(e.start[name])
        e.bodies["Blank"].set(tray @ pose(z=11.0))
        self.assertFalse(e.wait().success)
        e.loads["Blank", "Tray"] = 0.59
        self.assertTrue(e.wait().success)
        e.bodies["Blank"].set(tray @ pose(x=21.0, z=11.0))
        self.assertFalse(e.tick().success)

    def test_jam_is_a_joint_limit_and_only_the_faulty_corner_counts(self):
        from pxr import UsdPhysics

        e = Episode("inspect_casters")
        corner, kind = inspect_casters.layout(0)
        dolly = e.task.objects["Dolly"]
        for c in inspect_casters.CORNERS:
            for k in ("Axle", "Swivel"):
                joint = UsdPhysics.RevoluteJoint(dolly.GetChild(k + c))
                limits = [joint.GetLowerLimitAttr().Get(), joint.GetUpperLimitAttr().Get()]
                self.assertEqual(np.allclose(limits, [-0.6, 0.6]), (k, c) == (kind, corner))

        def mark(name):
            return e.start["Dolly/Fork" + name] @ pose(x=-11.0, z=-1.0)

        e.loads["Tag", "Dolly/Deck"] = 0.19
        e.bodies["Tag"].set(mark(inspect_casters.CORNERS[1]))
        self.assertFalse(e.wait().success)
        e.bodies["Tag"].set(mark(corner))
        e.fingers["Tag"] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        e.bodies["Tag"].set(mark(corner) @ pose(z=9.0))
        self.assertFalse(e.tick().success)

    def test_taking_both_hangers_or_dragging_a_hook_is_not_a_clean_pick(self):
        e = Episode("separate_hangers")
        surface = e.task._surface * 1000.0
        e.bodies["Orange"].set(pose(z=surface + 127.0))
        e.bodies["Teal"].set(pose(z=surface + 74.0))
        e.fingers["Orange"] = 2
        self.assertFalse(e.wait().success)
        e.bodies["Teal"].set(pose(z=surface + 3.6))
        e.loads["Teal", "Table/tabletop"] = 0.31
        e.loads["Orange", "Teal"] = 0.13
        self.assertFalse(e.wait().success)
        e.loads["Orange", "Teal"] = 0.0
        self.assertTrue(e.wait().success)
        e.bodies["Orange"].set(pose(z=surface + 80.0, tilt=30.0))
        self.assertFalse(e.tick().success)
        e.bodies["Orange"].set(pose(z=surface + 127.0))
        e.fingers["Orange"] = 1
        self.assertFalse(e.wait().success)

    def test_album_requires_the_right_disc_an_intact_row_and_a_real_grasp(self):
        e = Episode("find_album", 8)
        target = "Case" + str(find_album.stock(8).index("MIRA"))
        e.bodies["Case1"].set(e.start["Case1"] @ pose(z=170.0))
        e.fingers["Case1"] = 2
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        e.bodies["Case1"].set(e.start["Case1"])
        e.bodies[target].set(e.start[target] @ pose(z=170.0))
        self.assertFalse(e.wait().success)
        e.fingers[target] = 2
        self.assertTrue(e.wait().success)
        e.bodies["Case1"].set(e.start["Case2"])
        e.bodies["Case2"].set(e.start["Case1"])
        self.assertFalse(e.tick().success)

    def test_empty_stands_have_identical_geometry_and_different_torque_limits(self):
        from pxr import UsdPhysics

        for seed in (0, 1):
            e = Episode("load_device_stands", seed)
            for side in ("Left", "Right"):
                stand = e.task.objects[side]
                hinge = stand.GetChild("Tilt")
                drive = UsdPhysics.DriveAPI.Get(hinge, "angular")
                self.assertAlmostEqual(
                    drive.GetMaxForceAttr().Get(),
                    0.09 if side == load_device_stands.weak_stand(seed) else 0.22,
                )
                self.assertEqual(drive.GetTargetPositionAttr().Get(), -25.0)
                self.assertEqual(
                    stand.GetPrimStack()[-1].layer.identifier,
                    e.task.objects["Right"].GetPrimStack()[-1].layer.identifier,
                )
            left = np.linalg.solve(e.start["Left/Base"], e.start["Left/Back"])
            right = np.linalg.solve(e.start["Right/Base"], e.start["Right/Back"])
            np.testing.assert_allclose(left, right, atol=1e-7)

    def test_both_screens_must_be_supported_upright_and_hands_off(self):
        e = Episode("load_device_stands", 0)
        for item, side, height in (("Tablet", "Left", 154.0), ("Phone", "Right", 148.0)):
            ref = e.start[side + "/Back"]
            e.bodies[item].set(ref @ pose(x=9.0, z=height * 0.5))
        e.loads["Phone", "Right/Back"] = 1.77
        self.assertFalse(e.wait().success)
        e.loads["Tablet", "Left/Back"] = 4.21
        e.fingers["Left/Back"] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertTrue(e.wait().success)
        back = e.start["Left/Back"]
        e.bodies["Tablet"].set(back @ pose(x=9.0, z=82.0))
        self.assertFalse(e.tick().success)
        e.bodies["Tablet"].set(back @ pose(x=9.0, z=77.0, yaw=180.0))
        self.assertFalse(e.wait().success)
        folded = back @ incline(-38.0)
        e.bodies["Left/Back"].set(folded)
        e.bodies["Tablet"].set(folded @ pose(x=9.0, z=77.0))
        self.assertFalse(e.wait().success)
