"""An impression in the paint and its supporting skin, observable in a travelling reflection."""

from importlib.util import find_spec
import unittest

import numpy as np

from tasks.definitions.mark_door_dent import dent
from test.demos.kinematics import offline_chains
from test.demos.views import load_views
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose


@unittest.skipUnless(find_spec("pxr"), "Use bash scripts/usd_python.sh")
class DoorTests(unittest.TestCase):
    def test_same_dent_on_paint_and_collision_sheet(self):
        from pxr import Usd, UsdGeom
        from tasks.core.base_task import asset_entry

        source = Usd.Stage.Open(str(asset_entry("door_station")))
        base = UsdGeom.Mesh(source.GetDefaultPrim().GetChild("Visuals").GetChild("Skin"))
        pristine = np.asarray(base.GetPointsAttr().Get())
        original = np.asarray(base.GetNormalsAttr().Get())
        for seed in (3, 6):
            e = Episode("mark_door_dent", seed=seed)
            skin = UsdGeom.Mesh(e.stage.GetPrimAtPath("/World/Door/Visuals/Skin"))
            collider = UsdGeom.Mesh(e.stage.GetPrimAtPath("/World/Door/Collision/Skin"))
            pts = np.asarray(skin.GetPointsAttr().Get())
            np.testing.assert_array_equal(pts, np.asarray(collider.GetPointsAttr().Get()))
            np.testing.assert_array_equal(skin.GetFaceVertexIndicesAttr().Get(),
                                          collider.GetFaceVertexIndicesAttr().Get())
            offset = 1000*(pristine[:, 2] - pts[:, 2])
            x, y, _, _, depth = dent(seed)
            np.testing.assert_allclose(pts[offset.argmax(), :2]*1000, [x, y], atol=1.2)
            self.assertAlmostEqual(max(offset), depth, delta=.024)
            n = np.asarray(skin.GetNormalsAttr().Get())
            np.testing.assert_allclose(np.linalg.norm(n, axis=1), 1., atol=2.e-6)
            self.assertGreater(np.max(np.linalg.norm(n-original, axis=1)), .035)

    def test_stripes_cross_every_registered_site_during_the_sweep(self):
        head = offline_chains()["C"]
        for seed in seeds_for("mark_door_dent"):
            e = Episode("mark_door_dent", seed)
            frame = e.task._spot
            point = frame[:3, 3]
            normal = frame[:3, 2]
            poses = load_views("mark_door_dent")["sweep right"]["q"]
            eyes = np.array([head.fk(q)[:3, 3] for q in poses])*.001+[0., 0., .765]
            outgoing = eyes - e.start["Door"][:3, 3] - point
            incident = 2*np.outer(outgoing @ normal, normal) - outgoing
            hit = point + incident*((1.3696-point[2])/incident[:, 2:3])
            across_panel = (hit[:, 0] > .0175) & (hit[:, 0] < .5825)
            lit = across_panel & (np.abs(hit[:, 1]) < .0625)
            self.assertTrue(lit.any(), seed)
            self.assertFalse(lit.all(), seed)

    def test_opening_needs_to_surround_the_dent_after_release(self):
        e = Episode("mark_door_dent", 6)
        e.hold("Ring")
        target = e.start["Door"] @ e.task._spot
        e.loads["Ring", "Door"] = .18
        for delta in (pose(y=23), pose(z=3.), pose(tilt=11)):
            e.bodies["Ring"].set(target @ delta)
            self.assertFalse(e.wait().success)
        e.bodies["Ring"].set(target)
        e.fingers["Ring"] = 1
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        e.loads.clear()
        self.assertFalse(e.wait().success)
        e.loads["Ring", "Door"] = .18
        self.assertFalse(e.tick().success)
        self.assertTrue(e.wait().success)
