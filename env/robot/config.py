"""Robot profiles in env_cfg/robot/."""

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from env.paths import CONFIG_DIR

DEFAULT_ROBOT_CONFIG = CONFIG_DIR / "robot" / "default.yaml"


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
class RobotProfile:
    robots: dict[str, RobotConfig]  # Instance names such as left_arm.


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
    return RobotProfile(**raw)
