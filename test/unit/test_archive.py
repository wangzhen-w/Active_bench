"""Check that retired tasks travel with their assets and stay out of evaluation."""

from importlib.util import find_spec
import json
from pathlib import Path
import unittest

import yaml

from tasks import registry
from tasks.core.base_task import ObjectConfig
from test.demos.catalog import CATALOG


class ArchiveTests(unittest.TestCase):
    root = Path(registry.__file__).parent / "deprecated"
    retired = {"catch_marble", "fetch_spice_tin", "hang_mug", "level_platform", "mount_spool", "pack_cooler",
               "quarantine_bottle", "replace_air_filter", "replenish_socket_case", "restock_coasters",
               "set_length_stop", "rack_clean_plate", "route_parcel", "serve_breakfast",
               "reset_service_panel", "sweep_coffee_beans", "untwist_bag_strap",
               "clear_spray_arm", "inspect_casters", "load_device_stands", "select_acrylic_sheet",
               "separate_hangers",
               "unplug_fan", "aim_spotlight", "set_dosing_volume", "shelve_tray", "set_timer_dial",
               "set_audio_mix", "complete_domino_chain", "serve_tea_tin", "stamp_carton", "level_pool_table",
               "find_album", "water_basil", "mark_tube_leak",
               "adjust_mudguard", "chill_unsealed_jar", "circle_date", "cool_cakes", "fill_coffee_doser",
               "fit_air_deflector", "fit_polarizer", "focus_projector", "hang_tool_caddy",
               "isolate_leak", "light_display", "lock_food_flask", "mark_wall_stud", "match_rack_peg",
               "pack_tennis_ball", "prepare_induction_hob", "restack_loose_block", "restore_work_light",
               "seat_box_latch", "serve_boiled_egg", "set_water_hardness", "slide_shuffle_puck",
               "steady_chopping_board", "toast_bread", "top_up_oil"}

    def test_tasks_are_self_contained_and_not_registered(self):
        active = set(registry.installed_tasks())
        assets = {asset for name in active
                  for obj in registry.load_task(name, check_assets=False).config.objects.values()
                  for asset in obj.asset_ids}
        folders = [p for p in self.root.iterdir() if p.is_dir() and not p.name.startswith("_")]
        self.assertEqual(self.retired, {p.name for p in folders})
        demo_root = Path(__file__).parents[1] / "deprecated"
        self.assertEqual(self.retired, {p.name for p in demo_root.iterdir() if p.is_dir() and not p.name.startswith("_")})
        for folder in folders:
            name = folder.name
            with self.subTest(task=name):
                self.assertNotIn(name, active | set(registry.list_tasks("core")) | CATALOG.keys())
                with self.assertRaisesRegex(ValueError, "Unknown task"):
                    registry.load_task(name)
                self.assertTrue((folder / f"tasks/definitions/{name}.py").is_file())
                config = yaml.safe_load((folder / f"tasks/config/{name}.yaml").read_text())
                products = {asset for obj in config["objects"].values()
                            for asset in ObjectConfig.model_validate(obj).asset_ids}
                shared = {
                    "reset_service_panel": {"monitor_riser/standard"},
                    "set_dosing_volume": {"monitor_riser/standard"},
                    "level_pool_table": {"furniture_wedge"},
                }.get(name, set())
                overlap = {p for p in products if any(a == p or a.startswith(p + "/") for a in assets)}
                self.assertEqual(overlap, shared)
                library = folder / "assets/object"
                self.assertEqual({key.split("/")[0] for key in products},
                                 {p.name for p in library.iterdir() if p.is_dir()})
                for product in products:
                    self.assertTrue((folder / "assets/object" / product / "object.usda").is_file())
                source = folder / "code_assets_gen/objects"
                self.assertTrue(any(source.glob("*.py")))
                descriptions = yaml.safe_load((source / "descriptions.yaml").read_text())
                self.assertTrue(products <= descriptions.keys())
                self.assertTrue(all(any(k == p or k.startswith(p + "/") for p in products)
                                    for k in descriptions))
                archive = demo_root / name
                self.assertEqual(list(json.loads((archive / "demos/paths.json").read_text())), [name])
                demo = yaml.safe_load((archive / "demos/catalog.yaml").read_text())
                seeds = yaml.safe_load((archive / "layouts/seeds.yaml").read_text())
                self.assertNotIn("evaluation_seeds", config)
                self.assertIn(demo[name]["seed"], seeds[name])
                self.assertEqual(set(seeds), {name})
                self.assertTrue((archive / "gallery/task_views.yaml").is_file())
                self.assertTrue((archive / "gallery/object_labels.yaml").is_file())
                self.assertTrue(any((archive / "unit").glob("test_*.py")))
                self.assertFalse((folder / "test").exists())

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_retired_assets_do_not_depend_on_the_live_library(self):
        from pxr import Ar, UsdUtils

        # UsdUtils runs outside Kit. Resolve the built-in glass shader used by
        # the basin against the pinned simulator, just as the renderer does.
        kit = Path(find_spec("isaacsim").submodule_search_locations[0]) / "kit/mdl/core/Base"
        for entry in self.root.glob("*/assets/object/**/object.usda"):
            with self.subTest(product=entry.parent.name):
                folder = (self.root / entry.relative_to(self.root).parts[0]).resolve()
                with Ar.ResolverContextBinder(Ar.DefaultResolverContext([str(kit)])):
                    layers, files, missing = UsdUtils.ComputeAllDependencies(str(entry.resolve()))
                self.assertFalse(missing)
                self.assertTrue(layers)
                for path in [*(layer.realPath for layer in layers), *files]:
                    asset = Path(path).resolve()
                    if asset == (kit / "OmniGlass.mdl").resolve():
                        self.assertTrue(asset.is_file())
                    else:
                        self.assertTrue(asset.is_relative_to(folder), path)
