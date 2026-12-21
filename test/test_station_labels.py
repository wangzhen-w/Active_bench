"""Check where to look for the information, independent of a policy or renderer."""

from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np

from tasks.core.base_task import local_frame
from tasks.definitions import serve_tea_tin, stamp_carton
from tasks.registry import load_task


def layouts(name, module):
    task = load_task(name)
    return [module.layout(s) for s in task.config.evaluation_seeds]


class CounterbalanceTests(unittest.TestCase):
    def test_label_order_and_object_starts_vary_independently(self):
        self.assertEqual(set(layouts("serve_tea_tin", serve_tea_tin)),
                         set(product(serve_tea_tin.BLENDS, (-38, 38))))
        self.assertSetEqual(set(layouts("stamp_carton", stamp_carton)),
                            set(product((0, 90, 180, 270), stamp_carton.FACES)))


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

    def test_arrow_points_at_the_printed_wall_and_stamp_starts_on_its_pad(self):
        from pxr import Usd, UsdGeom

        task = load_task("stamp_carton")
        starts = set()
        walls = {"front": (-54., 0.), "back": (54., 0.), "left": (0., 89.), "right": (0., -89.)}
        for seed in task.config.evaluation_seeds:
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            mark = local_frame(task.objects["Carton"], "Mark")[:3, 3]
            np.testing.assert_allclose(mark[:2] * 1000, walls[task.face])
            self.assertLess(mark[2], task._target[2, 3])
            np.testing.assert_allclose(task._target[:2, 0], np.sign(walls[task.face]), atol=1e-7)
            self.assertTrue(UsdGeom.Mesh.Get(stage, "/World/Carton/Mark/Visuals/Word"))

            def at(name):
                transform = UsdGeom.Xformable(task.objects[name]).GetLocalTransformation()
                return np.asarray(transform.ExtractTranslation()) * 1000

            stamp, pad, box = map(at, ("Stamp", "Pad", "Carton"))
            # Leave the standard 40 µm settling clearance above the 10 mm pad.
            self.assertAlmostEqual(stamp[2] - pad[2], 10.04, places=5)
            self.assertTrue(np.all(abs(stamp[:2] - pad[:2]) + 22 < 29))
            self.assertGreater(pad[1] - box[1], 93 + 34)
            starts.add(tuple(np.r_[stamp, pad, box]))
        self.assertEqual(len(starts), len(task.config.evaluation_seeds))
