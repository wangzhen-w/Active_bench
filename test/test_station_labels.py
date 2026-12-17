"""Check where to look for the information, independent of a policy or renderer."""

from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.core.base_task import local_frame
from tasks.definitions import route_parcel, serve_tea_tin, stamp_carton
from tasks.registry import load_task


def layouts(name, module):
    task = load_task(name)
    return [module.layout(s) for s in task.config.evaluation_seeds]


class CounterbalanceTests(unittest.TestCase):
    def test_label_order_and_object_starts_vary_independently(self):
        self.assertCountEqual(layouts("serve_tea_tin", serve_tea_tin),
                              product(serve_tea_tin.BLENDS, (-38, 38)))
        self.assertCountEqual(layouts("route_parcel", route_parcel),
                              product(route_parcel.LETTERS, route_parcel.ORDERS))
        self.assertCountEqual(layouts("stamp_carton", stamp_carton),
                              product((0, 90, 180, 270), ("left", "right"), (-13, 13)))


@unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
class StationTests(unittest.TestCase):
    def test_names_stay_on_the_drawer_and_align_with_the_correct_tins(self):
        from pxr import Usd

        task = load_task("serve_tea_tin")
        for seed in task.config.evaluation_seeds:
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            drawer = task.objects["Chest"].GetChild("Drawer")
            order, _ = serve_tea_tin.layout(seed)
            self.assertEqual(task._item, serve_tea_tin.TINS[order.index("MINT")])
            for name, tin in zip(order, serve_tea_tin.TINS, strict=True):
                label = local_frame(drawer, "Bay"+name)
                self.assertAlmostEqual(label[0, 3], task._bays[tin][0, 3])
                self.assertLess(label[1, 3], -.05)
                self.assertTrue(drawer.GetChild("Bay"+name).GetChild("Visuals").GetChild("Name"))
                # No per-tin material or geometry variant can identify the flavour.
                self.assertEqual(task.objects[tin].GetVariantSets().GetNames(), [])
                self.assertEqual(task.config.objects[tin].asset, "tea_tin")

    def test_upright_bin_tags_are_the_frontmost_surface_above_the_deck(self):
        from pxr import Usd, UsdGeom

        task = load_task("route_parcel")
        for seed in task.config.evaluation_seeds:
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            rack = task.objects["Sorter"]
            tag = local_frame(rack, "Tag"+task.address)
            self.assertAlmostEqual(tag[1, 3], task._bin[1, 3])
            # Trace the front edge of every authored surface and collider. A shelf
            # over the card would extend past its outer face at X=-41 mm.
            cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(),
                                      [UsdGeom.Tokens.default_, UsdGeom.Tokens.guide], False, True)
            for prim in Usd.PrimRange(rack):
                if not prim.IsA(UsdGeom.Boundable):
                    continue
                bounds = cache.ComputeRelativeBound(prim, rack).ComputeAlignedBox()
                if bounds.GetMax()[2] > .040:
                    self.assertGreaterEqual(bounds.GetMin()[0], -.04101, str(prim.GetPath()))

    def test_arrow_points_at_the_tab_on_the_long_side_facing_the_robot(self):
        from pxr import Usd

        task = load_task("stamp_carton")
        for seed in task.config.evaluation_seeds:
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            pull = local_frame(task.objects["Carton"], "Pull")[:3, 3]
            self.assertLess(pull[0], -.05)
            self.assertLess(pull[2], task._target[2, 3])
            self.assertGreater(task._target[:2, 0] @ pull[:2], .05)
            np.testing.assert_array_equal(task._target[:2, 0], [0, np.sign(pull[1])])
