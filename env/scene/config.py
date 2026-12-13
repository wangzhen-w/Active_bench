"""Scene selections in env_cfg/scene/."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from env import CONFIG_DIR

DEFAULT_SCENE_CONFIG = CONFIG_DIR / "scene" / "default.yaml"


@dataclass
class AssetSelection:
    default: str  # Must remain available after applying include and exclude.
    include: list[str] = field(default_factory=lambda: ["*"])  # Asset names or glob patterns.
    exclude: list[str] = field(default_factory=list)


@dataclass
class SceneConfig:
    room: AssetSelection
    table: AssetSelection
    floor: AssetSelection
    wall: AssetSelection
    tabletop: AssetSelection  # Called "finish" in the layout.
    sky: AssetSelection
    lamps: AssetSelection


def load_config(path: str | Path = DEFAULT_SCENE_CONFIG) -> SceneConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return SceneConfig(**{name: AssetSelection(**rule) for name, rule in raw.items()})
