"""Scene selections in env_cfg/scene/."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from env.paths import CONFIG_DIR

DEFAULT_SCENE_CONFIG = CONFIG_DIR / "scene" / "default.yaml"


@dataclass
class AssetSelection:
    default: str  # Must remain available after applying include and exclude.
    include: list[str] = field(default_factory=lambda: ["*"])  # Asset names or glob patterns.
    exclude: list[str] = field(default_factory=list)


@dataclass
class RestrictedSelection(AssetSelection):
    # These assets must be explicitly requested by a task or a scene override.
    task_only: list[str] = field(default_factory=list)


@dataclass
class SurfaceSelection(RestrictedSelection):
    # Narrow the material pool for a room. First entry is its preferred finish.
    by_room: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class SceneConfig:
    room: RestrictedSelection
    table: RestrictedSelection
    floor: SurfaceSelection
    wall: SurfaceSelection
    tabletop: SurfaceSelection  # Called "finish" in the layout.
    sky: AssetSelection
    lamps: RestrictedSelection


def load_config(path: str | Path = DEFAULT_SCENE_CONFIG) -> SceneConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    types = dict.fromkeys(("tabletop", "wall", "floor"), SurfaceSelection)
    types["room"] = types["table"] = types["lamps"] = RestrictedSelection
    return SceneConfig(**{name: types.get(name, AssetSelection)(**rule)
                          for name, rule in raw.items()})
