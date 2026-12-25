"""Robot profiles in env_cfg/robot/."""

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from env.paths import CONFIG_DIR

RIGS = ("camera_arm", "fixed_camera")
ARM_MODELS = ("x5", "piper")


def profile_path(rig: str, robot: str = "x5") -> Path:
    """Resolve a published pair of arms and its head-camera mounting arrangement."""
    if rig not in RIGS or robot not in ARM_MODELS:
        raise ValueError(f"Unknown robot profile {rig!r}, {robot!r}. Choose from {RIGS} and {ARM_MODELS}.")
    return CONFIG_DIR / "robot" / f"dual_arm_with_{rig}" / f"{robot}.yaml"


DEFAULT_ROBOT_CONFIG = profile_path("camera_arm")


@dataclass
class CameraMountConfig:
    channel: str  # Optical frame name shared with the virtual camera.
    model: str  # Physical camera in assets/camera/<model>/.
    bracket: bool = True  # False keeps the camera and omits its bracket.


@dataclass
class RobotConfig:
    type: str  # Robot model in assets/robot/<type>/.
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)  # Metres.
    yaw: float = 0.0  # Degrees about +Z.
    joint_positions: list[float] | None = None  # Radians in joint order. None keeps the USD pose.
    gripper: bool = True  # Only Piper supports removing the gripper.
    pedestal: bool = False
    # Keys are robot slots such as wrist. Omit camera_mounts for no physical cameras.
    camera_mounts: dict[str, CameraMountConfig] = field(default_factory=dict)


@dataclass
class FixedCameraConfig:
    """A stationary head above the midpoint of the two arm bases."""

    model: str
    height: float  # Front centre above the mounting plane in metres.
    pitch_down: float  # Degrees below horizontal towards +X.


@dataclass
class RobotProfile:
    robots: dict[str, RobotConfig]  # Instance names such as left_arm.
    fixed_camera: FixedCameraConfig | None = None


def load_config(path: str | Path = DEFAULT_ROBOT_CONFIG) -> RobotProfile:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    for name, settings in raw["robots"].items():
        robot = deepcopy(settings)  # YAML anchors may share joint lists across instances.
        if "position" in robot:
            robot["position"] = tuple(robot["position"])
        if "camera_mounts" in robot:
            robot["camera_mounts"] = {
                slot: CameraMountConfig(**mount) for slot, mount in robot["camera_mounts"].items()
            }
        raw["robots"][name] = RobotConfig(**robot)
    if raw.get("fixed_camera") is not None:
        raw["fixed_camera"] = FixedCameraConfig(**raw["fixed_camera"])
    return RobotProfile(**raw)
