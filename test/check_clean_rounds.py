"""Check post-settle placements and layout replay using real clean observations."""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.episode_plan import DEFAULT_ROUNDS, select_layouts
from tasks.core.base_task import body_pose
from tasks.registry import list_tasks, load_task


def initial_poses(env):
    """Measure the task's rigid bodies after settling, excluding the robot and room."""
    poses = {}
    for path, body in env._sim.scene.rigid_objects.items():
        if path.split("/")[2] in env._task.objects:
            poses[path] = body_pose(body)
    if not poses:
        raise RuntimeError(f"No task rigid bodies found for {env.task_name}")
    return poses


def same_placement(a, b):
    """Ignore sub-0.1 mm and sub-0.1 degree pose differences from contact settling."""
    if a.keys() != b.keys():
        return False
    for path, pose in a.items():
        other = b[path]
        if np.linalg.norm(pose[:3, 3] - other[:3, 3]) >= 1e-4:
            return False
        turn = Rotation.from_matrix(pose[:3, :3].T @ other[:3, :3])
        if turn.magnitude() >= np.deg2rad(.1):
            return False
    return True


def check(name, seed, rounds, output=None):
    task = load_task(name)
    layouts = select_layouts(name, task.config.evaluation_seeds, seed=seed, rounds=rounds)
    poses, captures, replays = [], [], []
    if output is not None:
        from test.round_gallery import capture, write_records
    with TaskEnv(name, scene_mode="clean") as env:
        for index, layout in enumerate(layouts):
            obs, info = env.reset(seed=seed, options={"round": index})
            assert not info and env._task.seed == layout
            assert env.scene["mode"] == "clean" and not env._task.check_success()
            assert obs["instruction"] == task.instruction_for(layout)
            assert set(obs) == {"instruction", "state", "vision"}
            assert set(obs["vision"]) == {"cam_head", "cam_left_wrist", "cam_right_wrist"}
            current = initial_poses(env)
            for earlier, previous in enumerate(poses):
                assert not same_placement(current, previous), (name, "repeated placement", earlier, index)
            poses.append(current)
            if output is not None:
                captures.append(capture(output, name, seed, index, layout, obs, current, env._task.objects))
        # A direct replay and a resumed run must recover the same first episode.
        for kwargs in (dict(seed=layouts[0]), dict(seed=seed, options={"round": 0})):
            obs, _ = env.reset(**kwargs)
            assert obs["instruction"] == task.instruction_for(layouts[0])
            replay = initial_poses(env)
            assert same_placement(replay, poses[0]), (name, "replay mismatch", kwargs)
            if output is not None:
                replays.append((kwargs, replay))
    if output is not None:
        write_records(output / name, captures, poses[0], replays)
    print(name, len(poses), "unique settled layouts, both replays matched", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", help="Task ID, core or all")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--rounds", type=int, default=DEFAULT_ROUNDS)
    parser.add_argument("--output", type=Path, help="Save original head frames, poses and a local comparison page")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    names = list_tasks(args.task) if args.task in ("core", "all") else [args.task]
    with application(args.renderer_gpu):
        for name in names:
            check(name, args.seed, args.rounds, args.output)
        if args.output is not None:
            from test.round_gallery import build

            build(args.output, names)
