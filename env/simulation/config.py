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
    dlss: bool = False
    dlaa: bool = True
    render_settings: dict[str, Any] = field(default_factory=dict)  # Kit overrides.

    def __post_init__(self):
        if not isinstance(self.dlss, bool) or not isinstance(self.dlaa, bool):
            raise ValueError("DLSS and DLAA must be boolean values")
        if self.dlss and self.dlaa:
            raise ValueError("DLSS and DLAA are mutually exclusive. Enable at most one.")
        if "rtx:post:aa:op" in self.render_settings:
            raise ValueError("Use DLSS and DLAA instead of render_settings.rtx:post:aa:op")

    @property
    def antialiasing(self) -> str:
        if self.dlss:
            return "DLSS"
        return "DLAA" if self.dlaa else "Off"


def load_config(path: str | Path = DEFAULT_SIM_CONFIG) -> SimulationSettings:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if "gravity" in raw:
        raw["gravity"] = tuple(raw["gravity"])
    if "rateLimitEnabled" in raw:
        raw["rate_limit_enabled"] = raw.pop("rateLimitEnabled")
    if "rateLimitFrequency" in raw:
        raw["rate_limit_frequency"] = raw.pop("rateLimitFrequency")
    if "DLSS" in raw or "DLAA" in raw:
        raw["dlss"] = raw.pop("DLSS", False)
        raw["dlaa"] = raw.pop("DLAA", False)
    return SimulationSettings(**raw)
