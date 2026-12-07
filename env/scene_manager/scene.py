"""Compose a static USD room from its geometry, materials and lighting."""

from fnmatch import fnmatchcase
from pathlib import Path

from .fixtures import mounting_transform
from .layout_manager import (
    ASSETS, AXES, DEFAULT_ROOM, DEFAULT_SCENE_CONFIG, MATERIAL_AXES, ROOM_STRUCTURE, ROOM_VARIANTS,
    choices, load_scene_preset, room_entries, select_layout,
)


def _ceiling_lights(stage):
    from pxr import Gf, UsdGeom, UsdLux

    transforms = UsdGeom.XformCache()
    rectangles, disks = {}, {}
    for prim in stage.Traverse():
        if prim.IsA(UsdLux.RectLight):
            lamp = UsdLux.RectLight(prim)
        elif prim.IsA(UsdLux.DiskLight):
            lamp = UsdLux.DiskLight(prim)
        else:
            continue
        matrix = transforms.GetLocalToWorldTransform(prim)
        x, y, z = matrix.ExtractTranslation()
        x_scale = matrix.TransformDir(Gf.Vec3d.XAxis()).GetLength()
        y_scale = matrix.TransformDir(Gf.Vec3d.YAxis()).GetLength()
        values = {"intensity": lamp.GetIntensityAttr().Get(), "x_m": x, "y_m": y, "z_m": z}
        if lamp.GetEnableColorTemperatureAttr().Get():
            values["kelvin"] = lamp.GetColorTemperatureAttr().Get()
        if isinstance(lamp, UsdLux.RectLight):
            values.update(width_m=lamp.GetWidthAttr().Get() * x_scale, height_m=lamp.GetHeightAttr().Get() * y_scale)
            rectangles[str(prim.GetPath())] = values
        else:
            radius = lamp.GetRadiusAttr().Get()
            values.update(radius_x_m=radius * x_scale, radius_y_m=radius * y_scale)
            disks[str(prim.GetPath())] = values
    return rectangles, disks


def load_room(stage, room=DEFAULT_ROOM, *, layers=()):
    """Load the same default assembly as opening room.usda directly."""
    return _load_room(stage, room, layers)


def _load_room(stage, room, layers, fixture=None, *, separate_fixture=False):
    from pxr import Sdf, Usd, UsdGeom

    rooms = room_entries()
    if room not in rooms:
        raise ValueError(f"Unknown room {room!r}. Available rooms: {sorted(rooms)}.")
    entry = str(rooms[room])
    references = [Sdf.Reference(entry)]
    if fixture is not None:
        references = [Sdf.Reference(entry, ROOM_STRUCTURE)]
        if not separate_fixture:
            references.append(Sdf.Reference(str(fixture)))
    paths = [str(Path(path).resolve(strict=True)) for path in layers]
    for path in paths:
        if not Sdf.Layer.FindOrOpen(path):
            raise ValueError(f"Could not open USD layer {path}.")

    root = stage.GetRootLayer()
    root.subLayerPaths = paths
    with Usd.EditContext(stage, root):
        world = UsdGeom.Xform.Define(stage, "/World").GetPrim()
        world.GetReferences().SetReferences(references)
        stage.SetDefaultPrim(world)
        UsdGeom.SetStageMetersPerUnit(stage, 1)
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        # Remove the previous episode's selections, including its generated material bindings.
        spec = root.GetPrimAtPath("/World")
        with Sdf.ChangeBlock():
            for name in (*AXES, "sceneMaterials", "sceneAppearance"):
                if name in spec.variantSelections:
                    del spec.variantSelections[name]
            for name in ("sceneMaterials", "sceneAppearance"):
                if name in spec.variantSets:
                    del spec.variantSets[name]
                    spec.variantSetNameList.RemoveItemEdits(name)
            if "episodeEnvironment" in spec.variantSets:
                spec.BlockVariantSelection("episodeEnvironment")
        world.ClearCustomDataByKey("activeBench:environment")
        world.SetCustomDataByKey("activeBench:room", room)
    return stage


def _material_references(selected, materials):
    from pxr import Sdf

    references = {}
    for axis in MATERIAL_AXES:
        if axis not in selected:
            continue
        choice = selected[axis]
        file, prim = materials[axis]["choices"][choice]
        source = Sdf.Layer.FindOrOpen(str(file))
        if not source:
            raise ValueError(f"Cannot open {axis} material {choice!r} at {file}.")
        target = Sdf.Path(prim or "/" + source.defaultPrim)
        spec = source.GetPrimAtPath(target)
        if not spec or spec.typeName != "Material":
            raise ValueError(f"{axis} material {choice!r} must reference a Material prim in {file}, got {target}.")
        references[axis] = Sdf.Reference(str(file), target)
    return references


def _light_presets(profiles, selected):
    """Check the chosen assets before replacing lights on a reused stage."""
    from pxr import Sdf, Usd, UsdLux

    sky = profiles["sky"]["choices"][selected["sky"]]
    fixture = profiles["lamps"]["choices"][selected["lamps"]]
    sky_stage = Usd.Stage.Open(str(sky))
    dome = UsdLux.DomeLight(sky_stage.GetDefaultPrim())
    texture = dome.GetTextureFileAttr().Get() if dome else None
    if not texture or not texture.resolvedPath:
        raise ValueError(f"{sky} must define a default DomeLight with a resolvable HDR texture.")
    rig = Sdf.Layer.FindOrOpen(str(fixture))
    if not rig or not rig.defaultPrim or not rig.GetPrimAtPath("/" + rig.defaultPrim):
        raise ValueError(f"{fixture} must provide a default fixture prim.")
    return sky, fixture


def _apply_material_choices(stage, references, materials):
    """Bind only visual surfaces that differ from the loaded models' defaults."""
    from pxr import Usd, UsdGeom, UsdShade

    world = stage.GetDefaultPrim()
    library = ASSETS / "material"
    overrides = {}
    for axis, reference in references.items():
        for rule in materials[axis]["bindings"]:
            slot = world.GetPath().AppendPath(rule["slot"])
            material = UsdShade.Material.Get(stage, slot)
            if not material:
                continue
            original = next((spec for spec in material.GetPrim().GetPrimStack()
                             if Path(spec.layer.realPath).is_relative_to(library)), None)
            if original and original.layer.realPath == reference.assetPath and original.path == reference.primPath:
                continue
            overrides[slot] = (axis, rule.get("mesh", "*"))
    if not overrides:
        return

    # Binding a fresh material prevents a solid finish from inheriting texture inputs.
    scope = UsdGeom.Scope.Define(stage, world.GetPath().AppendChild("SceneMaterials"))
    destinations = {}
    for axis in sorted({axis for axis, _ in overrides.values()}):
        material = UsdShade.Material.Define(stage, scope.GetPath().AppendChild(axis))
        material.GetPrim().GetReferences().SetReferences([references[axis]])
        destinations[axis] = material.GetPath()
    for prim in Usd.PrimRange(world):
        binding = prim.GetRelationship("material:binding")
        targets = binding.GetTargets() if binding else []
        if len(targets) == 1 and targets[0] in overrides:
            axis, pattern = overrides[targets[0]]
            if fnmatchcase(prim.GetName(), pattern):
                binding.SetTargets([destinations[axis]])


def compose_scene(stage, scene=None, *, room=None, mode=None, seed=None,
                  table=None, finish=None, sky=None, lamps=None, floor=None, wall=None,
                  limits=None, random_layer=None, scene_config=DEFAULT_SCENE_CONFIG, layers=()):
    """Compose the room and layout, with optional weaker USD layers."""
    from pxr import Usd, UsdGeom

    preset = load_scene_preset(scene_config)
    requested = dict(table=table, finish=finish, sky=sky, lamps=lamps, floor=floor, wall=wall)
    room, selected, mode, seed = select_layout(room, mode, seed, requested, limits, preset=preset)
    references = _material_references(selected, preset.surfaces)
    sky_file, fixture = _light_presets(preset.lighting[room], selected)
    source = Usd.Stage.OpenMasked(str(preset.assets["room"][room]), Usd.StagePopulationMask([ROOM_STRUCTURE]))
    mount = mounting_transform(source.GetPrimAtPath(ROOM_STRUCTURE), fixture)
    scene_layers = []
    override = None
    if mode == "random" and random_layer is not None:
        override = Path(random_layer).resolve(strict=True)
        scene_layers.append(override)
    if scene is not None:
        scene = Path(scene).resolve(strict=True)
        scene_layers.append(scene)
    _load_room(stage, room, [*scene_layers, *layers], fixture, separate_fixture=mount is not None)
    world = stage.GetDefaultPrim()
    with Usd.EditContext(stage, stage.GetRootLayer()):
        for axis in ROOM_VARIANTS:
            world.GetVariantSet(axis).SetVariantSelection(selected[axis])
        # A single removable block holds the episode's sky reference and surface overrides.
        look = world.GetVariantSets().AddVariantSet("sceneAppearance")
        look.AddVariant("selected")
        look.SetVariantSelection("selected")
        with look.GetVariantEditContext():
            if mount is not None:
                rig = UsdGeom.Xform.Define(stage, "/World/Lights/CeilingFixture")
                rig.GetPrim().GetReferences().AddReference(str(fixture))
                rig.AddTransformOp().Set(mount)
            studio = stage.OverridePrim("/World/Lights/Studio")
            studio.GetReferences().AddReference(str(sky_file))
            _apply_material_choices(stage, references, preset.surfaces)

    dome = stage.GetPrimAtPath("/World/Lights/Studio")
    hdr = dome.GetAttribute("inputs:texture:file").Get()
    rectangles, disks = _ceiling_lights(stage)
    settings = {"mode": mode, "room": room, **selected,
                "hdri": Path(hdr.resolvedPath).name, "dome_intensity": dome.GetAttribute("inputs:intensity").Get(),
                "dome_exposure": dome.GetAttribute("inputs:exposure").Get(),
                "rect_lights": rectangles,
                "materials": {"table": selected["finish"], "floor": selected.get("floor", "original"),
                              "wall": selected.get("wall", "original")}}
    if scene is not None:
        settings["scene"] = scene.stem
    if disks:
        settings["disk_lights"] = disks
    weather = dome.GetAttribute("activeBench:weather").Get()
    if weather:
        settings["weather"] = weather
    if mode == "random":
        settings["seed"] = seed
    if override is not None:
        settings["random_layer"] = str(override)
    with Usd.EditContext(stage, stage.GetRootLayer()):
        world.SetCustomDataByKey("activeBench:environment", settings)
    return stage
