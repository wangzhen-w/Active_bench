"""Select room/appearance settings and compose them into the USD scene."""

from fnmatch import fnmatchcase
from pathlib import Path
from typing import NamedTuple

from env.seed_manager import new_seed, sample_choice

ASSETS = Path(__file__).resolve().parents[2] / "assets"
DEFAULT_ROOM = "wide_window_room"
ROOM_STRUCTURE = "/RoomStructure"
ROOM_VARIANTS = ("table",)
LIGHT_AXES = ("sky", "lamps")
MATERIAL_AXES = ("finish", "floor", "wall")
AXES = (*ROOM_VARIANTS, *LIGHT_AXES, *MATERIAL_AXES)
DEFAULT_SCENE_CONFIG = ASSETS.parent / "env_cfg" / "scene" / "default.yaml"

# Where each surface is bound in the room models. Open-ceiling walls share a slot with window frames.
SURFACE_BINDINGS = {
    "tabletop": [{"slot": "Table/Looks/table_finish"}],
    "floor": [{"slot": "Room/Looks/studio_floor"}, {"slot": "Room/Looks/ParquetFloor"}],
    "wall": [{"slot": "Room/Looks/studio_plaster"}, {"slot": "Room/ArchitecturalDetails/Looks/Plaster"},
             {"slot": "Room/Looks/WhitePlastic", "mesh": "Towel_Room01_wall_*"}],
}
COMPONENTS = ("room", "table", *SURFACE_BINDINGS, *LIGHT_AXES)


class ScenePreset(NamedTuple):
    defaults: dict
    assets: dict
    surfaces: dict
    lighting: dict

    @property
    def lamp_names(self):
        return {name for profile in self.lighting.values() for name in profile["lamps"]["choices"]}


class MaterialSource(NamedTuple):
    file: Path
    prim: str = ""


def _matching_names(catalog, patterns, axis, config, exclude):
    if not isinstance(patterns, list) or not all(isinstance(p, str) and p for p in patterns):
        raise ValueError(f"{config}: expected a list of asset names or glob patterns for {axis}.")
    names = set()
    for pattern in patterns:
        matches = [name for name in catalog if fnmatchcase(name, pattern)]
        if not matches and not any(c in pattern for c in "*?["):
            raise ValueError(f"{config}: no installed {axis} asset matches {pattern!r}.")
        names.update(matches)
    if not isinstance(exclude, list) or not all(isinstance(p, str) and p for p in exclude):
        raise ValueError(f"{config}: expected a list of names or patterns for {axis}.exclude.")
    return sorted(name for name in names if not any(fnmatchcase(name, p) for p in exclude))


def _read_config(path):
    import yaml

    with Path(path).open() as stream:
        return yaml.safe_load(stream)


def _surfaces(surfaces, config):
    catalog = {p.parent.name: p for p in (ASSETS / "material").glob("*/material.usda") if p.is_file()}
    options = {}
    for axis in MATERIAL_AXES:
        surface = surfaces["tabletop" if axis == "finish" else axis]
        names = _matching_names(catalog, surface.get("include", ["*"]), axis, config, surface.get("exclude", []))
        pool = {name: MaterialSource(catalog[name]) for name in names}
        default = surface["default"]
        if default not in pool:
            raise ValueError(f"{config}: default {axis} {default!r} is missing from the pool.")
        options[axis] = {**surface, "choices": pool}
    return options


def _lighting(sections, rooms, config):
    profiles = {}
    for axis, folder in (("sky", "environment_light"), ("lamps", "ceiling_lamp")):
        catalog = {p.stem: p for p in (ASSETS / "lighting" / folder).glob("*.usda") if p.is_file()}
        section = sections[axis]
        names = _matching_names(catalog, section.get("include", ["*"]), axis, config, section.get("exclude", []))
        default = section["default"]
        if default not in names:
            raise ValueError(f"{config}: default {axis} {default!r} is missing from the pool.")
        profiles[axis] = {"default": default, "choices": {name: catalog[name] for name in names}}
    return {room: {axis: {"default": profile["default"], "choices": profile["choices"].copy()}
                   for axis, profile in profiles.items()} for room in rooms}


def load_scene_preset(config=DEFAULT_SCENE_CONFIG):
    """Read component sections with default/include/exclude rules, as in default.yaml."""
    if isinstance(config, ScenePreset):
        return config
    config = Path(config)
    sections = _read_config(config)
    if not isinstance(sections, dict):
        raise ValueError(f"{config}: expected a scene configuration mapping.")
    if extra := sections.keys() - set(COMPONENTS):
        raise ValueError(f"{config}: unknown scene components {sorted(extra)}.")
    for axis in COMPONENTS:
        section = sections.get(axis)
        if not isinstance(section, dict) or not isinstance(section.get("default"), str) or not section["default"]:
            raise ValueError(f"{config}: {axis} must contain a default asset name.")
        if extra := section.keys() - {"default", "include", "exclude"}:
            raise ValueError(f"{config}: unknown fields for {axis}: {sorted(extra)}.")
    defaults = {axis: sections[axis]["default"] for axis in COMPONENTS}
    installed = choices()
    allowed = {}
    for axis in ("room", "table"):
        rule = sections[axis]
        allowed[axis] = _matching_names(installed[axis], rule.get("include", ["*"]), axis, config,
                                        rule.get("exclude", []))
    rooms = {name: installed["room"][name] for name in allowed["room"]}
    assets = {"room": rooms, "table": allowed["table"]}
    if defaults["room"] not in rooms:
        raise ValueError(f"{config}: default room {defaults['room']!r} is unavailable.")
    if defaults["table"] not in assets["table"]:
        raise ValueError(f"{config}: default table {defaults['table']!r} is unavailable.")
    surfaces = {
        name: {**sections[name], "bindings": bindings}
        for name, bindings in SURFACE_BINDINGS.items()
    }
    return ScenePreset(defaults, assets, _surfaces(surfaces, config), _lighting(sections, rooms, config))


def scene_options(config=DEFAULT_SCENE_CONFIG):
    preset = load_scene_preset(config)
    return preset.surfaces, preset.lighting


def surface_options(config=DEFAULT_SCENE_CONFIG):
    return load_scene_preset(config).surfaces


def room_entries():
    return {p.parent.name: p for p in sorted((ASSETS / "room").glob("*/room.usda"))}


def choices():
    return {
        "room": room_entries(),
        "table": sorted(p.stem for p in (ASSETS / "table").iterdir() if p.suffix in (".usd", ".usda", ".usdc")),
    }


def _environment_limits(limits, rooms):
    if limits is None:
        return {}
    if not isinstance(limits, dict):
        raise ValueError("Environment limits must be a dictionary.")
    for axis, names in limits.items():
        if axis not in ("room", *AXES) or not isinstance(names, list) or not names:
            raise ValueError(f"Expected a nonempty list for a supported environment axis, got {axis!r}.")
        if not all(isinstance(name, str) and name for name in names):
            raise ValueError(f"{axis} entries must be asset names.")
    unknown = set(limits.get("room", [])) - rooms.keys()
    if unknown:
        raise ValueError(f"Unknown rooms {sorted(unknown)}.")
    return limits


def _room_options(entry, limits, pins, mode, seed, preset):
    from pxr import Usd, UsdShade

    room_stage = Usd.Stage.OpenMasked(str(entry), Usd.StagePopulationMask([ROOM_STRUCTURE]), Usd.Stage.LoadNone)
    room_root = room_stage.GetPrimAtPath(ROOM_STRUCTURE)
    if not room_root:
        raise ValueError(f"{entry} must define {ROOM_STRUCTURE}.")
    selected = {}
    for axis in AXES:
        if axis in ROOM_VARIANTS:
            variant = room_root.GetVariantSet(axis)
            available = sorted(set(variant.GetVariantNames()).intersection(preset.assets["table"]))
            if not available:
                raise ValueError(f"{entry} has no allowed {axis} variant.")
            default = preset.defaults[axis]
        elif axis in LIGHT_AXES:
            if entry.parent.name not in preset.lighting:
                raise ValueError(f"No lighting profile for {entry.parent.name}.")
            spec = preset.lighting[entry.parent.name][axis]
            available = sorted(spec["choices"])
            default = spec["default"]
        else:
            spec = preset.surfaces[axis]
            paths = (room_root.GetPath().AppendPath(binding["slot"]) for binding in spec["bindings"])
            available = sorted(spec["choices"]) if any(UsdShade.Material.Get(room_stage, p) for p in paths) else []
            default = spec["default"]
        if not available and axis not in limits and axis not in pins:
            continue
        allowed = limits.get(axis, available)
        requested = pins.get(axis)
        options = [name for name in allowed if name in available]
        if requested is not None:
            options = [name for name in options if name == requested]
        if not options:
            raise ValueError(f"{entry.parent.name}: incompatible {axis} selection "
                             f"{requested or limits.get(axis)!r}. Room offers {available}.")
        if mode == "random":
            selected[axis] = sample_choice(seed, axis, options)
        else:
            selected[axis] = default if default in options else options[0]
    return selected


def _choose_room(rooms, requested, limits, pins, mode, seed, preset):
    allowed = limits.get("room", list(rooms))
    if requested not in (None, "random"):
        if requested not in allowed:
            raise ValueError(f"Room {requested!r} is unavailable. Allowed rooms: {allowed}.")
        if mode != "clean":
            allowed = [requested]
    candidates = {}
    errors = []
    for room in sorted(allowed, key=lambda name: name != preset.defaults["room"]):
        try:
            selected = _room_options(rooms[room], limits, pins, mode, seed, preset)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if requested != "random":
            if mode == "clean" and requested not in (None, room):
                raise ValueError(f"The clean room is {room}.")
            return room, selected
        candidates[room] = selected
    if not candidates:
        raise ValueError("No compatible room. " + " ".join(errors))
    room = sample_choice(seed, "room", candidates)
    return room, candidates[room]


def select_layout(room, mode, seed, requested, limits, surfaces=None, lighting=None, *, preset=None):
    """Resolve compatible room presets and surface selections without modifying a stage."""
    pins = {key: value for key, value in requested.items() if value is not None}
    if mode is None:
        mode = "random" if room == "random" else "clean"
    if mode not in ("clean", "random"):
        raise ValueError(f"Unknown environment mode {mode!r}.")
    if mode == "clean" and (pins or room == "random"):
        raise ValueError("Clean mode uses the fixed environment baseline within the supplied limits.")
    if mode == "random" and seed is None:
        seed = new_seed()
    if mode == "random" and room is None:
        room = "random"

    if preset is None:
        preset = load_scene_preset()
        if surfaces is not None:
            preset = preset._replace(surfaces=surfaces)
        if lighting is not None:
            preset = preset._replace(lighting=lighting)
    rooms = preset.assets["room"]
    limits = _environment_limits(limits, rooms)
    if "lamps" in limits:
        unknown = set(limits["lamps"]) - preset.lamp_names
        if unknown:
            raise ValueError(f"Unknown lamps {sorted(unknown)}. Available fixture names: {sorted(preset.lamp_names)}.")
    room, selected = _choose_room(rooms, room, limits, pins, mode, seed, preset)
    return room, selected, mode, seed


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


def _load_room(stage, room, layers, *, structure_only=False):
    from pxr import Sdf, Usd, UsdGeom

    rooms = room_entries()
    if room not in rooms:
        raise ValueError(f"Unknown room {room!r}. Available rooms: {sorted(rooms)}.")
    entry = str(rooms[room])
    reference = Sdf.Reference(entry, ROOM_STRUCTURE) if structure_only else Sdf.Reference(entry)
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
    _load_room(stage, room, [*scene_layers, *layers], structure_only=True)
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
