"""Keep the offline object inspector grounded in the current task library and material graphs."""

from pathlib import Path
import unittest

import yaml

from env.object_language import descriptions
from tasks.registry import list_tasks, load_task
from test.gallery.object_gallery import OBJECTS, catalogue, sources
from test.layouts.bank import seeds_for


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
            expected = {key for o in objects for key in o.asset_ids}
            if task == "balance_scale":
                expected.update(f"calibration_weight/{g}g" for g in (5, 10, 20, 50))
            self.assertCountEqual(row["assets"], expected)
        files = set(sources(self.data))
        expected = set()
        for key in self.data["products"]:
            for p in (OBJECTS / key).rglob("*"):
                if p.name in {"material.usda", "properties.yaml", "description.json"} or p.suffix in (".png", ".hdr"):
                    expected.add(p.relative_to(OBJECTS))
        self.assertEqual(files, expected)

    def test_lcds_share_one_linear_emission_map(self):
        from hashlib import sha256
        from code_assets_gen.objects.dual_monitor import LAKE, LAKE_HASH

        bodies = self.data["products"]["dual_monitors"]["bodies"]
        panels = [b["surfaces"]["LCD"] for b in bodies if "LCD" in b["surfaces"]]
        self.assertEqual(len(panels), 2)
        path = Path("dual_monitors/material") / LAKE
        for panel in panels:
            emission = panel["maps"]["emissiveColor"]
            self.assertEqual(emission["file"], path.as_posix())
            self.assertEqual(emission["space"], "raw")
            self.assertEqual(emission["bias"], [0.]*3)
        self.assertEqual(sha256((OBJECTS / path).read_bytes()).hexdigest(), LAKE_HASH)

    def test_balance_reuses_standalone_weights_at_both_seats(self):
        from pxr import Usd

        from tasks.definitions.balance_scale import layout
        from test.gallery.render_task_views import check_instance

        task = load_task("balance_scale")
        weights = [a for a in self.data["tasks"]["balance_scale"]["assets"]
                   if a.startswith("calibration_weight/")]
        self.assertEqual(weights, [f"calibration_weight/{g}g" for g in (5, 10, 20, 50)])
        balance = self.data["products"]["beam_balance"]
        self.assertCountEqual([b["path"] for b in balance["bodies"]],
                              ["beam_balance/Frame", "beam_balance/Beam", "beam_balance/Poise"])
        for key, grams in zip(weights, (5, 10, 20, 50), strict=True):
            body, = self.data["products"][key]["bodies"]
            self.assertEqual(body["path"], key)
            self.assertAlmostEqual(body["mass_g"]["default"], grams, places=4)
            seed = next(s for s in seeds_for("balance_scale") if layout(s)[:2] == (grams, grams))
            stage = Usd.Stage.CreateInMemory()
            task.setup(stage, seed=seed)
            check_instance(stage, "Scale/Weight", key)
            check_instance(stage, "Scale/RearWeight", key)

    def test_examples_show_the_selected_product_and_hold_other_choices_fixed(self):
        from pxr import Usd

        from tasks.definitions import balance_scale, connect_monitor_power
        from test.gallery.render_task_views import check_instance

        views = yaml.safe_load((Path(__file__).parents[1] / "gallery" / "task_views.yaml").read_text())
        for name, family, choices in (
            ("balance_scale", "calibration_weight", lambda seed: balance_scale.layout(seed)[1:]),
            ("connect_monitor_power", "desktop_monitor", connect_monitor_power.layout),
        ):
            row = self.data["tasks"][name]
            examples = row["examples"]
            self.assertCountEqual(examples, [k for k in row["assets"] if k.startswith(family + "/")])
            self.assertEqual(len({choices(s) for s in examples.values()}), 1)
            task = load_task(name)
            anchor = views[name]["examples"]["anchor"]
            for asset, seed in examples.items():
                with self.subTest(asset=asset):
                    self.assertIn(seed, seeds_for(name))
                    stage = Usd.Stage.CreateInMemory()
                    task.setup(stage, seed=seed)
                    check_instance(stage, anchor, asset)
                    other = next(key for key in examples if key != asset)
                    with self.assertRaisesRegex(ValueError, "does not reference"):
                        check_instance(stage, anchor, other)

    def test_public_descriptions_match_the_exported_models(self):
        records = descriptions()
        self.assertEqual(self.data["products"].keys(), records.keys())
        for key, obj in self.data["products"].items():
            with self.subTest(asset=key):
                caption = obj["caption"]
                self.assertEqual(records[key], dict(caption=caption, description=obj["phrases"]))
                self.assertEqual(set(caption), {"name", "color", "material", "size", "shape", "function"})
                for field, terms in caption.items():
                    self.assertIsInstance(terms, list)
                    self.assertTrue(terms and all(isinstance(v, str) and v.strip() for v in terms))
                    self.assertGreaterEqual(len(set(terms)), 2 if field in {"name", "color", "material"} else 1)
                self.assertEqual(len(set(obj["phrases"])), 2)
        for length in ("medium", "long"):
            self.assertEqual(records[f"silicone_spatula/{length}"], records["silicone_spatula/short"])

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
