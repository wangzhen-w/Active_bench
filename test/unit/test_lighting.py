"""Check benchmark lighting with the installed assets. USD checks require the Isaac USD bindings."""
from dataclasses import asdict
import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import yaml

from env.environment import Environment
from env.paths import ASSETS
from env.seed import sample_choice
from env.scene.composition import compose_scene, load_room
from env.scene.layout import load_scene_preset
from env.scene.config import load_config
from env.simulation.config import load_config as load_simulation_config


class LightingTests(unittest.TestCase):
    def test_local_panorama_sources(self):
        folder = ASSETS / "lighting" / "environment_light" / "hdri"
        manifest = yaml.safe_load((folder / "sources.yaml").read_text())
        self.assertEqual(manifest["license"], "CC0-1.0")
        self.assertCountEqual(manifest["files"], [p.name for p in folder.glob("*.hdr")])
        for filename, entry in manifest["files"].items():
            with self.subTest(hdr=filename):
                self.assertTrue(entry["source"].startswith("https://polyhaven.com/a/"))
                self.assertTrue(entry["url"].endswith("/" + filename))
                with (folder / filename).open("rb") as source:
                    self.assertEqual(hashlib.file_digest(source, "sha256").hexdigest(), entry["sha256"])

    def test_daylight_is_specific_to_the_room(self):
        try:
            from pxr import Usd, UsdLux
        except ImportError:
            self.skipTest("OpenUSD bindings unavailable")
        from code_assets_gen.lighting import DAYLIGHT

        stage = Usd.Stage.CreateInMemory()
        preset = load_scene_preset()
        maps = set()
        for room, profile in preset.lighting.items():
            skies = profile["sky"]["choices"]
            self.assertEqual(set(skies), {"cloudy", "overcast", "sunny"})
            load_room(stage, room)
            default = UsdLux.DomeLight.Get(stage, "/World/Lights/Studio")
            filename = Path(default.GetTextureFileAttr().Get().resolvedPath).name
            self.assertEqual(filename, DAYLIGHT[room]["overcast"].filename)
            for sky in skies:
                with self.subTest(room=room, weather=sky):
                    compose_scene(stage, scene_config=preset, mode="random", seed=24, room=room, sky=sky)
                    info = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
                    dome, = [p for p in stage.Traverse() if p.IsA(UsdLux.DomeLight)]
                    source = DAYLIGHT[room][sky]
                    self.assertEqual(info["hdri"], source.filename)
                    self.assertEqual(info["weather"], sky)
                    self.assertEqual(info["dome_intensity"], source.intensity)
                    self.assertEqual(dome.GetAttribute("xformOp:rotateZ:panorama").Get(), source.yaw)
                    self.assertTrue(dome.GetAttribute("visibleInPrimaryRay").Get())
                    key, = [p for p in stage.Traverse() if p.IsA(UsdLux.DistantLight)]
                    self.assertFalse(key.GetAttribute("visibleInPrimaryRay").Get())
                    direction = info["distant_lights"][str(key.GetPath())]
                    self.assertEqual(direction["specular"], 1. if sky == "sunny" else 0.)
                    self.assertGreater(direction["angle_deg"], 0)
                    self.assertGreater(direction["direction_x"]**2 + direction["direction_y"]**2, .15)
                    self.assertLess(direction["direction_z"], 0.)
                    windows = [p for p in key.GetParent().GetChildren() if p.IsA(UsdLux.RectLight)]
                    self.assertEqual(len(windows), 2)
                    self.assertTrue(all(not p.GetAttribute("visibleInPrimaryRay").Get() for p in windows))
                    self.assertNotIn(source.filename, maps)
                    maps.add(source.filename)

    def test_camera_preview_uses_the_lab_preset_and_respects_overrides(self):
        self.assertEqual(load_simulation_config().rendering_mode, "quality")

        class Settings(dict):
            set = set_bool = set_int = dict.__setitem__

        settings = Settings()
        carb = SimpleNamespace(settings=SimpleNamespace(get_settings=lambda: settings))
        with patch.dict("sys.modules", {"carb": carb}):
            env = Environment()
            env.configure_runtime()
            for feature in ("indirectDiffuse", "reflections", "translucency", "ambientOcclusion", "shadows"):
                self.assertTrue(settings[f"/rtx/{feature}/enabled"])
            self.assertFalse(settings["/rtx/post/histogram/enabled"])
            self.assertEqual(settings["/rtx/post/tonemap/filmIso"], env.cameras.exposure["iso"])
            settings["/isaaclab/rendering/rendering_mode"] = "balanced"
            env.render_settings["rtx:reflections:enabled"] = True
            env.configure_runtime()
            self.assertFalse(settings["/rtx/indirectDiffuse/enabled"])
            self.assertTrue(settings["/rtx/reflections/enabled"])

    def test_default_room_on_reused_stage(self):
        try:
            from pxr import Gf, Usd, UsdGeom, UsdLux
        except ImportError:
            self.skipTest("OpenUSD bindings unavailable")
        stage = Usd.Stage.CreateInMemory()
        for assemble in (load_room, compose_scene):
            with self.subTest(assemble=assemble.__name__):
                compose_scene(stage, mode="random", seed=7, room="pantry_studio",
                              finish="walnut", lamps="softbox")
                assemble(stage)
                world = stage.GetDefaultPrim()
                self.assertEqual(world.GetCustomDataByKey("activeBench:room"), "maker_workshop")
                self.assertEqual(world.GetVariantSet("table").GetVariantSelection(), "rectangular_table")
                lights = [p for p in stage.Traverse() if p.HasAPI(UsdLux.LightAPI)]
                self.assertCountEqual([p.GetTypeName() for p in lights],
                                      ["DomeLight", "DistantLight"] + ["RectLight"]*7)
                dome = UsdLux.DomeLight(stage.GetPrimAtPath("/World/Lights/Studio"))
                self.assertEqual(Path(dome.GetTextureFileAttr().Get().resolvedPath).name,
                                 "overcast_industrial_courtyard_4k.hdr")
                prim = stage.GetPrimAtPath("/World/Lights/CeilingMount/Fixture/Lights/Key")
                matrix = UsdGeom.XformCache().GetLocalToWorldTransform(prim)
                self.assertTrue(Gf.IsClose(matrix.ExtractTranslation(), Gf.Vec3d(.34, 0, 2.48), 1e-6))
                self.assertFalse(UsdLux.RectLight(prim).GetNormalizeAttr().Get())
                info = world.GetCustomDataByKey("activeBench:environment")
                if assemble is compose_scene:
                    self.assertEqual((info["mode"], info["sky"], info["lamps"]), ("clean", "overcast", "bench_key"))
                    self.assertEqual(info["finish"], "white_oak")
                    self.assertNotIn("seed", info)
                else:
                    self.assertIsNone(info)

    def test_seeded_sampling_survives_recomposition(self):
        try:
            from pxr import Usd
        except ImportError:
            self.skipTest("OpenUSD bindings unavailable")
        preset = load_scene_preset()
        stage = Usd.Stage.CreateInMemory()

        def sample(seed, **options):
            compose_scene(stage, mode="random", seed=seed, scene_config=preset, **options)
            return stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")

        records = [sample(i) for i in range(25)]
        self.assertEqual(sample(0), records[0])
        self.assertNotIn("satin_steel", {r["finish"] for r in records})
        worktop = [sample(i, limits={"finish": ["satin_steel"]}) for i in range(8)]
        self.assertEqual({r["finish"] for r in worktop}, {"satin_steel"})
        self.assertEqual({r["room"] for r in worktop}, {"maker_workshop", "inspection_lab"})
        self.assertEqual({r["table"] for r in records}, {"rectangular_table"})
        for axis in ("room", "lamps", "floor", "wall", "sky", "finish"):
            self.assertGreater(len({r[axis] for r in records}), 1, axis)
        for seed, r in enumerate(records):
            ordinary = ["bench_key", "inspection_bars", "softbox"]
            self.assertEqual(r["lamps"], sample_choice(seed, "lamps", ordinary))
            for axis in ("finish", "floor", "wall"):
                self.assertIn(r[axis], preset.surfaces[axis]["by_room"][r["room"]])
            if r["lamps"] == "softbox":
                glare = sample(seed, limits={"lamps": ["bench_key", "inspection_bars"]})
                self.assertNotEqual(glare["lamps"], "softbox")
                for axis in ("room", "floor", "wall", "sky", "table", "finish"):
                    self.assertEqual(r[axis], glare[axis])

    def test_task_only_fixtures_require_installed_nondefault_names(self):
        config = asdict(load_config())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scene.yaml"
            for name in ("unknown_fixture", config["lamps"]["default"]):
                with self.subTest(fixture=name):
                    config["lamps"]["task_only"] = [name]
                    path.write_text(yaml.safe_dump(config))
                    with self.assertRaisesRegex(ValueError, "lamps.task_only"):
                        load_scene_preset(path)

    def test_card_light_and_diffuser_are_aligned_on_the_rail(self):
        try:
            from pxr import Gf, Usd, UsdGeom, UsdLux
        except ImportError:
            self.skipTest("OpenUSD bindings unavailable")

        stage = Usd.Stage.CreateInMemory()
        compose_scene(stage, limits={"lamps": ["card_spot"]})
        info = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
        self.assertEqual(info["lamps"], "card_spot")
        self.assertEqual(len(info["rect_lights"]), 6)
        path, = info["disk_lights"]
        lamp = UsdLux.DiskLight.Get(stage, path)
        radius = lamp.GetRadiusAttr().Get()
        frame = UsdGeom.XformCache()
        pose = frame.GetLocalToWorldTransform(lamp.GetPrim())
        centre = pose.ExtractTranslation()
        axis = pose.TransformDir(-Gf.Vec3d.ZAxis())
        self.assertTrue(Gf.IsClose(centre, Gf.Vec3d(.536, -.009, 2.445), 1e-6))
        # The card moved 50 mm toward the far edge. Its light follows
        # the reflection of the home camera about the card plane.
        target = Gf.Vec3d(-.070, 0., .840)
        self.assertGreater(Gf.Dot(axis, (target - centre).GetNormalized()), .9999)
        diffuser = UsdGeom.Mesh.Get(stage, "/World/Lights/CeilingMount/Fixture/Diffuser")
        relative = frame.GetLocalToWorldTransform(diffuser.GetPrim()) * pose.GetInverse()
        points = [relative.Transform(Gf.Vec3d(p)) for p in diffuser.GetPointsAttr().Get()]
        self.assertAlmostEqual(min(p[2] for p in points), .002, places=6)
        self.assertGreater(min(max(s*p[i] for p in points) for i in (0, 1) for s in (-1, 1)), radius)

        # Mirror the head position about the fixed, horizontal card. Check the
        # emitter's angular coverage separately from any rendered material response.
        for advance in (0., .105):
            image = Gf.Vec3d(-.26817 + advance, .003, 2*.840 - 1.365)
            for x in (-.014, .014):
                for y in (-.025, .025):
                    point = Gf.Vec3d(-.070 + x, y, .840)
                    ray = point - image
                    hit = point + ray * (Gf.Dot(axis, centre - point) / Gf.Dot(axis, ray))
                    self.assertEqual((hit - centre).GetLength() < radius, advance == 0.)

    def test_composed_lights_use_asset_intensities(self):
        try:
            from pxr import Usd, UsdLux
        except ImportError:
            self.skipTest("OpenUSD bindings unavailable")

        def light_settings(stage):
            return sorted((p.GetTypeName(), p.GetAttribute("inputs:intensity").Get(),
                           p.GetAttribute("inputs:exposure").Get())
                          for p in stage.Traverse() if p.HasAPI(UsdLux.LightAPI))

        config = asdict(load_config())
        for axis in ("room", "lamps", "sky"):
            config[axis]["include"] = ["*"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scene.yaml"
            path.write_text(yaml.safe_dump(config))
            preset = load_scene_preset(path)

        stage = Usd.Stage.CreateInMemory()
        for room, profile in preset.lighting.items():
            fill = ASSETS / "lighting" / "room_light" / (room + ".usda")
            fills = 2 * light_settings(Usd.Stage.Open(str(fill)))
            # In addition to the flush panels, fixed lights serve the actual furniture in each set.
            stock = Usd.Stage.Open(str(ASSETS / "room" / room / "room.usda"))
            lights = stock.GetDefaultPrim().GetChild("Lights")
            accents = [(p.GetTypeName(), p.GetAttribute("inputs:intensity").Get(),
                        p.GetAttribute("inputs:exposure").Get())
                       for p in lights.GetChildren() if p.IsA(UsdLux.RectLight)]
            self.assertEqual(len(accents), {"pantry_studio": 2, "arcade_hall": 34}.get(room, 1))
            fills += accents
            for lamp, fixture in profile["lamps"]["choices"].items():
                lamps = light_settings(Usd.Stage.Open(str(fixture)))
                self.assertTrue(lamps)
                for sky, dome in profile["sky"]["choices"].items():
                    with self.subTest(room=room, lamps=lamp, sky=sky):
                        limits = {"room": [room], "lamps": [lamp], "sky": [sky]}
                        compose_scene(stage, limits=limits, scene_config=preset)
                        expected = lamps + fills + light_settings(Usd.Stage.Open(str(dome)))
                        self.assertEqual(light_settings(stage), sorted(expected))


if __name__ == "__main__":
    unittest.main()
