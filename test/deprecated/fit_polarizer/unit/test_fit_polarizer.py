"""Check azimuth, partial screen coverage, and the mechanical seating of a filter."""

import unittest

import numpy as np

from tasks.definitions.fit_polarizer import GREY, layout, on_seat, transmission
from test.physics.fixtures import pose


class Polarization(unittest.TestCase):
    def test_under_room_light_the_two_panes_look_alike(self):
        for angle in (0., 37., 90.):
            for off_screen in (pose(y=70.), pose(x=126.), pose(z=85.), pose(z=-11.), pose(tilt=90.)):
                self.assertEqual(transmission(off_screen, angle), GREY)
        self.assertEqual({layout(s).variant for s in range(12)}, {0, 1})

    def test_analyzer_angle_and_partial_overlap(self):
        self.assertAlmostEqual(transmission(pose(z=4.), 0.), 2*GREY-.002)
        self.assertAlmostEqual(transmission(pose(z=4., yaw=-90.), 0.), .002)
        self.assertAlmostEqual(transmission(pose(z=4., yaw=135.), 45.), 2*GREY-.002)
        self.assertAlmostEqual(transmission(pose(z=4., yaw=45.), 0.), GREY)
        self.assertAlmostEqual(transmission(pose(y=38.5, z=4.), 90.), (GREY+.002)/2.)

    def test_third_sample_breaks_the_diagonal_ambiguity(self):
        for axis in range(180):
            values = [transmission(pose(z=3., yaw=a), axis) for a in (0, -45, -90)]
            self.assertGreater(np.ptp(values), .35)

    def test_gravity_mount_not_just_height(self):
        self.assertTrue(on_seat(pose(yaw=94.)))
        for wrong in (pose(x=3.), pose(z=3.), pose(tilt=4.), pose(tilt=180.)):
            self.assertFalse(on_seat(wrong))
