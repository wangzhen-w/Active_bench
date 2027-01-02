"""Check the first observation and a hold action on development layouts."""

import argparse
import json

import numpy as np

from env.robot.config import profile_path
from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.episode_plan import add_robot_options, cases, select_layouts, start
from tasks.registry import SUITES, list_tasks, load_task
from test.layouts.bank import DEVELOPMENT_ROUNDS, development_layouts
from test.layouts.scenes import REFERENCE_SCENES


def check(env, layouts, scene_seeds=None):
    plan = cases(env.task_name, env.scene_mode, layouts, scene_seeds)
    for seed, scene_seed in plan:
        obs, _ = start(env, seed, scene_seed)
        action = {k: np.clip(q, env.action_space[k].low, env.action_space[k].high)
                  for k, q in obs["state"].items()}
        next_obs, reward, terminated, truncated, info = env.step(action)
        if terminated or truncated or reward or info or env._task.check_success():
            raise RuntimeError(f"{env.task_name} seed {seed} ended, succeeded or returned diagnostics on the first hold action")
        if not env.observation_space.contains(next_obs):
            raise RuntimeError(f"Invalid observation after one step for seed {seed}")
        print(json.dumps({
            "task": env.task_name, "round": layouts.index(seed), "seed": seed, "instruction": obs["instruction"],
            "scene": env.scene,
            "rgb": {k: list(v["rgb"].shape) for k, v in obs["vision"].items()},
            "vision_fields": {k: sorted(v) for k, v in obs["vision"].items()},
            "actions": {k: list(v.shape) for k, v in env.action_space.items()},
            "initial_pixels": {k: v["initial_pixels"] for k, v in env._cameras.visibility.items()},
        }, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_robot_options(parser)
    parser.add_argument("task", help=f"Task ID or suite ({', '.join(SUITES)})")
    parser.add_argument("--seed", type=int, help="Development experiment seed (default 0)")
    count = parser.add_mutually_exclusive_group()
    count.add_argument("--rounds", type=int)
    count.add_argument("--all-layouts", action="store_true")
    count.add_argument("--seeds", nargs="+", type=int, help="Replay specific layout seeds")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--scene-mode", choices=("clean", "random"), default="clean")
    parser.add_argument("--scene-seeds", nargs="+", type=int)
    parser.add_argument("--measure-visibility", action="store_true")
    args = parser.parse_args()
    names = list_tasks(args.task) if args.task in SUITES else [args.task]
    scenes = args.scene_seeds
    if args.scene_mode == "random" and scenes is None:
        scenes = REFERENCE_SCENES
    schedules = {}
    try:
        for name in names:
            task = load_task(name)
            if args.measure_visibility and not task.config.cue.paths:
                parser.error(f"{name} has no mesh visibility diagnostics")
            if args.seeds is not None:
                schedules[name] = select_layouts(name, seed=args.seed, seeds=args.seeds)
            else:
                rounds = DEVELOPMENT_ROUNDS if args.rounds is None else args.rounds
                schedules[name] = development_layouts(name, args.seed or 0, None if args.all_layouts else rounds)
            cases(name, args.scene_mode, schedules[name], scenes)
    except ValueError as exc:
        parser.error(str(exc))
    with application(args.renderer_gpu):
        for name, layouts in schedules.items():
            with TaskEnv(name, robot_config=profile_path(args.rig, args.robot),
                         scene_mode=args.scene_mode, measure_visibility=args.measure_visibility) as env:
                check(env, layouts, scenes)


if __name__ == "__main__":
    main()
