"""Discover scene assets and select one reproducible layout for an episode."""

from fnmatch import fnmatchcase
from pathlib import Path
from typing import NamedTuple

from .fixtures import fitting_angle, measure_fixture
from env.seed_manager.seed import new_seed, sample_choice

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

# Asset locations in saved presets from before each material had its own folder.
_MOVED_MATERIALS = {
    "plaster#/CoolPaint": "cool_paint",
    "plaster#/WarmPlaster": "warm_plaster",
    "white_plastic#/NeutralWhite": "neutral_white_plastic",
    "white_plastic#/DimWhite": "dim_white_plastic",
}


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


def _surface_pool(catalog, surface, axis, config):
    excluded = surface.get("exclude", [])
    names = _matching_names(catalog, surface.get("include", ["*"]), axis, config, excluded)
    pool = {name: MaterialSource(catalog[name]) for name in names}
    # Named options belong to older presets. Preserve their explicit public labels.
    named = {}
    for label, target in surface.get("named", {}).items():
        folder, _, prim = _MOVED_MATERIALS.get(target, target).partition("#")
        if folder not in catalog:
            raise ValueError(f"{config}: {axis} option {label!r} references missing material {folder!r}.")
        source = MaterialSource(catalog[folder], prim)
        if (label in catalog and label != folder) or source in named.values() or (label in pool and pool[label] != source):
            raise ValueError(f"{config}: conflicting {axis} option {label!r} for {target}.")
        if not prim:
            pool.pop(folder, None)  # Sample an aliased finish only once.
        named[label] = source
    return pool | {label: source for label, source in named.items()
                   if not any(fnmatchcase(source.file.parent.name, pattern) for pattern in excluded)}


def _read_config(path):
    import yaml

    with Path(path).open() as stream:
        return yaml.safe_load(stream)


def _surfaces(surfaces, config):
    catalog = {p.parent.name: p for p in (ASSETS / "material").glob("*/material.usda") if p.is_file()}
    options = {}
    for axis in MATERIAL_AXES:
        surface = surfaces["tabletop" if axis == "finish" else axis]
        pool = _surface_pool(catalog, surface, axis, config)
        defaults = [surface["default"], *surface.get("room_defaults", {}).values()]
        for default in defaults:
            if default not in pool:
                raise ValueError(f"{config}: default {axis} {default!r} is missing from the pool.")
        options[axis] = {**surface, "choices": pool}
    return options


def _lighting(by_room, config):
    lighting = {room: {} for room in by_room}
    for axis, folder in (("sky", "environment_light"), ("lamps", "ceiling_lamp")):
        catalog = {p.stem: p for p in (ASSETS / "lighting" / folder).glob("*.usda") if p.is_file()}
        for room, rules in by_room.items():
            default, entries = rules[axis]["default"], rules[axis]["choices"]
            if isinstance(entries, list):
                names = _matching_names(catalog, entries, axis, config, rules[axis].get("exclude", []))
                entries = {key: key for key in names}
            elif axis == "lamps" and isinstance(entries, dict):
                # Older presets explicitly mapped local labels to filenames.
                default = entries.get(default, default)
                entries = {stem: stem for stem in entries.values()}
            if not isinstance(entries, dict) or default not in entries:
                raise ValueError(f"{config}: {room} default {axis} {default!r} must be one of {entries}.")
            missing = set(entries.values()) - catalog.keys()
            if missing:
                raise ValueError(f"{config}: unknown {axis} assets for {room}: {sorted(missing)}.")
            lighting[room][axis] = {"default": default,
                                    "choices": {key: catalog[asset] for key, asset in entries.items()}}
    return lighting


def _legacy_preset(settings, config):
    # Older --scene-config files kept defaults, binding paths and named light profiles together.
    surfaces = _surfaces(settings["surfaces"], config)
    if "lighting" not in settings:
        if config.resolve() == DEFAULT_SCENE_CONFIG.resolve():
            raise ValueError(f"{config} has no lighting defaults for legacy presets to inherit.")
        lighting = load_scene_preset().lighting
    else:
        old = settings["lighting"]
        by_room = {room: {axis: old[axis][names[axis]] for axis in LIGHT_AXES}
                   for room, names in old["rooms"].items()}
        lighting = _lighting(by_room, config)
    return ScenePreset({"room": DEFAULT_ROOM}, choices(), surfaces, lighting)


def _flat_sections(defaults, config):
    """Translate the older flat defaults and choices into component sections."""
    choices_path = config
    rules = defaults.get("choices", {})
    # Previous split presets used a defaults-only file beside choices.yml.
    if "choices" not in defaults and (config.suffix == ".yml" or "room_defaults" in defaults):
        sibling = config.with_name("choices.yml")
        if sibling.is_file():
            choices_path = sibling
            rules = _read_config(sibling)
        elif "room_defaults" in defaults:
            # Standalone flat presets inherited these public labels from the shipped choices.
            baseline = _read_config(DEFAULT_SCENE_CONFIG)
            rules = {name: {"exclude": baseline[name].get("exclude", [])} for name in SURFACE_BINDINGS}
            rules["floor"]["named"] = {"parquet": "wood_strip_flooring"}
            rules["wall"]["named"] = {"cool_paint": "cool_paint", "warm_plaster": "warm_plaster",
                                     "neutral_white": "neutral_white_plastic"}
    if not isinstance(rules, dict):
        raise ValueError(f"{choices_path}: expected a mapping of candidate rules.")
    sections = {}
    for axis in COMPONENTS:
        if axis in SURFACE_BINDINGS:
            filters = {"exclude": rules.get("exclude_materials", []), **rules.get(axis, {})}
        else:
            filters = {"include": rules.get(axis, ["*"])}
        sections[axis] = {**filters, "default": defaults[axis]}
    return sections, choices_path


def _migrate_material_section(section, axis, config):
    """Read an older component preset against the relocated material packages."""
    section = section.copy()
    old = section.pop("submaterials")
    if not isinstance(old, list) or not all(isinstance(ref, str) and ref in _MOVED_MATERIALS for ref in old):
        raise ValueError(f"{config}: {axis} materials must be standalone packages under assets/material.")
    section["default"] = _MOVED_MATERIALS.get(section["default"], section["default"])
    for field in ("include", "exclude"):
        patterns = section.get(field)
        if isinstance(patterns, list) and all(isinstance(p, str) for p in patterns):
            expanded = [_MOVED_MATERIALS.get(p, p) for p in patterns]
            for ref in old:
                if any(fnmatchcase(ref, p) or (field == "exclude" and fnmatchcase(ref.split("#")[0], p))
                       for p in patterns):
                    expanded.append(_MOVED_MATERIALS[ref])
            section[field] = list(dict.fromkeys(expanded))
    return section


def load_scene_preset(config=DEFAULT_SCENE_CONFIG):
    """Resolve each component's default and candidate rules against installed assets."""
    if isinstance(config, ScenePreset):
        return config
    config = Path(config)
    settings = _read_config(config)
    if not isinstance(settings, dict):
        raise ValueError(f"{config}: expected a scene configuration mapping.")
    if "surfaces" in settings:
        return _legacy_preset(settings, config)
    if all(isinstance(settings.get(axis), str) for axis in COMPONENTS):
        sections, choices_path = _flat_sections(settings, config)
        overrides = settings.get("room_defaults", {})
    else:
        sections, choices_path, overrides = settings, config, {}
        if extra := sections.keys() - set(COMPONENTS):
            raise ValueError(f"{config}: unknown scene components {sorted(extra)}.")
        for axis in COMPONENTS:
            section = sections.get(axis)
            if not isinstance(section, dict) or not isinstance(section.get("default"), str) or not section["default"]:
                raise ValueError(f"{config}: {axis} must contain a default asset name.")
            allowed = {"default", "include", "exclude"}
            if axis in SURFACE_BINDINGS and "submaterials" in section:
                section = sections[axis] = _migrate_material_section(section, axis, config)
            if extra := section.keys() - allowed:
                raise ValueError(f"{config}: unknown fields for {axis}: {sorted(extra)}.")
    defaults = {axis: sections[axis]["default"] for axis in COMPONENTS}
    if overrides:
        defaults["room_defaults"] = overrides
    installed = choices()
    allowed = {}
    for axis in ("room", "table"):
        rule = sections[axis]
        allowed[axis] = _matching_names(installed[axis], rule.get("include", ["*"]), axis, choices_path,
                                        rule.get("exclude", []))
    rooms = {name: installed["room"][name] for name in allowed["room"]}
    assets = {"room": rooms, "table": allowed["table"]}
    if defaults["room"] not in rooms:
        raise ValueError(f"{config}: default room {defaults['room']!r} is unavailable in {choices_path}.")
    for room in rooms:
        name = overrides.get(room, {}).get("table", defaults["table"])
        if name not in assets["table"]:
            raise ValueError(f"{config}: default table {name!r} for {room} is unavailable in {choices_path}.")
    surfaces = {
        name: {**sections[name], "bindings": bindings,
               "room_defaults": {room: values[name] for room, values in overrides.items() if room in rooms and name in values}}
        for name, bindings in SURFACE_BINDINGS.items()
    }
    by_room = {}
    for room in rooms:
        room_defaults = defaults | overrides.get(room, {})
        by_room[room] = {}
        for axis in LIGHT_AXES:
            entries = sections[axis].get("include", ["*"])
            if isinstance(entries, dict) and choices_path != config:
                if room not in entries:
                    raise ValueError(f"{choices_path}: missing {axis} choices for {room}.")
                entries = entries[room]
            elif not isinstance(entries, list):
                raise ValueError(f"{choices_path}: expected a list of asset names or glob patterns for {axis}.")
            by_room[room][axis] = {"default": room_defaults[axis], "choices": entries,
                                   "exclude": sections[axis].get("exclude", [])}
    return ScenePreset(defaults, assets, _surfaces(surfaces, choices_path), _lighting(by_room, choices_path))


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


def _room_options(entry, limits, pins, mode, seed, preset, fixtures):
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
            room_defaults = preset.defaults.get("room_defaults", {}).get(entry.parent.name, {})
            default = room_defaults.get(axis, preset.defaults.get(axis, variant.GetVariantSelection()))
        elif axis in LIGHT_AXES:
            if entry.parent.name not in preset.lighting:
                raise ValueError(f"No lighting profile for {entry.parent.name}.")
            spec = preset.lighting[entry.parent.name][axis]
            available = sorted(spec["choices"])
            if axis == "lamps":
                span = room_root.GetAttribute("activeBench:ceilingSpan").Get()
                if not span:
                    raise ValueError(f"{entry} must declare its ceiling mounting area.")
                available = []
                for name, path in spec["choices"].items():
                    if path not in fixtures:
                        fixtures[path] = measure_fixture(path)
                    if fitting_angle(fixtures[path], span) is not None:
                        available.append(name)
                available.sort()
                if not available:
                    raise ValueError(f"No configured ceiling fixture fits in {entry.parent.name}.")
            default = spec["default"]
        else:
            spec = preset.surfaces[axis]
            paths = (room_root.GetPath().AppendPath(binding["slot"]) for binding in spec["bindings"])
            available = sorted(spec["choices"]) if any(UsdShade.Material.Get(room_stage, p) for p in paths) else []
            default = spec.get("room_defaults", {}).get(entry.parent.name, spec["default"])
        if not available and axis not in limits and axis not in pins:
            continue
        allowed = limits.get(axis, available)
        if axis == "lamps" and axis in limits:
            allowed = dict.fromkeys(allowed)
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
    fixtures = {}
    for room in sorted(allowed, key=lambda name: name != preset.defaults["room"]):
        try:
            selected = _room_options(rooms[room], limits, pins, mode, seed, preset, fixtures)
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
