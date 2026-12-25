"""Shared scene presets and USD stages for offline and simulation checks."""

from pathlib import Path

import yaml

from env.environment import Environment
from env.robot.config import DEFAULT_ROBOT_CONFIG
from env.scene.config import DEFAULT_SCENE_CONFIG
from env.scene.layout import load_scene_preset

# Cross the workshop, lab and pantry with each development layout.
REFERENCE_SCENES = (1, 24, 49)

# Deliberate changes to the reference scenes also require updating docs/scenes.md.
PROFILES = {
    None: ("maker_workshop", "rectangular_table", "white_oak", "overcast", "bench_key"),
    1: ("maker_workshop", "rectangular_table", "white_oak", "sunny", "inspection_bars"),
    24: ("inspection_lab", "rectangular_table", "basalt_laminate", "cloudy", "bench_key"),
    49: ("pantry_studio", "rectangular_table", "walnut", "overcast", "softbox"),
}


def reference_stage(scene_seed, limits=None, *, robot_config=DEFAULT_ROBOT_CONFIG):
    from pxr import Usd

    return Environment(robot_config=robot_config).compose(
        Usd.Stage.CreateInMemory(), mode="clean" if scene_seed is None else "random",
        seed=scene_seed, limits=limits,
    )


def wide_preset(directory):
    selection = yaml.safe_load(DEFAULT_SCENE_CONFIG.read_text())
    for axis in ("room", "table", "tabletop", "floor", "wall"):
        selection[axis]["include"] = ["*"]
        selection[axis].pop("by_room", None)
    config = Path(directory) / "all.yaml"
    config.write_text(yaml.safe_dump(selection))
    return load_scene_preset(config)
