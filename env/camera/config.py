"""Virtual cameras and their optical model templates in env_cfg/camera/."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from env.paths import CONFIG_DIR

DEFAULT_CAMERA_CONFIG = CONFIG_DIR / "camera" / "default.yaml"


@dataclass
class CameraModel:
    """One entry in camera_parameters.yaml."""

    resolution: list[int]  # [width, height] in pixels.
    fov: list[float]  # [horizontal, vertical] in degrees.
    clipping_range: list[float]  # [near, far] in metres.
    horizontal_aperture: float | None = None  # Keep the USD filmback width.


@dataclass
class ExposureConfig:
    auto_exposure: bool = False
    iso: float = 100.0
    f_number: float = 5.0
    shutter_seconds: float = 0.02


@dataclass
class CameraPose:
    position: tuple[float, float, float]  # Metres relative to the environment root.
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)  # XYZ Euler angles in degrees.


@dataclass
class CameraChannelConfig:
    enabled: bool = True  # Only controls the virtual camera.
    type: str | None = None  # Required for active channels unless inherited by name.
    outputs: tuple[str, ...] = ("rgb",)  # Use [rgb, depth] for RGBD.
    pose: CameraPose | None = None  # Fixed pose if the robot or scene supplies no mount.

    # Omit to inherit the channel setting. Use null to reset to the optical model.
    resolution: tuple[int, int] | None = None
    fov: tuple[float, float] | None = None
    clipping_range: tuple[float, float] | None = None
    horizontal_aperture: float | None = None


@dataclass
class CameraConfig:
    # Omit cameras to inherit all default channels. Use cameras: {} for none.
    cameras: dict[str, CameraChannelConfig | None]
    model_templates: Path = Path("camera_parameters.yaml")  # Relative to the declaring YAML.
    capture_fps: int = 25
    exposure: ExposureConfig = field(default_factory=ExposureConfig)
    optical_origin: str = "front_center"  # Mounted cameras use front_center or rgb_optical_center.


def load_config(path: str | Path = DEFAULT_CAMERA_CONFIG) -> CameraConfig:
    path = Path(path)
    defaults = yaml.safe_load(DEFAULT_CAMERA_CONFIG.read_text(encoding="utf-8"))
    overrides = {}
    if path.resolve() != DEFAULT_CAMERA_CONFIG:
        overrides = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw = defaults | overrides
    raw["exposure"] = ExposureConfig(**(defaults.get("exposure", {}) | overrides.get("exposure", {})))

    folder = path.parent if "model_templates" in overrides else DEFAULT_CAMERA_CONFIG.parent
    raw["model_templates"] = folder / raw.get("model_templates", CameraConfig.model_templates)
    templates = yaml.safe_load(raw["model_templates"].read_text(encoding="utf-8"))
    models = {name: CameraModel(**params) for name, params in templates.items()}

    channels = {}
    for name, options in raw["cameras"].items():
        if options is None:
            channels[name] = None
            continue
        base = defaults["cameras"].get(name) or {}
        settings = base | options
        if settings.get("enabled", CameraChannelConfig.enabled):
            model = settings.get("type")
            if model not in models:
                raise ValueError(f"{name}: unknown optical model {model!r} in {raw['model_templates']}.")
            # Inherit optical overrides only when the model stays the same.
            optics = settings if model == base.get("type") else options
            for key, value in vars(models[model]).items():
                if optics.get(key) is None:
                    settings[key] = value

        if settings.get("pose") is not None:
            settings["pose"] = CameraPose(**{key: tuple(v) for key, v in settings["pose"].items()})
        for key in ("outputs", "resolution", "fov", "clipping_range"):
            if settings.get(key) is not None:
                settings[key] = tuple(settings[key])
        channels[name] = CameraChannelConfig(**settings)

    raw["cameras"] = channels
    return CameraConfig(**raw)
