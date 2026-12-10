"""Task-facing robot motion, independent of asset loading."""

from .motion_manager import JointTrajectory, RobotMotion

__all__ = ["JointTrajectory", "RobotMotion"]
