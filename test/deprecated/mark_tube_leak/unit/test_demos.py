import unittest

import numpy as np

from tasks.registry import load_task
from test.demos.kinematics import TABLE_HEIGHT, offline_chains
from test.demos.views import load_views
from test.layouts.bank import seeds_for


class DemoTests(unittest.TestCase):
    def test_crayon_grip_does_not_line_up_with_tip_at_the_marking_view(self):
        try:
            from pxr import Usd, UsdGeom
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for the assembled kinematics")

        name = "mark_tube_leak"
        camera = offline_chains()["C"]
        task = load_task(name)
        for seed in seeds_for(name):
            with self.subTest(seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                # Check the rim where the floating tube is marked. Its dry
                # starting point is on the other side of the bench.
                centre = 1000.*task.bath.origin - [0., 0., TABLE_HEIGHT-77.6]
                stop = load_views(name, seed, camera)["mark tyre"]
                lens = camera.fk(np.asarray(stop["q"][-1]))
                eye = lens[:3, 3]
                # Use the full outer rim, including the section nearest the lens.
                # At the 62 mm grasp height, a ray from the tip must clear
                # the 10.5 mm radius of the sleeve where the jaws close.
                radius = 1000 * (task.bath.radius + task.bath.section)
                nearest = np.linalg.norm(eye[:2] - centre[:2]) - radius
                self.assertGreater(eye[2], centre[2] + 62.)
                self.assertGreater(62.*nearest / (eye[2] - centre[2]), 10.5)
                angles = np.arange(72) * (2*np.pi/72)
                unit = np.column_stack([np.cos(angles), np.sin(angles), np.zeros_like(angles)])
                x, y, z = ((centre + radius*unit - eye) @ lens[:3, :3]).T
                self.assertTrue(np.all(np.abs(x) < -.98*z))
                self.assertTrue(np.all(np.abs(y) < -.72*z))
