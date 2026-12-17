"""Simulation settings in env_cfg/sim/."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

from env.paths import CONFIG_DIR

DEFAULT_SIM_CONFIG = CONFIG_DIR / "sim" / "default.yaml"


@dataclass(frozen=True)
class SimulationSettings:
    dt: float = 0.004  # Seconds per physics step.
    decimation: int = 1  # Physics steps per control step.
    render_interval: int = 10  # Physics steps per rendered frame.
    gravity: tuple[float, float, float] = (0.0, 0.0, -9.81)  # m/s².
    rate_limit_enabled: bool = False  # Kit YAML key rateLimitEnabled.
    rate_limit_frequency: int = 25  # Kit YAML key rateLimitFrequency, in wall-clock Hz.
    observation_hz: int | None = None  # Inherit capture_fps from the camera profile.
    rendering_mode: Literal["performance", "balanced", "quality"] = "quality"
    render_settings: dict[str, Any] = field(default_factory=dict)  # Kit overrides.


def load_config(path: str | Path = DEFAULT_SIM_CONFIG) -> SimulationSettings:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if "gravity" in raw:
        raw["gravity"] = tuple(raw["gravity"])
    if "rateLimitEnabled" in raw:
        raw["rate_limit_enabled"] = raw.pop("rateLimitEnabled")
    if "rateLimitFrequency" in raw:
        raw["rate_limit_frequency"] = raw.pop("rateLimitFrequency")
    return SimulationSettings(**raw)
