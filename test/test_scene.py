"""USD composition checks, runnable with standalone OpenUSD."""
import hashlib
import itertools
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
from pxr import Sdf, Usd, UsdGeom, UsdLux, UsdPhysics, UsdShade, UsdUtils

from env.scene_manager.fixtures import Fixture, fitting_angle, measure_fixture
from env.scene_manager.layout_manager import DEFAULT_SCENE_CONFIG, load_scene_preset, scene_options, surface_options
from env.scene_manager.scene import ASSETS, DEFAULT_ROOM, choices, compose_scene, load_room
from env.seed_manager.seed import sample_choice

OCCLUSION_SCENE = Path(__file__).resolve().parent / "fixtures/occlusion/occlusion_probe.usda"


def settings(stage):
    return stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")


def bounds(prim):
    return UsdGeom.BBoxCache(0, ["default"]).ComputeWorldBound(prim).ComputeAlignedRange()


def bound_material_source(prim):
    material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
    if material:
        for spec in material.GetPrim().GetPrimStack():
            layer_path = Path(spec.layer.realPath)
            if layer_path.is_relative_to(ASSETS / "material"):
                return layer_path.parent.name, str(spec.path)


class MaterialLibraryTests(unittest.TestCase):
    def test_material_library_without_a_room(self):
        library = ASSETS / "material"
        stage = Usd.Stage.CreateInMemory()
        sphere = UsdGeom.Sphere.Define(stage, "/Sample")
        slot = UsdShade.Material.Define(stage, "/Looks/Sample")
        binding = UsdShade.MaterialBindingAPI.Apply(sphere.GetPrim())
        binding.Bind(slot)

        dependencies = set()
        modules = set()
        for folder in sorted(library.iterdir()):
            if not folder.is_dir():
                continue
            entry = folder / "material.usda"
            with self.subTest(material=folder.name):
                self.assertTrue(entry.is_file(), entry)
                layers, files, missing = UsdUtils.ComputeAllDependencies(str(entry))
                self.assertFalse(missing, missing)
                local_files = {Path(layer.realPath) for layer in layers} | set(map(Path, files))
                self.assertTrue(all(path.is_relative_to(folder) for path in local_files), local_files)
                dependencies.update(local_files)
                source = Usd.Stage.Open(str(entry))
                prim = source.GetDefaultPrim()
                self.assertEqual([p for p in source.TraverseAll() if p.IsA(UsdShade.Material)], [prim])
                slot.GetPrim().GetReferences().SetReferences([Sdf.Reference(str(entry), prim.GetPath())])
                material, _ = binding.ComputeBoundMaterial()
                self.assertEqual(material.GetPath(), slot.GetPath())
                self.assertTrue(material.GetSurfaceOutput("mdl").HasConnectedSource(), prim.GetPath())
                shader = material.ComputeSurfaceSource("mdl")[0]
                module = Path(shader.GetSourceAsset("mdl").resolvedPath)
                self.assertEqual(module.parent, folder)
                self.assertEqual(list(folder.glob("*.mdl")), [module])
                exports = re.findall(r"^\s*export\s+(?:declarative\s+)?material\s+(\w+)\s*\(", module.read_text(), re.M)
                self.assertEqual(exports, [shader.GetSourceAssetSubIdentifier("mdl")])
                modules.add(module)
                self.assertEqual(material.ComputeSurfaceSource()[0].GetIdAttr().Get(), "UsdPreviewSurface")

        # OpenUSD follows USD asset paths. Texture defaults inside a native MDL come from the module itself.
        for module in modules:
            self.assertTrue(module.is_relative_to(library) and module.is_file(), module)
            code = re.sub(r"//[^\n]*|/\*.*?\*/", "", module.read_text(), flags=re.S)
            for filename in re.findall(r'\btexture_2d\s*\(\s*"([^"]+)"', code):
                path = (module.parent / filename).resolve()
                self.assertTrue(path.is_relative_to(module.parent), path)
                dependencies.add(path)
        for asset in dependencies:
            self.assertTrue(asset.is_relative_to(library) and asset.is_file(), asset)
        for path in library.rglob("*"):
            if path.suffix in {".usd", ".usda", ".usdc", ".mdl", ".exr", ".png", ".jpg"}:
                self.assertIn(path, dependencies)

    def test_textured_materials_have_matching_pbr_inputs(self):
        for entry in (ASSETS / "material").glob("*/material.usda"):
            stage = Usd.Stage.Open(str(entry))
            for prim in stage.GetPseudoRoot().GetChildren():
                if not prim.IsA(UsdShade.Material):
                    continue
                surface = UsdShade.Material(prim).ComputeSurfaceSource()[0]
                textures = {}
                for field in surface.GetInputs():
                    source = field.GetConnectedSource()
                    if source and source[0].GetPrim().GetAttribute("info:id").Get() == "UsdUVTexture":
                        textures[field.GetBaseName()] = source[0]
                if textures:
                    with self.subTest(material=entry.parent.name, surface=str(prim.GetPath())):
                        for field, space in [("diffuseColor", "sRGB"), ("normal", "raw"), ("roughness", "raw")]:
                            self.assertIn(field, textures)
                            node = textures[field]
                            self.assertEqual(node.GetInput("sourceColorSpace").Get(), space)
                            self.assertTrue(Path(node.GetInput("file").Get().resolvedPath).is_file())


class SceneTests(unittest.TestCase):
    def test_shared_asset_dependencies(self):
        reachable = set()
        _, lighting = scene_options()
        entries = set(choices()["room"].values())
        for profiles in lighting.values():
            for profile in profiles.values():
                entries.update(profile["choices"].values())
        for entry in entries:
            layers, files, missing = UsdUtils.ComputeAllDependencies(str(entry))
            self.assertFalse(missing, (entry, missing))
            for path in [layer.realPath for layer in layers] + list(files):
                self.assertTrue(Path(path).is_relative_to(ASSETS), path)
                reachable.add(Path(path))
        for path in ASSETS.rglob("*"):
            if path.is_relative_to(ASSETS / "material"):
                continue  # The material catalog is checked independently of its consumers.
            if path.suffix in {".usd", ".usda", ".usdc", ".hdr", ".exr", ".png", ".jpg"}:
                self.assertIn(path, reachable)
        for entry in choices()["room"].values():
            self.assertEqual({p.name for p in entry.parent.iterdir()}, {"room.usda", "models"})
            room = Usd.Stage.Open(str(entry))
            self.assertFalse(room.GetRootLayer().subLayerPaths)
            root = room.GetDefaultPrim()
            self.assertEqual(root.GetVariantSets().GetNames(), ["table"], entry)
            self.assertTrue(root.GetChild("Lights").GetChild("Studio").IsA(UsdLux.DomeLight))
            self.assertTrue(root.GetChild("Room"))
            if entry.parent.name in ("wide_window_room", "offset_window_room"):
                for node, model in (("Room", "shell.usda"), ("Cabinet", "credenza.usda"),
                                    ("Planter", "potted_plant.usdc"), ("WindowTerrace", "window_terrace.usdc")):
                    with self.subTest(room=entry.parent.name, node=node):
                        part = room.GetRootLayer().GetPrimAtPath("/RoomStructure/" + node)
                        self.assertTrue(part)
                        self.assertIn(Sdf.Reference(f"./models/{model}"), part.referenceList.GetAppliedItems())
            self.assertFalse(root.GetChild("Case"))
            structure = Usd.Stage.CreateInMemory()
            geometry = structure.DefinePrim("/Room", "Xform")
            geometry.GetReferences().AddReference(str(entry), "/RoomStructure")
            self.assertFalse(any(p.HasAPI(UsdLux.LightAPI) for p in structure.Traverse()))

    def test_component_combinations(self):
        parts = choices()
        for scene, room in itertools.product((None, OCCLUSION_SCENE), parts["room"]):
            with self.subTest(scene=scene, room=room):
                stage = compose_scene(Usd.Stage.CreateInMemory(), scene, limits={"room": [room]})
                probe = scene == OCCLUSION_SCENE
                asset_roots = (ASSETS, OCCLUSION_SCENE.parent) if probe else (ASSETS,)
                self.assertEqual(settings(stage).get("scene"), OCCLUSION_SCENE.stem if probe else None)
                self.assertNotIn("task", settings(stage))
                self.assertEqual(settings(stage)["room"], room)
                table = stage.GetPrimAtPath("/World/Table/tabletop")
                self.assertTrue(table.HasAPI(UsdPhysics.CollisionAPI))
                self.assertAlmostEqual(bounds(table).GetMax()[2], 0.74)
                ball = stage.GetPrimAtPath("/World/Ball")
                self.assertEqual(bool(ball), probe)
                if ball:
                    self.assertTrue(ball.HasAPI(UsdPhysics.RigidBodyAPI))
                self.assertEqual(bool(stage.GetPrimAtPath("/World/Screen")), bool(ball))
                for prim in stage.Traverse():
                    self.assertFalse(prim.IsA(UsdGeom.Camera) or prim.IsA(UsdPhysics.Scene), str(prim.GetPath()))
                    self.assertFalse(prim.GetPrimIndex().localErrors, str(prim.GetPath()))
                    for attr in prim.GetAuthoredAttributes():
                        if attr.GetTypeName() == Sdf.ValueTypeNames.Asset and attr.HasAuthoredValue():
                            resolved = attr.Get().resolvedPath
                            self.assertTrue(resolved and any(Path(resolved).is_relative_to(root) for root in asset_roots),
                                            str(attr.GetPath()))
                        for target in attr.GetConnections():
                            self.assertTrue(stage.GetPropertyAtPath(target), str(target))
                    binding = prim.GetRelationship("material:binding")
                    if binding and binding.GetTargets():
                        material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
                        self.assertTrue(material and material.ComputeSurfaceSource()[0], str(prim.GetPath()))
                        self.assertTrue(material.GetSurfaceOutput("mdl").HasConnectedSource(), str(material.GetPath()))
                        mdl = material.ComputeSurfaceSource("mdl")[0].GetSourceAsset("mdl")
                        self.assertTrue(any(Path(mdl.resolvedPath).is_relative_to(root / "material")
                                            for root in asset_roots), str(mdl))

    def test_standalone_room_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            for mode in ("clean", "random"):
                stage = compose_scene(Usd.Stage.CreateInMemory(), mode=mode, seed=7)
                path = str(Path(tmp) / f"{mode}.usda")
                self.assertTrue(stage.GetRootLayer().Export(path))
                reopened = Usd.Stage.Open(path)
                self.assertEqual(settings(reopened), settings(stage))
                self.assertEqual(list(reopened.GetRootLayer().subLayerPaths), [])
                self.assertTrue(reopened.GetPrimAtPath("/World/Table/tabletop"))
                self.assertFalse(reopened.GetRootLayer().HasTimeCodesPerSecond())
                self.assertFalse(any(prim.IsA(UsdGeom.Camera) or prim.IsA(UsdPhysics.Scene)
                                     for prim in reopened.Traverse()))

    def test_replacing_probe_with_default_scene(self):
        stage = compose_scene(Usd.Stage.CreateInMemory(), scene=OCCLUSION_SCENE)
        self.assertTrue(stage.GetPrimAtPath("/World/Ball"))
        self.assertIn(str(OCCLUSION_SCENE), stage.GetRootLayer().subLayerPaths)
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "episode.usda")
            self.assertTrue(stage.GetRootLayer().Export(path))
            reopened = Usd.Stage.Open(path)
            self.assertTrue(reopened.GetPrimAtPath("/World/Screen/screen_panel"))
            self.assertTrue(reopened.GetPrimAtPath("/World/Ball/target_ball"))
        compose_scene(stage, scene=None)
        self.assertNotIn("scene", settings(stage))
        self.assertFalse(stage.GetPrimAtPath("/World/Ball"))
        self.assertFalse(stage.GetPrimAtPath("/World/Screen"))
        self.assertTrue(stage.GetPrimAtPath("/World/Table/tabletop"))
        self.assertFalse(UsdPhysics.Scene.Get(stage, "/World/Physics"))
        for layer in stage.GetUsedLayers():
            self.assertFalse(Path(layer.realPath).is_relative_to(ASSETS.parent / "tasks"), layer.identifier)
            self.assertFalse(Path(layer.realPath).is_relative_to(OCCLUSION_SCENE.parent), layer.identifier)

    def test_load_room_restores_authored_defaults(self):
        def finishes(stage):
            root = stage.GetDefaultPrim().GetPath()
            return {prim.GetPath().MakeRelativePath(root): bound_material_source(prim)
                    for prim in stage.Traverse() if prim.IsA(UsdGeom.Gprim)}

        stage = Usd.Stage.CreateInMemory()
        for room, entry in choices()["room"].items():
            with self.subTest(room=room):
                compose_scene(stage, mode="random", seed=7, room="offset_window_room",
                              floor="concrete", wall="cool_paint", finish="marble", table="round_pedestal")
                load_room(stage, room)
                self.assertEqual(bound_material_source(stage.GetPrimAtPath("/World/Table/wood_top")),
                                 ("white_oak", "/Material"))
                self.assertEqual(finishes(stage), finishes(Usd.Stage.Open(str(entry))))

    def test_export_preserves_selected_material_definitions(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = compose_scene(Usd.Stage.CreateInMemory(), mode="random", seed=7, room="offset_window_room",
                                  table="round_pedestal", finish="marble", floor="cream_enamel", wall="cool_paint")
            path = str(Path(tmp) / "episode.usda")
            self.assertTrue(stage.GetRootLayer().Export(path))
            reopened = Usd.Stage.Open(path)
            self.assertEqual(settings(reopened)["wall"], "cool_paint")
            self.assertEqual(settings(reopened)["floor"], "cream_enamel")
            for path, expected in (("/World/Table/top", ("marble", "/Material")),
                                   ("/World/Room/floor", ("cream_enamel", "/Material")),
                                   ("/World/Room/west_wall", ("cool_paint", "/Material"))):
                with self.subTest(path=path):
                    self.assertEqual(bound_material_source(reopened.GetPrimAtPath(path)), expected)
            floor, _ = UsdShade.MaterialBindingAPI(reopened.GetPrimAtPath("/World/Room/floor")).ComputeBoundMaterial()
            self.assertFalse(any(field.HasConnectedSource() for field in floor.ComputeSurfaceSource()[0].GetInputs()))

    def test_discover_new_surface_by_name_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp)
            for folder in ("room", "table", "lighting"):
                (assets / folder).symlink_to(ASSETS / folder)
            library = assets / "material"
            library.mkdir()
            for folder in (ASSETS / "material").iterdir():
                (library / folder.name).symlink_to(folder)
            (library / "unfinished_tile").mkdir()
            with patch("env.scene_manager.layout_manager.ASSETS", assets):
                before = surface_options()
                shutil.copytree(ASSETS / "material/cream_enamel", library / "basalt")
                pools = surface_options()
                floor = pools["floor"]["choices"]
                self.assertNotIn("unfinished_tile", floor)
                self.assertIn("wood_strip_flooring", floor)
                self.assertNotIn("parquet", floor)
                for axis, pool in pools.items():
                    self.assertEqual(set(pool["choices"]) - before[axis]["choices"].keys(), {"basalt"})
                    self.assertFalse({"potted_plant", "shrub_foliage", "clear_glass"} & pool["choices"].keys())
                seed = next(i for i in range(512) if sample_choice(i, "floor", floor) == "basalt")
                stage = Usd.Stage.CreateInMemory()
                for _ in range(2):
                    compose_scene(stage, mode="random", room="offset_window_room", seed=seed)
                    self.assertEqual(settings(stage)["floor"], "basalt")
                    material, _ = UsdShade.MaterialBindingAPI(stage.GetPrimAtPath("/World/Room/floor")).ComputeBoundMaterial()
                    self.assertIn(str(library / "basalt/material.usda"),
                                  [spec.layer.realPath for spec in material.GetPrim().GetPrimStack()])
                with self.assertRaisesRegex(ValueError, "incompatible wall"):
                    compose_scene(stage, mode="random", room="offset_window_room", wall="potted_plant")
                defaults = assets / "default.yaml"
                config = yaml.safe_load(DEFAULT_SCENE_CONFIG.read_text())
                config["floor"]["exclude"].clear()
                defaults.write_text(yaml.safe_dump(config))
                surfaces = surface_options(defaults)
                self.assertEqual(surfaces["wall"]["choices"], pools["wall"]["choices"])
                self.assertEqual(surfaces["finish"]["choices"], pools["finish"]["choices"])
                floor = surfaces["floor"]["choices"]
                self.assertCountEqual([s.file for s in floor.values()], list(library.glob("*/material.usda")))

    def test_material_names_match_usd_definitions(self):
        for axis, surface in surface_options().items():
            for name, (file, prim) in surface["choices"].items():
                with self.subTest(axis=axis, material=name):
                    layer = Sdf.Layer.FindOrOpen(str(file))
                    default = "/" + layer.defaultPrim
                    path = prim or default
                    self.assertEqual(layer.GetPrimAtPath(path).typeName, "Material")
                    self.assertEqual(path, default)
                    self.assertEqual(name, file.parent.name)

    def test_saved_wall_preset_uses_the_relocated_materials(self):
        config = yaml.safe_load(DEFAULT_SCENE_CONFIG.read_text())
        config["wall"] = {"default": "plaster#/CoolPaint",
                          "submaterials": ["plaster#/CoolPaint", "plaster#/WarmPlaster", "white_plastic#/NeutralWhite"],
                          "include": ["plaster#/*", "white_plastic#/NeutralWhite"], "exclude": ["white_plastic"]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "saved.yaml"
            path.write_text(yaml.safe_dump(config))
            preset = load_scene_preset(path)
            self.assertEqual(preset.surfaces["wall"]["choices"].keys(), {"cool_paint", "warm_plaster"})
            scene = compose_scene(Usd.Stage.CreateInMemory(), limits={"room": ["offset_window_room"]}, scene_config=preset)
            self.assertEqual(bound_material_source(scene.GetPrimAtPath("/World/Room/west_wall")), ("cool_paint", "/Material"))

    def test_room_specific_wall_and_floor_bindings(self):
        stage = Usd.Stage.CreateInMemory()
        compose_scene(stage, mode="random", room="wide_window_room", seed=3, wall="sage_paint")
        for name in ("left_wall_finish", "right_wall_finish"):
            prim = stage.GetPrimAtPath("/World/Room/ArchitecturalDetails/" + name)
            self.assertEqual(bound_material_source(prim), ("sage_paint", "/Material"))
        compose_scene(stage, mode="random", room="open_ceiling_room", seed=3, floor="marble", wall="ivory_paint")
        by_name = {p.GetName(): p for p in stage.Traverse() if p.IsA(UsdGeom.Mesh)}
        for name, expected in (("Towel_Room01_floor_bottom", ("marble", "/Material")),
                               ("Towel_Room01_wall_back", ("ivory_paint", "/Material")),
                               ("Towel_Room01_window_frame_side001", ("neutral_white_plastic", "/Material"))):
            self.assertEqual(bound_material_source(by_name[name]), expected)
        compose_scene(stage, limits={"room": ["open_ceiling_room"], "wall": ["neutral_white_plastic"]})
        self.assertEqual(settings(stage)["wall"], "neutral_white_plastic")
        self.assertFalse(stage.GetPrimAtPath("/World/SceneMaterials"))

    def test_clean_across_scenes(self):
        environments = set()
        for scene in (None, OCCLUSION_SCENE):
            for seed in (1, 11):
                stage = compose_scene(Usd.Stage.CreateInMemory(), scene, mode="clean", seed=seed)
                flat = stage.Flatten()
                layer = Sdf.Layer.CreateAnonymous()
                for name in ("Room", "Table", "Lights", "Cabinet", "Planter", "WindowTerrace"):
                    Sdf.CopySpec(flat, "/World/" + name, layer, "/" + name)
                environments.add(layer.ExportToString())
                self.assertEqual(settings(stage)["room"], DEFAULT_ROOM)
                self.assertNotIn("seed", settings(stage))
                self.assertFalse(stage.GetPrimAtPath("/World/Rug"))
                floor = next(p for p in stage.Traverse() if p.GetName() == "Towel_Room01_floor_bottom")
                self.assertTrue(floor.HasAPI(UsdPhysics.CollisionAPI))
                self.assertAlmostEqual(bounds(floor).GetMax()[2], 0, places=5)
                glass = stage.GetPrimAtPath("/World/Room/Towel_Room01_window_288/Towel_Room01_window")
                material, _ = UsdShade.MaterialBindingAPI(glass).ComputeBoundMaterial()
                self.assertLess(material.ComputeSurfaceSource()[0].GetInput("opacity").Get(), 0.1)
                self.assertFalse(stage.GetPrimAtPath("/World/Room/Towel_Room01_window1_290"))
                hdr = stage.GetAttributeAtPath("/World/Lights/Studio.inputs:texture:file").Get()
                self.assertEqual(Path(hdr.resolvedPath), ASSETS / "lighting/environment_light/hdri/studio_garden_8k.hdr")
                self.assertAlmostEqual(stage.GetAttributeAtPath("/World/Room/RectLight.inputs:intensity").Get(), 2350)
        self.assertEqual(len(environments), 1)

    def test_rooms_keep_their_white_plastic_finishes(self):
        slots = {
            "wide_window_room": [("Room/Looks/white_trim", "white_plastic", 0.38)],
            "open_ceiling_room": [
                ("Room/Looks/WhitePlastic", "neutral_white_plastic", 0.85),
                ("Room/Looks/WhitePlastic2", "dim_white_plastic", 0.60),
                ("Lights/FixtureLooks/WhitePlastic", "neutral_white_plastic", 0.85),
            ],
        }
        for room, finishes in slots.items():
            stage = load_room(Usd.Stage.CreateInMemory(), room)
            for slot, definition, red_tint in finishes:
                with self.subTest(room=room, slot=slot):
                    material = UsdShade.Material.Get(stage, "/World/" + slot)
                    shader = material.ComputeSurfaceSource("mdl")[0]
                    library = ASSETS / "material" / definition
                    self.assertEqual(Path(shader.GetSourceAsset("mdl").resolvedPath), library / (definition + ".mdl"))
                    self.assertEqual(shader.GetSourceAssetSubIdentifier("mdl"), definition)
                    surface = material.ComputeSurfaceSource()[0]
                    texture = surface.GetInput("diffuseColor").GetConnectedSource()[0]
                    self.assertEqual(Path(texture.GetInput("file").Get().resolvedPath), library / "basecolor.png")
                    self.assertAlmostEqual(texture.GetInput("scale").Get()[0], red_tint)

    def test_table_geometry_collision_and_pbr_match_the_selection(self):
        stage = Usd.Stage.CreateInMemory()
        finishes = surface_options()["finish"]["choices"]
        self.assertTrue(finishes)
        for room in choices()["room"]:
            for table, finish in itertools.product(choices()["table"], finishes):
                with self.subTest(room=room, table=table, finish=finish):
                    compose_scene(stage, scene=OCCLUSION_SCENE, limits={"room": [room], "table": [table], "finish": [finish]})
                    circular = table == "round_pedestal"
                    self.assertEqual(bool(stage.GetPrimAtPath("/World/Table/wood_top")), not circular)
                    self.assertEqual(bool(stage.GetPrimAtPath("/World/Table/top")), circular)
                    self.assertEqual(bool(stage.GetPrimAtPath("/World/Table/leg_1_1")), not circular)
                    visual = stage.GetPrimAtPath("/World/Table/" + ("top" if circular else "wood_top"))
                    self.assertTrue(UsdGeom.PrimvarsAPI(visual).GetPrimvar("st").HasValue())
                    collider = stage.GetPrimAtPath("/World/Table/tabletop")
                    self.assertEqual(collider.GetTypeName(), "Cylinder" if circular else "Cube")
                    self.assertTrue(collider.HasAPI(UsdPhysics.CollisionAPI))
                    contact, _ = UsdShade.MaterialBindingAPI(collider).ComputeBoundMaterial("physics")
                    physics = UsdPhysics.MaterialAPI(contact.GetPrim())
                    self.assertAlmostEqual(physics.GetStaticFrictionAttr().Get(), .85)
                    self.assertAlmostEqual(physics.GetDynamicFrictionAttr().Get(), .85)
                    self.assertEqual(physics.GetRestitutionAttr().Get(), 0)
                    self.assertAlmostEqual(bounds(collider).GetMax()[2], .74)
                    self.assertAlmostEqual(bounds(visual).GetMax()[2], .74, places=5)
                    xy = bounds(collider).GetSize()
                    for value, expected in zip(xy, (.96, .96) if circular else (1.20, .70)):
                        self.assertAlmostEqual(value, expected, places=5)
                    for prop in ("Screen", "Ball"):
                        box = bounds(stage.GetPrimAtPath("/World/" + prop))
                        x, y = [max(abs(box.GetMin()[i]), abs(box.GetMax()[i])) for i in range(2)]
                        if circular:
                            self.assertLess(x*x + y*y, .48**2)
                        else:
                            self.assertLess(x, .60)
                            self.assertLess(y, .35)
                    material, _ = UsdShade.MaterialBindingAPI(visual).ComputeBoundMaterial()
                    surface = material.ComputeSurfaceSource()[0]
                    entry, target = finishes[finish]
                    asset_name = entry.parent.name
                    library = Usd.Stage.Open(str(entry))
                    definition = library.GetPrimAtPath(target) if target else library.GetDefaultPrim()
                    self.assertEqual(bound_material_source(visual), (asset_name, str(definition.GetPath())))
                    expected_surface = UsdShade.Material(definition).ComputeSurfaceSource()[0]
                    for name, space in [("diffuseColor", "sRGB"), ("roughness", "raw"), ("normal", "raw")]:
                        field, expected = surface.GetInput(name), expected_surface.GetInput(name)
                        if not expected or not expected.HasConnectedSource():
                            self.assertFalse(field and field.HasConnectedSource())
                            self.assertEqual(field.Get() if field else None, expected.Get() if expected else None)
                            continue
                        self.assertTrue(field and field.HasConnectedSource())
                        sampler = field.GetConnectedSource()[0]
                        image = sampler.GetInput("file").Get()
                        self.assertEqual(Path(image.resolvedPath).parent, ASSETS / "material" / asset_name)
                        self.assertEqual(sampler.GetInput("sourceColorSpace").Get(), space)

    def test_random_sampling_replay_and_paired_controls(self):
        stage = Usd.Stage.CreateInMemory()
        observed = {k: set() for k in ("table", "finish", "sky", "lamps", "floor", "wall")}
        snapshots = []
        for seed in (7, *range(12), 7):
            compose_scene(stage, mode="random", room=DEFAULT_ROOM, seed=seed)
            selected = settings(stage)
            self.assertEqual(selected["seed"], seed)
            self.assertEqual(selected["room"], DEFAULT_ROOM)
            self.assertFalse(stage.GetDefaultPrim().GetPrimIndex().localErrors)
            for key in observed:
                observed[key].add(selected[key])
            dome = UsdLux.DomeLight.Get(stage, "/World/Lights/Studio")
            self.assertEqual(Path(dome.GetTextureFileAttr().Get().resolvedPath).name, selected["hdri"])
            preset_path = ASSETS / "lighting/environment_light" / (selected["sky"] + ".usda")
            preset = Usd.Stage.Open(str(preset_path))
            self.assertEqual(dome.GetIntensityAttr().Get(), UsdLux.DomeLight(preset.GetDefaultPrim()).GetIntensityAttr().Get())
            self.assertTrue(stage.GetPrimAtPath("/World/WindowTerrace/Planter1"))
            self.assertFalse(stage.GetPrimAtPath("/World/Lights/WindowSun"))
            snapshots.append(stage.GetRootLayer().ExportToString())
        self.assertEqual(snapshots[0], snapshots[-1])
        for key, values in observed.items():
            self.assertGreater(len(values), 1, key)
        new_table = "round_pedestal" if selected["table"] == "rectangular_worktable" else "rectangular_worktable"
        compose_scene(stage, mode="random", room=DEFAULT_ROOM, seed=7, table=new_table)
        self.assertEqual(settings(stage), {**selected, "table": new_table})
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "episode.usda")
            self.assertTrue(stage.GetRootLayer().Export(path))
            reopened = Usd.Stage.Open(path)
            self.assertEqual(settings(reopened), settings(stage))
            self.assertEqual(reopened.GetDefaultPrim().GetVariantSet("table").GetVariantSelection(), new_table)
            self.assertEqual(reopened.GetAttributeAtPath("/World/Lights/Studio.inputs:texture:file").Get(), dome.GetTextureFileAttr().Get())
        compose_scene(stage)
        self.assertEqual(settings(stage)["mode"], "clean")
        self.assertEqual(settings(stage)["table"], "rectangular_worktable")
        self.assertNotIn("seed", settings(stage))

    def test_open_ceiling_geometry_and_lighting(self):
        stage = compose_scene(Usd.Stage.CreateInMemory(), limits={"room": ["open_ceiling_room"],
                              "sky": ["brown_photostudio"], "lamps": ["single_rect_strip_original"]})
        room = stage.GetPrimAtPath("/World/Room")
        self.assertEqual(sum(prim.IsA(UsdGeom.Mesh) for prim in Usd.PrimRange(room)), 52)
        hdr = ASSETS / "lighting/environment_light/hdri/brown_photostudio_02_4k.hdr"
        with hdr.open("rb") as source:
            self.assertEqual(hashlib.file_digest(source, "sha256").hexdigest(),
                             "368251c254a47dc7aaf532a515c0bd9ad3708ce5a3c5bb520b1628bcb9a37bc0")
        domes = [UsdLux.DomeLight(p) for p in stage.Traverse() if p.IsA(UsdLux.DomeLight)]
        self.assertEqual(len(domes), 1)
        self.assertEqual(domes[0].GetIntensityAttr().Get(), 1000)
        self.assertEqual(Path(domes[0].GetTextureFileAttr().Get().resolvedPath), hdr)
        lamp = UsdLux.RectLight.Get(stage, "/World/Room/RectLight")
        self.assertEqual(lamp.GetIntensityAttr().Get(), 15000)
        self.assertAlmostEqual(settings(stage)["rect_lights"][str(lamp.GetPath())]["width_m"], 5, places=5)
        floor = next(p for p in stage.Traverse() if p.GetName() == "Towel_Room01_floor_bottom")
        self.assertAlmostEqual(bounds(floor).GetMax()[2], 0, places=5)
        material, _ = UsdShade.MaterialBindingAPI(floor).ComputeBoundMaterial()
        for context in ("mdl", ""):
            self.assertTrue(material.ComputeSurfaceSource(context)[0])
        self.assertFalse(stage.GetPrimAtPath("/World/WindowTerrace"))
        compose_scene(stage, limits={"room": ["open_ceiling_room"], "lamps": ["single_rect_strip_warm"]})
        face = stage.GetPrimAtPath("/World/Room/Towel_Room01_lamp_266/Towel_Room01_lamp")
        diffuser, _ = UsdShade.MaterialBindingAPI(face).ComputeBoundMaterial()
        shader = diffuser.ComputeSurfaceSource("mdl")[0]
        self.assertEqual(shader.GetInput("emissive_intensity").Get(), 88000)
        red, _, blue = shader.GetInput("emissive_color").Get()
        self.assertGreater(red, blue)

    def test_ceiling_fixture_swap(self):
        stage = Usd.Stage.CreateInMemory()
        for name in ("dual_rect_panels_neutral", "single_disk_neutral", "dual_rect_panels_warm"):
            compose_scene(stage, limits={"room": ["offset_window_room"], "lamps": [name]})
            environment = settings(stage)
            disk = name == "single_disk_neutral"
            self.assertEqual(len(environment["rect_lights"]), 0 if disk else 2)
            self.assertEqual(bool(stage.GetPrimAtPath("/World/Room/ceiling_panel_left")), not disk)
            self.assertEqual(bool(stage.GetPrimAtPath("/World/Lights/disk_diffuser")), disk)
            if disk:
                details = environment["disk_lights"]["/World/Lights/ceiling_disk"]
                self.assertAlmostEqual(details["radius_x_m"], .46)
                self.assertEqual(details["kelvin"], 5000)
            for prim in stage.Traverse():
                if prim.HasAPI(UsdLux.LightAPI):
                    definition = prim.GetAttribute("inputs:intensity").GetPropertyStack()[0].layer.realPath
                    self.assertTrue(Path(definition).is_relative_to(ASSETS / "lighting"), definition)

    def test_cross_room_mounts_preserve_size_and_replace_existing_lights(self):
        stage = Usd.Stage.CreateInMemory()
        for room, lamp in ((DEFAULT_ROOM, "single_disk_neutral"), ("offset_window_room", "single_rect_strip_original")):
            compose_scene(stage, mode="random", room=room, seed=7, lamps=lamp)
            world = stage.GetDefaultPrim()
            mount = world.GetAttribute("activeBench:ceilingMount").Get()
            span = world.GetAttribute("activeBench:ceilingSpan").Get()
            rig = stage.GetPrimAtPath("/World/Lights/CeilingFixture")
            box = bounds(rig)
            self.assertAlmostEqual(box.GetMax()[2], mount[2], places=5)
            for i in (0, 1):
                self.assertAlmostEqual(box.GetMidpoint()[i], mount[i], places=5)
                self.assertLessEqual(box.GetSize()[i], span[i] + 1e-5)
            lights = settings(stage)
            if lamp == "single_disk_neutral":
                self.assertFalse(lights["rect_lights"])
                disk, = lights["disk_lights"].values()
                self.assertAlmostEqual(disk["radius_x_m"], .46, places=5)
                self.assertLess(disk["z_m"], mount[2])
            else:
                self.assertNotIn("disk_lights", lights)
                rect, = lights["rect_lights"].values()
                source = ASSETS / "lighting/ceiling_lamp" / (lamp + ".usda")
                self.assertGreater(measure_fixture(source).width, span[0])
                self.assertAlmostEqual(rect["width_m"], 5, places=5)
        load_room(stage)
        self.assertFalse(stage.GetPrimAtPath("/World/Lights/CeilingFixture"))

    def test_oversized_ceiling_fixture_is_excluded(self):
        huge = Fixture((0, 0, 0), 20, 20, None)
        self.assertIsNone(fitting_angle(huge, (5.32, 5.16)))
        self.assertIsNotNone(fitting_angle(Fixture((0, 0, 0), .72, 5.72, None), (5.32, 5.16)))

        def measure(path):
            return huge if path.stem == "single_disk_neutral" else measure_fixture(path)

        with patch("env.scene_manager.layout_manager.measure_fixture", side_effect=measure):
            with self.assertRaisesRegex(ValueError, "incompatible lamps"):
                compose_scene(Usd.Stage.CreateInMemory(), mode="random", lamps="single_disk_neutral", seed=7)

    def test_lighting_from_custom_preset_and_room_preview(self):
        room = "offset_window_room"
        stage = Usd.Stage.CreateInMemory()
        with tempfile.TemporaryDirectory() as tmp:
            preset = Path(tmp) / "studio.yml"
            config = {axis: spec["default"] for axis, spec in yaml.safe_load(DEFAULT_SCENE_CONFIG.read_text()).items()}
            config["room_defaults"] = {room: {"sky": "studio", "lamps": "disk"}}
            rules = {"room": [room], "floor": {"named": {"parquet": "wood_strip_flooring"}}}
            config["room"] = room
            config["floor"] = "parquet"
            rules["sky"], rules["lamps"] = {}, {}  # Older presets keyed lighting choices by room.
            rules["sky"][room] = {"studio": "brown_photostudio"}
            rules["lamps"][room] = {"disk": "single_disk_neutral"}
            (Path(tmp) / "choices.yml").write_text(yaml.safe_dump(rules))
            preset.write_text(yaml.safe_dump(config))
            for mode in ("clean", "random"):
                compose_scene(stage, mode=mode, seed=37, limits={"room": [room]}, scene_config=preset)
                actual = settings(stage)
                self.assertEqual((actual["sky"], actual["lamps"], actual["hdri"]),
                                 ("studio", "single_disk_neutral", "brown_photostudio_02_4k.hdr"))
                self.assertEqual(len(actual["disk_lights"]), 1)
                self.assertFalse(actual["rect_lights"])
                if mode == "clean":
                    self.assertEqual(actual["floor"], "parquet")
            episode = str(Path(tmp) / "episode.usda")
            stage.GetRootLayer().Export(episode)
            preset.unlink()
            reopened = Usd.Stage.Open(episode)
            dome = UsdLux.DomeLight.Get(reopened, "/World/Lights/Studio")
            self.assertEqual(Path(dome.GetTextureFileAttr().Get().resolvedPath).name, actual["hdri"])
            self.assertTrue(UsdLux.DiskLight.Get(reopened, "/World/Lights/ceiling_disk"))
            load_room(stage, room)
            self.assertFalse(stage.GetPrimAtPath("/World/Lights/ceiling_disk"))
            self.assertTrue(UsdLux.RectLight.Get(stage, "/World/Lights/ceiling_panel_left"))
            dome = UsdLux.DomeLight.Get(stage, "/World/Lights/Studio")
            self.assertEqual(Path(dome.GetTextureFileAttr().Get().resolvedPath).name, "studio_garden_8k.hdr")
            self.assertNotIn("sceneAppearance", stage.GetDefaultPrim().GetVariantSets().GetNames())

    def test_single_file_defaults_and_candidate_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = yaml.safe_load(DEFAULT_SCENE_CONFIG.read_text())
            defaults = dict(room="offset_window_room", table="round_pedestal", floor="slate",
                            tabletop="walnut", lamps="dual_rect_panels_warm", sky="night")
            for axis, name in defaults.items():
                config[axis]["default"] = name
            path = Path(tmp) / "studio.yaml"
            (path.parent / "choices.yml").write_text("unrelated: true")
            path.write_text(yaml.safe_dump(config))
            stage = Usd.Stage.CreateInMemory()
            compose_scene(stage, scene_config=path)
            actual = settings(stage)
            for axis in ("room", "table", "floor", "wall", "lamps", "sky"):
                self.assertEqual(actual[axis], config[axis]["default"])
            self.assertEqual(actual["finish"], "walnut")
            self.assertTrue(stage.GetPrimAtPath("/World/Table/top"))
            self.assertEqual(bound_material_source(stage.GetPrimAtPath("/World/Room/floor")), ("slate", "/Material"))
            compose_scene(stage, scene_config=path, limits={"room": ["open_ceiling_room"]})
            self.assertEqual(settings(stage)["wall"], config["wall"]["default"])
            self.assertEqual(settings(stage)["lamps"], config["lamps"]["default"])

            config["room"]["exclude"] = ["open_*", "wide_*"]
            config["table"]["exclude"] = ["rectangular_worktable"]
            config["sky"]["include"] = ["night"]
            config["lamps"]["include"] = ["dual_rect_panels_*"]
            config["lamps"]["exclude"] = ["*_cool", "*_neutral"]
            config["wall"]["exclude"] = ["white_plastic", "warm_plaster"]
            path.write_text(yaml.safe_dump(config))
            wall = surface_options(path)["wall"]["choices"]
            self.assertFalse({"white_plastic", "warm_plaster"} & wall.keys())
            self.assertIn("neutral_white_plastic", wall)
            self.assertIn("cool_paint", wall)
            for seed in range(3):
                compose_scene(stage, scene_config=path, room="random", mode="random", seed=seed)
                self.assertEqual(settings(stage)["room"], "offset_window_room")
                self.assertEqual(settings(stage)["table"], "round_pedestal")
                self.assertEqual(settings(stage)["sky"], "night")
                self.assertEqual(settings(stage)["lamps"], "dual_rect_panels_warm")
            with self.assertRaisesRegex(ValueError, "incompatible table"):
                compose_scene(stage, scene_config=path, mode="random", table="rectangular_worktable")

    def test_lamp_names_match_asset_filenames(self):
        preset = load_scene_preset()
        fixtures = {p.stem: p for p in (ASSETS / "lighting/ceiling_lamp").glob("*.usda")}
        for room, light in preset.lighting.items():
            self.assertEqual(light["lamps"]["choices"], fixtures)
            stage = compose_scene(Usd.Stage.CreateInMemory(), limits={"room": [room]})
            self.assertEqual(settings(stage)["lamps"], "linear_strip_uplights_neutral")
            for axis in ("wall", "sky"):
                self.assertEqual(settings(stage)[axis], preset.defaults[axis])
            self.assertIn(str(fixtures[settings(stage)["lamps"]]), [layer.realPath for layer in stage.GetUsedLayers()])
        with self.assertRaisesRegex(ValueError, "incompatible lamps"):
            compose_scene(stage, mode="random", lamps="neutral", seed=0)
        with self.assertRaisesRegex(ValueError, "Unknown lamps"):
            compose_scene(stage, limits={"lamps": ["single_disk_neutral", "neutral"]})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scene.yaml"
            config = yaml.safe_load(DEFAULT_SCENE_CONFIG.read_text())
            config["lamps"]["default"] = "neutral"
            path.write_text(yaml.safe_dump(config))
            with self.assertRaisesRegex(ValueError, "default lamps 'neutral'"):
                load_scene_preset(path)

    def test_sky_and_lamp_seed_streams_are_independent(self):
        stage = Usd.Stage.CreateInMemory()
        episode = dict(mode="random", seed=37)
        compose_scene(stage, **episode)
        baseline = settings(stage)
        for axis, alternatives in (("room", tuple(choices()["room"])), ("sky", ("sunny", "night")),
                                   ("lamps", ("dual_rect_panels_warm", "single_disk_neutral"))):
            other = next(value for value in alternatives if value != baseline[axis])
            compose_scene(stage, **episode, **{axis: other})
            actual = settings(stage)
            self.assertEqual(actual[axis], other)
            for key in ("room", "sky", "lamps", "table", "finish", "floor", "wall"):
                if key != axis:
                    self.assertEqual(actual[key], baseline[key])

    def test_environment_constraints_and_light_override(self):
        limits = {"room": ["offset_window_room"], "table": ["rectangular_worktable"], "sky": ["sunny"],
                  "lamps": ["dual_rect_panels_neutral", "dual_rect_panels_warm", "dual_rect_panels_cool"]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lamp_override.usda"
            override = Usd.Stage.CreateNew(str(path))
            lamp = "/World/Lights/ceiling_panel_left"
            override.OverridePrim(lamp).CreateAttribute("inputs:intensity", Sdf.ValueTypeNames.Float).Set(888)
            override.GetRootLayer().Save()
            stage = Usd.Stage.CreateInMemory()
            compose_scene(stage, limits=limits, random_layer=path, mode="random", room="random", seed=7)
            self.assertEqual(settings(stage)["room"], "offset_window_room")
            self.assertEqual(settings(stage)["sky"], "sunny")
            self.assertEqual(settings(stage)["table"], "rectangular_worktable")
            self.assertEqual(settings(stage)["random_layer"], str(path))
            self.assertEqual(stage.GetAttributeAtPath(lamp + ".inputs:intensity").Get(), 888)
            self.assertEqual(settings(stage)["rect_lights"][lamp]["intensity"], 888)
            self.assertNotEqual(stage.GetAttributeAtPath("/World/Lights/ceiling_panel_right.inputs:intensity").Get(), 888)
            with self.assertRaises(ValueError):
                compose_scene(stage, limits=limits, mode="random", room="random", table="round_pedestal")
            compose_scene(stage, limits=limits, random_layer=path, mode="clean")
            self.assertNotIn("random_layer", settings(stage))
            self.assertEqual(stage.GetAttributeAtPath(lamp + ".inputs:intensity").Get(), 1040)
            compose_scene(stage, limits={"sky": ["brown_photostudio"]}, mode="clean")
            self.assertEqual(settings(stage)["room"], DEFAULT_ROOM)
            self.assertEqual(settings(stage)["sky"], "brown_photostudio")

    def test_room_selection(self):
        stage = Usd.Stage.CreateInMemory()
        self.assertEqual(set(choices()["room"]), {DEFAULT_ROOM, "offset_window_room", "open_ceiling_room"})
        for name, entry in choices()["room"].items():
            self.assertEqual(name, entry.parent.name)
            compose_scene(stage, limits={"room": [name]})
            self.assertEqual(settings(stage)["room"], name)
        for opts in [{"mode": "clean", "room": "offset_window_room"}, {"mode": "clean", "finish": "dark_timber"},
                     {"mode": "clean", "room": "random"},
                     {"room": "unknown_room"}, {"limits": {"room": ["unknown_room"]}}]:
            with self.assertRaises(ValueError):
                compose_scene(stage, **opts)
        compose_scene(stage, limits={"room": ["open_ceiling_room"], "sky": ["sunny"]})
        self.assertEqual(settings(stage)["sky"], "sunny")
        sampled = set()
        for seed in range(10):
            compose_scene(stage, mode="random", seed=seed)
            sampled.add(settings(stage)["room"])
        self.assertEqual(sampled, set(choices()["room"]))
        compose_scene(stage, limits={"room": ["offset_window_room"], "finish": ["ash"], "floor": ["concrete"]})
        self.assertEqual(settings(stage)["finish"], "ash")
        self.assertEqual(settings(stage)["floor"], "concrete")
