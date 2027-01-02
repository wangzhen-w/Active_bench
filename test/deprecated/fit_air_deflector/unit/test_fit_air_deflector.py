"""Air is local, pressure reverses across the ports and a hood has an opening."""

from unittest import TestCase

import numpy as np

from tasks.definitions.fit_air_deflector import air_speed, covers, layout, normal_load
from tasks.registry import load_task
from test.physics.fixtures import pose


class AirRegisters(TestCase):
    def test_pressure_depends_on_airflow_and_sheet_attitude(self):
        up = np.array([0., 0., 1.])
        self.assertEqual({layout(seed).variant for seed in range(48)}, {0, 1})
        for supply in (True, False):
            velocity = up*air_speed((0., 0., .06), supply)
            load = normal_load(up, velocity)
            self.assertEqual(load[2] > 0., supply)
            np.testing.assert_allclose(load, normal_load(-up, velocity))
            np.testing.assert_allclose(load*4., normal_load(up, 2.*velocity))
            self.assertEqual(air_speed((0., .12, .06), supply), 0.)
            self.assertLess(abs(air_speed((0., .01, .21), supply)), abs(velocity[2]))
            np.testing.assert_allclose(normal_load(np.array([1., 0., 0.]), velocity), np.zeros(3))

    def test_deflector_sits_over_the_right_opening_and_faces_forward(self):
        limits = load_task("fit_air_deflector", check_assets=False).config.success
        self.assertTrue(covers(pose(x=1., yaw=1.), limits)[0])
        for wrong in (pose(y=-180.), pose(y=16.), pose(z=5.), pose(yaw=180.), pose(tilt=6.)):
            self.assertFalse(covers(wrong, limits)[0])
