"""A legal scoring shot has a free crossing, a supported finish and no late correction."""

from importlib.util import find_spec
import unittest
from unittest.mock import patch

import numpy as np

from tasks.definitions.slide_shuffle_puck import SlideShufflePuck, surface
from tasks.rounds import round_layouts
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

TASK = "slide_shuffle_puck"


@unittest.skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")
class ShuffleboardTests(unittest.TestCase):
    def test_nearby_starts_are_resampled_even_with_different_powder(self):
        for run in range(3):
            seeds = round_layouts(TASK, run)
            starts = np.array([SlideShufflePuck.layout_key(s).offsets_mm[0] for s in seeds])
            d = np.linalg.norm(starts[:, None] - starts[None, :], axis=2)
            self.assertGreaterEqual(d[np.triu_indices(len(starts), 1)].min(), 1.)

    def test_speed_changes_only_the_physics_binding_on_the_common_field(self):
        from pxr import UsdPhysics, UsdShade

        samples = []
        for key in {surface(seed) for seed in seeds_for(TASK)}:
            with patch("tasks.definitions.slide_shuffle_puck.surface", return_value=key):
                e = Episode(TASK, 0)
            field = e.stage.GetPrimAtPath("/World/Board/Collision/Field")
            mat = UsdShade.MaterialBindingAPI(field).ComputeBoundMaterial("physics")[0]
            friction = UsdPhysics.MaterialAPI(mat.GetPrim()).GetDynamicFrictionAttr().Get()
            visual = e.stage.GetPrimAtPath("/World/Board/Visuals/Field")
            samples.append((e, friction, visual.GetAttribute("points").Get(),
                            UsdShade.MaterialBindingAPI(visual).ComputeBoundMaterial()[0].GetPath()))
        self.assertEqual(len({f for _, f, _, _ in samples}), 6)
        first, _, mesh, look = samples[0]
        for e, _, points, material in samples:
            self.assertEqual(e.task.instruction, first.task.instruction)
            np.testing.assert_array_equal(points, mesh)
            self.assertEqual(material, look)
            for name in first.start:
                np.testing.assert_array_equal(e.start[name], first.start[name])

    def launch(self):
        e = Episode(TASK, 1)
        e.fingers["Red"] = 1
        e.bodies["Red"].set(e.start["Board"] @ pose(-110., -57., 18.))
        e.tick()
        e.fingers.clear()
        return e

    def finish(self, e, offset=0., load=.89):
        e.bodies["Red"].set(e.start["Board"] @ pose(128.+offset, -57., 18.))
        e.loads["Red", "Board"] = load
        return e.wait().success

    def test_dot_must_be_covered_and_red_must_rest_on_the_board(self):
        self.assertTrue(self.finish(self.launch(), offset=12.))
        self.assertFalse(self.finish(self.launch(), offset=14.))
        self.assertFalse(self.finish(self.launch(), load=0.))
        self.assertFalse(self.finish(Episode(TASK, 1)))

    def test_once_the_front_edge_crosses_the_line_it_is_too_late_to_push(self):
        e = self.launch()
        e.fingers["Red"] = 1
        e.bodies["Red"].set(e.start["Board"] @ pose(-90., -57., 18.))
        self.assertTrue(e.tick().metrics["foul"])
        e.fingers.clear()
        self.assertFalse(self.finish(e))

    def test_pick_and_place_board_movement_or_a_second_puck_cannot_score(self):
        e = self.launch()
        e.hold("Red")
        self.assertFalse(self.finish(e))
        e = self.launch()
        e.bodies["Board"].set(e.start["Board"] @ pose(x=16.))
        e.tick()
        e.bodies["Board"].set(e.start["Board"])
        self.assertFalse(self.finish(e))
        e = self.launch()
        e.loads["Red", "Blue"] = .3
        e.tick()
        e.loads.clear()
        self.assertFalse(self.finish(e))


if __name__ == "__main__":
    unittest.main()
