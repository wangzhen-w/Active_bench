"""The beam follows the physical torch. Credit only stable metal inside the dish."""

from importlib.util import find_spec
import unittest

import numpy as np

from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


@unittest.skipUnless(find_spec("pxr"), "Use bash scripts/usd_python.sh")
class SmallRepairs(unittest.TestCase):
    def test_beam_is_on_the_movable_body_and_grazes_the_mat(self):
        from pxr import UsdGeom, UsdLux, UsdPhysics

        e = Episode("recover_screw")
        screw = e.task.objects["Screw"]
        weight_g = UsdPhysics.MassAPI(screw).GetMassAttr().Get()*1000.
        self.assertTrue(.75 < weight_g < .95)
        torch = e.task.objects["Torch"]
        self.assertTrue(torch.HasAPI(UsdPhysics.RigidBodyAPI))
        beam = torch.GetChild("Beam")
        self.assertTrue(beam.IsA(UsdLux.DiskLight))
        self.assertTrue(beam.HasAPI(UsdLux.ShapingAPI))
        transform = np.array(UsdGeom.Xformable(beam).GetLocalTransformation()).T
        np.testing.assert_allclose(-transform[:3, 2], [1., 0., 0.], atol=1e-6)
        self.assertGreater(transform[0, 3], .058)
        radius = UsdLux.DiskLight(beam).GetRadiusAttr().Get()
        self.assertLess(radius, .004)
        # The demo sweeps a level torch 22 mm above the table. Even the
        # nearest allowed fastener must lie in the beam down to the mat.
        height = .022 + radius - .004
        nearest = e.task.config.objects["Screw"].position[0] - .048
        reach = nearest - (-.175 + transform[0, 3])
        angle = UsdLux.ShapingAPI(beam).GetShapingConeAngleAttr().Get()
        self.assertGreater(angle, np.degrees(np.arctan2(height, reach)))
        # Similar triangles give a useful lower bound on the projected shadow
        # even from the highest point of the disk at the nearest sampled site.
        dist = min(Episode("recover_screw", seed=s).start["Screw"][0, 3] for s in seeds_for("recover_screw"))
        shadow = (dist - (-.175+transform[0, 3]))*.0054 / (height-.0054)
        self.assertGreater(shadow, .011)

    def test_in_dish_requires_real_support_release_and_rest(self):
        e = Episode("recover_screw")
        dish = e.start["Dish"]
        e.bodies["Screw"].set(dish @ pose(x=-4, z=8))
        self.assertFalse(e.wait().success)
        e.loads["Screw", "Dish"] = .0082
        e.fingers["Screw"] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        e.bodies["Screw"].data.root_lin_vel_w[0, 0] = .057
        self.assertFalse(e.wait().success)
        e.bodies["Screw"].data.root_lin_vel_w.zero_()
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
        for x, z in [(0, 26), (31, 8), (-48, 7), (5, 1)]:
            e.bodies["Screw"].set(dish @ pose(x=x, z=z))
            self.assertFalse(e.wait().success)

    def test_tipping_the_dish_cannot_complete_the_task(self):
        e = Episode("recover_screw")
        tipped = e.start["Dish"] @ pose(z=10, tilt=42)
        e.bodies["Dish"].set(tipped)
        e.bodies["Screw"].set(tipped @ pose(z=8))
        e.loads["Screw", "Dish"] = .006
        self.assertFalse(e.wait().success)
