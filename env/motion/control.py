"""Synchronous position commands for all robot instances, including the camera arm."""

from collections.abc import Mapping

from gymnasium import spaces
import numpy as np


def action_space(arms):
    bounds = {}
    for name, arm in arms.items():
        lower, upper = arm.model.lower, arm.model.upper
        if arm.model.gripper_names:
            lower, upper = np.r_[lower, 0.], np.r_[upper, 1.]
        bounds[name] = spaces.Box(lower.astype(np.float32), upper.astype(np.float32))
    return spaces.Dict(bounds)


def joint_state(arms):
    state = {}
    for name, arm in arms.items():
        joints = arm.joint_positions()
        if arm.gripper_names:
            span = arm.gripper_targets(1.)
            opening = np.dot(arm.gripper_positions(), span) / np.dot(span, span)
            joints = np.r_[joints, np.clip(opening, 0, 1)]
        state[name] = joints.astype(np.float32)
    return state


def commands(action, arms, space, duration, fixed_camera):
    """Validate the whole action before applying any drive. Limit travel to one frame."""
    if not isinstance(action, Mapping) or action.keys() != space.spaces.keys():
        raise ValueError(f"Expected simultaneous targets for {list(space.spaces)}")
    plans = []
    for name, arm in arms.items():
        target = np.asarray(action[name])
        bounds = space[name]
        if target.shape != bounds.shape or target.dtype.kind not in "iuf" or not np.isfinite(target).all():
            raise ValueError(f"{name} requires a finite numeric vector of shape {bounds.shape}")
        # A measured joint at a hard stop can exceed its bound by a few microradians.
        if (target < bounds.low - 1e-4).any() or (target > bounds.high + 1e-4).any():
            raise ValueError(f"{name} target outside joint or gripper limits")
        if fixed_camera and name == "camera_arm":
            continue
        target = np.clip(target, bounds.low, bounds.high)
        start = arm.targets
        end = start.copy()
        end[arm.arm_indices] = target[:len(arm.arm_indices)]
        if arm.gripper_names:
            end[arm.gripper_indices] = arm.gripper_targets(float(target[-1]))
        speed = np.array([arm.model.by_name[n]["max_velocity"] for n in arm.articulation.joint_names])
        delta = np.clip(end - start, -speed * duration, speed * duration)
        velocity = delta / duration
        velocity[arm.gripper_indices] = 0.
        plans.append((arm, start, delta, velocity))
    return plans
