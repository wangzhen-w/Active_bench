"""Compose a room, its selected materials and lights, and optional USD layers."""

from pathlib import Path

from env.paths import ASSETS

from .config import DEFAULT_SCENE_CONFIG, load_config
from .layout import (
    MATERIAL_AXES, ROOM_STRUCTURE, ROOM_VARIANTS, load_scene_preset, room_entries, select_layout,
)


def _scene_lights(stage):
    from pxr import Gf, UsdGeom, UsdLux

    transforms = UsdGeom.XformCache()
    rectangles, disks, distant = {}, {}, {}
    for prim in stage.Traverse():
        if prim.IsA(UsdLux.RectLight):
            lamp = UsdLux.RectLight(prim)
        elif prim.IsA(UsdLux.DiskLight):
            lamp = UsdLux.DiskLight(prim)
        elif prim.IsA(UsdLux.DistantLight):
            lamp = UsdLux.DistantLight(prim)
        else:
            continue
        matrix = transforms.GetLocalToWorldTransform(prim)
        dx, dy, dz = matrix.TransformDir(-Gf.Vec3d.ZAxis()).GetNormalized()
        values = {"intensity": lamp.GetIntensityAttr().Get(), "exposure": lamp.GetExposureAttr().Get(),
                  "direction_x": dx, "direction_y": dy, "direction_z": dz}
        if lamp.GetEnableColorTemperatureAttr().Get():
            values["kelvin"] = lamp.GetColorTemperatureAttr().Get()
        if isinstance(lamp, UsdLux.DistantLight):
            values["angle_deg"] = lamp.GetAngleAttr().Get()
            values["specular"] = lamp.GetSpecularAttr().Get()
            distant[str(prim.GetPath())] = values
            continue
        x, y, z = matrix.ExtractTranslation()
        x_scale = matrix.TransformDir(Gf.Vec3d.XAxis()).GetLength()
        y_scale = matrix.TransformDir(Gf.Vec3d.YAxis()).GetLength()
        values.update(x_m=x, y_m=y, z_m=z)
        if isinstance(lamp, UsdLux.RectLight):
            values.update(width_m=lamp.GetWidthAttr().Get() * x_scale, height_m=lamp.GetHeightAttr().Get() * y_scale)
            rectangles[str(prim.GetPath())] = values
        else:
            radius = lamp.GetRadiusAttr().Get()
            values.update(radius_x_m=radius * x_scale, radius_y_m=radius * y_scale)
            disks[str(prim.GetPath())] = values
    return rectangles, disks, distant


def load_room(stage, room=None, *, layers=()):
    """Load the same default assembly as opening room.usda directly."""
    if room is None:
        room = load_config().room.default
    rooms = room_entries()
    if room not in rooms:
        raise ValueError(f"Unknown room {room!r}. Available rooms: {sorted(rooms)}.")
    return _load_room(stage, room, rooms[room], layers)


def _load_room(stage, room, entry, layers, *, structure_only=False):
    from pxr import Sdf, Usd, UsdGeom

    reference = Sdf.Reference(str(entry), ROOM_STRUCTURE) if structure_only else Sdf.Reference(str(entry))
    paths = [str(Path(path).resolve(strict=True)) for path in layers]
    for path in paths:
        if not Sdf.Layer.FindOrOpen(path):
            raise ValueError(f"Could not open USD layer {path}.")

    root = stage.GetRootLayer()
    root.subLayerPaths = paths
    with Usd.EditContext(stage, root):
        world = UsdGeom.Xform.Define(stage, "/World").GetPrim()
        world.GetReferences().SetReferences([reference])
        stage.SetDefaultPrim(world)
        UsdGeom.SetStageMetersPerUnit(stage, 1)
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        # Remove the previous episode's selections, including its generated material bindings.
        spec = root.GetPrimAtPath("/World")
        with Sdf.ChangeBlock():
            for name in (*ROOM_VARIANTS, "sceneAppearance"):
                if name in spec.variantSelections:
                    del spec.variantSelections[name]
            if "sceneAppearance" in spec.variantSets:
                del spec.variantSets["sceneAppearance"]
                spec.variantSetNameList.RemoveItemEdits("sceneAppearance")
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
    """Switch visual surfaces and their collision bindings together, including invisible proxies."""
    from pxr import Usd, UsdGeom, UsdShade

    world = stage.GetDefaultPrim()
    library = ASSETS / "material"
    overrides = {}
    for axis, reference in references.items():
        slot = world.GetPath().AppendPath(materials[axis]["slot"])
        material = UsdShade.Material.Get(stage, slot)
        original = next((spec for spec in material.GetPrim().GetPrimStack()
                         if Path(spec.layer.realPath).is_relative_to(library)), None)
        if original and original.layer.realPath == reference.assetPath and original.path == reference.primPath:
            continue
        overrides[slot] = axis
    if not overrides:
        return

    # Binding a fresh material prevents a solid finish from inheriting texture inputs.
    scope = UsdGeom.Scope.Define(stage, world.GetPath().AppendChild("SceneMaterials"))
    destinations = {}
    for axis in sorted(overrides.values()):
        material = UsdShade.Material.Define(stage, scope.GetPath().AppendChild(axis))
        material.GetPrim().GetReferences().SetReferences([references[axis]])
        destinations[axis] = material.GetPath()
    for prim in Usd.PrimRange(world):
        for role in ("material:binding", "material:binding:physics"):
            binding = prim.GetRelationship(role)
            targets = binding.GetTargets() if binding else []
            if len(targets) == 1 and targets[0] in overrides:
                binding.SetTargets([destinations[overrides[targets[0]]]])


def compose_scene(stage, scene=None, *, room=None, mode=None, seed=None,
                  table=None, finish=None, sky=None, lamps=None, floor=None, wall=None,
                  limits=None, random_layer=None, scene_config=DEFAULT_SCENE_CONFIG, layers=()):
    """Compose the room and layout, with optional weaker USD layers."""
    from pxr import Sdf, Usd

    preset = load_scene_preset(scene_config)
    requested = dict(table=table, finish=finish, sky=sky, lamps=lamps, floor=floor, wall=wall)
    room, selected, mode, seed = select_layout(room, mode, seed, requested, limits, preset=preset)
    references = _material_references(selected, preset.surfaces)
    sky_file, fixture = _light_presets(preset.lighting[room], selected)
    scene_layers = []
    override = None
    if mode == "random" and random_layer is not None:
        override = Path(random_layer).resolve(strict=True)
        scene_layers.append(override)
    if scene is not None:
        scene = Path(scene).resolve(strict=True)
        scene_layers.append(scene)
    # Load the structure so the room's default light references cannot contribute
    # extra geometry or lights beneath the selected episode's fixture.
    _load_room(stage, room, preset.assets["room"][room], [*scene_layers, *layers], structure_only=True)
    world = stage.GetDefaultPrim()
    with Usd.EditContext(stage, stage.GetRootLayer()):
        for axis in ROOM_VARIANTS:
            world.GetVariantSet(axis).SetVariantSelection(selected[axis])
        # Only asset references change; the room authors the fixed ceiling mount.
        look = world.GetVariantSets().AddVariantSet("sceneAppearance")
        look.AddVariant("selected")
        look.SetVariantSelection("selected")
        with look.GetVariantEditContext():
            rig = stage.OverridePrim("/World/Lights/CeilingMount/Fixture")
            rig.GetReferences().SetReferences([Sdf.Reference(str(fixture))])
            studio = stage.OverridePrim("/World/Lights/Studio")
            studio.GetReferences().SetReferences([Sdf.Reference(str(sky_file))])
            _apply_material_choices(stage, references, preset.surfaces)

    dome = stage.GetPrimAtPath("/World/Lights/Studio")
    hdr = dome.GetAttribute("inputs:texture:file").Get()
    rectangles, disks, distant = _scene_lights(stage)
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
    if distant:
        settings["distant_lights"] = distant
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
