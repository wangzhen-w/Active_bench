"""Magnetic response and the geometric test for one useful layout mark."""

from unittest import TestCase

import numpy as np

from tasks.definitions.mark_wall_stud import layout, line_score, pull, wax_centre
from tasks.registry import load_task


class HiddenChannel(TestCase):
    def test_magnet_traces_a_continuous_force_field(self):
        self.assertEqual({layout(i).variant for i in range(400)}, set(range(-84, 85, 12)))
        centre = .036
        samples = [pull((-.016, centre+delta, .12), centre) for delta in (-.03, 0., .03)]
        self.assertTrue(all(f[0] > 0 for f in samples))
        self.assertGreater(samples[0][1], 0.)
        self.assertAlmostEqual(samples[1][1], 0.)
        self.assertAlmostEqual(samples[2][1], -samples[0][1])
        distant = pull((-.11, centre, .12), centre)
        self.assertLess(np.linalg.norm(distant), .02*np.linalg.norm(samples[1]))

    def test_a_stroke_is_connected_narrow_and_centred(self):
        limits = load_task("mark_wall_stud", check_assets=False).config.success
        z = np.linspace(94, 142, 19)
        stroke = np.column_stack((np.full_like(z, -36.), z))
        self.assertTrue(line_score(stroke, -36, limits)[0])
        self.assertFalse(line_score(stroke, -12, limits)[0])
        for marks in ([], stroke[:4], stroke[::6], np.vstack((stroke, stroke+[16, 0])),
                      np.vstack((stroke, stroke+[0, 60]))):
            self.assertFalse(line_score(marks, -36, limits)[0])

    def test_strokes_that_only_meet_in_height_are_separate(self):
        limits = load_task("mark_wall_stud", check_assets=False).config.success
        lower = [(-5., z) for z in range(210, 230, 2)]
        upper = [(5., z) for z in range(230, 250, 2)]
        ok, metrics = line_score(lower + upper, 0., limits)
        self.assertFalse(ok)
        self.assertFalse(metrics["continuous"])
        self.assertTrue(line_score(lower + upper + [(0., 229.)], 0., limits)[0])

    def test_a_contact_crossing_the_tip_cannot_leave_two_disjoint_spots(self):
        tip = np.array([36., 158.])
        for site in (tip, tip + [4., 0.], tip - [0., 4.]):
            patch = wax_centre(site, tip)
            self.assertLessEqual(np.linalg.norm(patch - tip), .5)
