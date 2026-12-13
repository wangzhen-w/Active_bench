"""Load robot assets and assemble their attached hardware."""

from .config import DEFAULT_ROBOT_CONFIG
from .robot import RobotAssembly

__all__ = ["DEFAULT_ROBOT_CONFIG", "RobotAssembly"]
