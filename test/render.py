"""Preview a room, light or material during scene development."""

import argparse
import json
import math
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml

from env.scene_manager.layout_manager import AXES, DEFAULT_ROOM, DEFAULT_SCENE_CONFIG, LIGHT_AXES, choices, load_scene_preset
from env.scene_manager.scene import compose_scene


def preview_options(mode, room, seed, pins, default_room=DEFAULT_ROOM):
    if mode is None:
        if room == "random":
            mode = "random"
        elif pins or room not in (None, default_room):
            mode = "preview"
        else:
            mode = "clean"
    if room == "random" and mode != "random":
        raise ValueError("--room random requires random mode.")
    if mode == "clean" and (pins or room not in (None, default_room)):
        raise ValueError("Use --mode preview to override the clean baseline.")
    if mode == "preview":
        selections = {**pins, **({"room": room} if room else {})}
        return mode, {"limits": {key: [value] for key, value in selections.items()}}
    return mode, {"mode": mode, "room": room, "seed": seed, **pins}


def main():
    parts = choices()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["clean", "random", "preview"],
                        help="Use the fixed baseline, sample the environment, or preview a specific setup.")
    parser.add_argument("--room", choices=[*parts["room"], "random"],
                        help="Pin a room package. Random mode samples compatible rooms by default.")
    parser.add_argument("--table", choices=parts["table"], help="Worktable geometry.")
    parser.add_argument("--finish", help="Tabletop PBR material, e.g. white_oak or marble.")
    parser.add_argument("--sky", help="Room HDR preset, e.g. overcast or brown_photostudio.")
    parser.add_argument("--lamps", help="Ceiling fixture preset, e.g. single_disk_neutral or dual_rect_panels_warm.")
    parser.add_argument("--floor", help="Floor material package, e.g. wood_strip_flooring.")
    parser.add_argument("--wall", help="Wall material package, e.g. plaster or cool_paint.")
    parser.add_argument("--scene-config", type=Path, default=DEFAULT_SCENE_CONFIG, help="Scene preset YAML.")
    parser.add_argument("--seed", type=int, help="Repeat the entire random environment.")
    with Path(__file__).with_name("camera_config.yaml").open() as stream:
        preview_cameras = yaml.safe_load(stream)
    parser.add_argument("--camera", choices=preview_cameras, default="room")
    parser.add_argument("--camera-pos", type=float, nargs=3, metavar=("X", "Y", "Z"),
                        help="Set the selected preview viewpoint in world coordinates (metres).")
    parser.add_argument("--gpu", type=int, default=0, help="RTX GPU index")
    parser.add_argument("--output", type=Path, default=Path("/workspace/tmp/active_bench/scene.png"))
    parser.add_argument("--save-scene", type=Path, help="Export the room USD with the selected geometry, materials and lights.")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    try:
        preset = load_scene_preset(args.scene_config)
    except ValueError as exc:
        parser.error(str(exc))
    if args.lamps and args.lamps not in preset.lamp_names:
        parser.error(f"Unknown --lamps {args.lamps!r}. Choose from {', '.join(sorted(preset.lamp_names))}.")
    for axis, spec in preset.surfaces.items():
        name = getattr(args, axis)
        if name is not None and name not in spec["choices"]:
            parser.error(f"Unknown --{axis} {name!r}. Choose from {', '.join(sorted(spec['choices']))}.")
    if args.list:
        print("mode: clean, random, preview")
        parts = preset.assets.copy()
        parts.update({axis: sorted(spec["choices"]) for axis, spec in preset.surfaces.items()})
        for kind, values in parts.items():
            print(f"{kind}: {', '.join(values)}")
        for axis in LIGHT_AXES:
            profiles = {room: light[axis] for room, light in preset.lighting.items()
                        if args.room in (None, "random", room)}
            catalogs = {tuple(sorted(profile["choices"])) for profile in profiles.values()}
            if len(profiles) > 1 and len(catalogs) == 1:
                print(f"{axis}: {', '.join(next(iter(catalogs)))}")
            else:
                for room, profile in profiles.items():
                    print(f"{room} {axis}: {', '.join(sorted(profile['choices']))} (default {profile['default']})")
        return
    pins = {axis: getattr(args, axis) for axis in AXES if getattr(args, axis) is not None}
    try:
        mode, options = preview_options(args.mode, args.room, args.seed, pins, preset.defaults["room"])
    except ValueError as exc:
        parser.error(str(exc))
    if args.gpu < 0:
        parser.error("GPU index must be nonnegative.")
    view = preview_cameras[args.camera]
    if args.camera_pos is not None:
        if not all(math.isfinite(value) for value in args.camera_pos):
            parser.error("--camera-pos expects finite coordinates.")
        view = dict(view, position=args.camera_pos)
    if __package__:
        from .preview_renderer import PreviewRenderer
    else:
        from preview_renderer import PreviewRenderer

    renderer = PreviewRenderer(args.gpu)
    try:
        from pxr import Usd

        stage = compose_scene(Usd.Stage.CreateInMemory(), scene_config=preset, **options)
        if mode == "preview":
            stage.GetDefaultPrim().SetCustomDataByKey("activeBench:environment:mode", mode)
        environment = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
        scene_path = (args.save_scene or Path(renderer.runtime.name) / "room.usda").resolve()
        scene_path.parent.mkdir(parents=True, exist_ok=True)
        if not stage.GetRootLayer().Export(str(scene_path)):
            raise RuntimeError(f"Could not export the room to {scene_path}")
        image = renderer.render(scene_path, args.camera, view)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        image.save(args.output)
        print(json.dumps(environment, sort_keys=True), flush=True)
        print(f"{environment['room']} / {args.camera} -> {args.output.resolve()}", flush=True)
    finally:
        renderer.close()


if __name__ == "__main__":
    main()
