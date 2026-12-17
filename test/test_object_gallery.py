"""Keep the offline object inspector grounded in the current task library and material graphs."""

import unittest

import yaml

from tasks.registry import list_tasks, load_task
from test.object_gallery import OBJECTS, catalogue, sources


class ObjectCatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import pxr.Usd  # noqa: F401 - optional USD bindings
        except ImportError:
            raise unittest.SkipTest("Run via bash scripts/usd_python.sh for USD checks")
        cls.data = catalogue()

    def test_all_task_assets_and_textures_included(self):
        self.assertEqual(sorted(self.data["tasks"]), list_tasks())
        for task, row in self.data["tasks"].items():
            objects = load_task(task).config.objects.values()
            self.assertEqual(set(row["assets"]), {o.asset for o in objects})
        files = set(sources(self.data))
        expected = set()
        for key in self.data["products"]:
            for p in (OBJECTS / key).rglob("*"):
                if p.name in {"material.usda", "properties.yaml"} or p.suffix == ".png":
                    expected.add(p.relative_to(OBJECTS))
        self.assertEqual(files, expected)

    def test_alternate_bodies_are_separate(self):
        product = self.data["products"]["beam_balance"]
        bodies = {b["path"]: b for b in product["bodies"]}
        charges = [bodies[f"beam_balance/Charge{n}"] for n in (18, 57, 96)]
        self.assertEqual(len({b["description"] for b in charges}), 1)
        for body in charges:
            expected = yaml.safe_load((OBJECTS / body["path"] / "properties.yaml").read_text())
            self.assertEqual(body["mass_g"]["default"], expected["bodies"]["default"]["mass_g"])

    def test_coating_and_wear_use_different_material_inputs(self):
        window = self.data["products"]["battery_charger"]["bodies"][0]["surfaces"]["Window"]
        self.assertEqual(window["maps"], {})
        self.assertAlmostEqual(window["clearcoatRoughness"], .06)
        surfaces = self.data["products"]["inspection_tray"]["bodies"][0]["surfaces"]
        clean, worn = (surfaces[k]["maps"] for k in ("Polish", "Wear"))
        for channel in ("diffuseColor", "normal", "roughness"):
            images = [(OBJECTS / x[channel]["file"]).read_bytes() for x in (clean, worn)]
            self.assertEqual(images[0] == images[1], channel == "diffuseColor")
            self.assertEqual(worn[channel]["space"], "sRGB" if channel == "diffuseColor" else "raw")
