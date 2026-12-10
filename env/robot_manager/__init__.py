"""Load robot assets and assemble their attached hardware."""

from .robot_manager import DEFAULT_ROBOT_CONFIG, RobotManager
from .camera_assembly import assemble_camera_housings

__all__ = ["DEFAULT_ROBOT_CONFIG", "RobotManager", "assemble_camera_housings"]
