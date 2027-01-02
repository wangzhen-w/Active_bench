"""Collect installed assets and choose a compatible layout without modifying the stage."""

from fnmatch import fnmatchcase
from pathlib import Path
from typing import NamedTuple

from env.paths import ASSETS
from env.seed import new_seed, sample_choice

from .config import DEFAULT_SCENE_CONFIG, AssetSelection, load_config

ROOM_STRUCTURE = "/RoomStructure"
ROOM_VARIANTS = ("table",)
LIGHT_AXES = ("sky", "lamps")
MATERIAL_AXES = ("finish", "floor", "wall")
AXES = (*ROOM_VARIANTS, *LIGHT_AXES, *MATERIAL_AXES)

SURFACE_SLOTS = {
    "tabletop": "Table/Looks/table_finish",
    "floor": "Room/Looks/studio_floor",
    "wall": "Room/Looks/studio_plaster",
}


class ScenePreset(NamedTuple):
    defaults: dict
    assets: dict
    surfaces: dict
    lighting: dict
    task_only: dict

    @property
    def lamp_names(self):
        return {name for profile in self.lighting.values() for name in profile["lamps"]["choices"]}


class MaterialSource(NamedTuple):
    file: Path
    prim: str = ""


def _matching_names(catalog, rule: AssetSelection, axis, config):
    names = set()
    for pattern in rule.include:
        matches = [name for name in catalog if fnmatchcase(name, pattern)]
        if not matches and not any(c in pattern for c in "*?["):
            raise ValueError(f"{config}: no installed {axis} asset matches {pattern!r}.")
        names.update(matches)
    selected = sorted(name for name in names if not any(fnmatchcase(name, p) for p in rule.exclude))
    if rule.default not in selected:
        raise ValueError(f"{config}: default {axis} {rule.default!r} is missing from the pool.")
    return selected


def _surfaces(sections, config):
    catalog = {p.parent.name: p for p in (ASSETS / "material").glob("*/material.usda") if p.is_file()}
    options = {}
    for axis in MATERIAL_AXES:
        key = "tabletop" if axis == "finish" else axis
        rule = sections[key]
        names = _matching_names(catalog, rule, key, config)
        for room, palette in rule.by_room.items():
            if not isinstance(palette, list) or not palette or not set(palette) <= set(names):
                raise ValueError(f"{config}: invalid {key} palette for {room}: {palette}. Allowed: {names}")
        options[axis] = {
            **vars(rule),
            "slot": SURFACE_SLOTS[key],
            "choices": {name: MaterialSource(catalog[name]) for name in names},
        }
    return options


def _lighting(sections, rooms, config):
    """The same weather selects a different outdoor view for each architecture."""
    lighting = ASSETS / "lighting"
    skies = lighting / "environment_light"

    def catalog(folder):
        return {p.stem: p for p in folder.glob("*.usda") if p.is_file()}

    def selection(axis, files):
        rule = sections[axis]
        names = _matching_names(files, rule, axis, config)
        return {"default": rule.default, "choices": {name: files[name] for name in names}}

    shared = catalog(skies)
    fixtures = catalog(lighting / "ceiling_lamp")
    lamps = selection("lamps", fixtures)
    return {room: {"sky": selection("sky", shared | catalog(skies / room)),
                   "lamps": lamps} for room in rooms}


def load_scene_preset(config=DEFAULT_SCENE_CONFIG):
    """Resolve the configured selections against the installed assets."""
    if isinstance(config, ScenePreset):
        return config
    sections = vars(load_config(config))
    defaults = {axis: rule.default for axis, rule in sections.items()}
    installed = choices()
    room_names = _matching_names(installed["room"], sections["room"], "room", config)
    rooms = {name: installed["room"][name] for name in room_names}
    tables = _matching_names(installed["table"], sections["table"], "table", config)
    assets = {"room": rooms, "table": tables}
    lighting = _lighting(sections, rooms, config)
    task_only = {}
    lamps = {name for profile in lighting.values() for name in profile["lamps"]["choices"]}
    surfaces = _surfaces(sections, config)
    pools = {"room": rooms, "table": tables, "lamps": lamps}
    pools.update({axis: spec["choices"] for axis, spec in surfaces.items()})
    for axis, names in pools.items():
        rule = sections["tabletop" if axis == "finish" else axis]
        restricted = rule.task_only
        if not isinstance(restricted, list) or not set(restricted) <= set(names) or rule.default in restricted:
            raise ValueError(f"{config}: invalid {axis}.task_only {restricted!r}. "
                             "Use available assets and keep the default unrestricted.")
        task_only[axis] = restricted
    return ScenePreset(defaults, assets, surfaces, lighting, task_only)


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
    # A dedicated room can have a different default support. Honour its authored
    # selection when opening the room alone, while allowing explicit variants.
    if entry.parent.name in preset.task_only["room"] and "table" not in limits and "table" not in pins:
        limits = {**limits, "table": [room_root.GetVariantSet("table").GetVariantSelection()]}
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
            path = room_root.GetPath().AppendPath(spec["slot"])
            if not UsdShade.Material.Get(room_stage, path):
                raise ValueError(f"{entry} is missing the {axis} material at {path}.")
            palette = spec["by_room"].get(entry.parent.name)
            available = palette or sorted(spec["choices"])
            default = palette[0] if palette else spec["default"]
        if axis in preset.task_only and axis not in limits and axis not in pins:
            available = [name for name in available if name not in preset.task_only[axis]]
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
        if mode != "clean" or requested in preset.task_only["room"]:
            allowed = [requested]
    elif "room" not in limits:
        allowed = [name for name in allowed if name not in preset.task_only["room"]]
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
