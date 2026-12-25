"""Project recorded X5 tool centres into the actual fixed Gemini frustum. Occlusion is excluded."""

import argparse
from pathlib import Path

import numpy as np
from pxr import Usd

from env.environment import Environment
from env.robot.config import profile_path
from tasks.registry import list_tasks
from test.demos.kinematics import Chain, TABLE_HEIGHT


def tool_centres(episodes, env, world):
    """Convert the two hands in a gallery trace to world coordinates in metres."""
    arms = [Chain(env.create_motion(world, side).model) for side in ("left_arm", "right_arm")]
    points = []
    for task in list_tasks():
        with np.load(episodes / task / "trace.npz", allow_pickle=False) as trace:
            states = trace["state"]
        for arm, start in zip(arms, (0, 7)):
            points.extend(arm.fk(q)[:3, 3] for q in states[:, start:start + 6])
    return (np.asarray(points) + [0., 0., TABLE_HEIGHT]) / 1000.


def min_margin(camera, resolution, points):
    """Signed distance to the nearest image edge in pixels using USD's -Z viewing axis."""
    inverse = np.asarray(camera.ComputeLocalToWorldTransform(0).GetInverse())
    local = points @ inverse[:3, :3] + inverse[3, :3]
    depth = -local[:, 2]
    near, far = camera.GetClippingRangeAttr().Get()
    if np.any((depth < near) | (depth > far)):
        raise ValueError("Some tool centres fall outside the camera depth range")
    aperture = [camera.GetHorizontalApertureAttr().Get(), camera.GetVerticalApertureAttr().Get()]
    focal = camera.GetFocalLengthAttr().Get() * np.asarray(resolution) / aperture
    offsets = local[:, :2] * focal / depth[:, None]
    return np.min(np.asarray(resolution) / 2 - np.abs(offsets))


def check(episodes):
    env = Environment(robot_config=profile_path("fixed_camera"))
    stage = env.compose(Usd.Stage.CreateInMemory())
    world = stage.GetDefaultPrim()
    points = tool_centres(episodes, env, world)
    print(f"{len(list_tasks())} tasks, {len(points)} tool centres")
    spec = env.robots.profile.fixed_camera
    selected = (spec.height, spec.pitch_down)
    for setting in ((.60, 50), selected, (.65, 45), (.70, 43), (.72, 44), (.75, 45)):
        spec.height, spec.pitch_down = setting
        env.robots.create(world)
        env.mount_cameras(stage)
        head = env.cameras.get_camera(stage, "cam_head")
        margin = min_margin(head, env.cameras.resolution(head), points)
        print(f"{spec.height * 1000:.0f} mm, {spec.pitch_down:g} deg, minimum margin {margin:.1f} px")
        if setting == selected:
            assert margin >= 0, "The configured stand crops a recorded tool centre"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episodes", type=Path, help="Directory containing <task>/trace.npz for every X5 gallery task")
    check(parser.parse_args().episodes)
