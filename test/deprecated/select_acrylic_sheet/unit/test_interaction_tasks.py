"""Check hidden alternatives and counterexamples without using demonstration trajectories."""

from importlib.util import find_spec
import unittest
from unittest.mock import Mock, patch

import numpy as np

from tasks.definitions import select_acrylic_sheet as acrylic
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.layouts.poses import same_placement
from test.physics.check_probe_pairs import acrylic_layers
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class BranchTests(unittest.TestCase):
    def test_same_goal_in_each_physical_alternative(self):
        name, choices, expected = ("select_acrylic_sheet", acrylic.layout, {"Left", "Right"})
        task = load_task(name, check_assets=False)
        seeds = seeds_for(name)
        with self.subTest(name=name):
            self.assertEqual({choices(s) for s in seeds}, expected)
            self.assertEqual({task.instruction_for(s) for s in seeds}, {task.config.instruction})
            self.assertEqual(task.config.cue.kind, "probe")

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
