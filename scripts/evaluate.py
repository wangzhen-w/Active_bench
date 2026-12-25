"""Inspect tasks and run external policies against the benchmark."""

import argparse
from collections.abc import Mapping
from contextlib import contextmanager
from importlib import import_module
import json
from pathlib import Path
import sys
from typing import Protocol

import numpy as np
from pydantic_core import to_jsonable_python

from env.camera.config import load_config as camera_config
from env.robot.config import load_config as robot_config, profile_path
from env.scene.config import load_config as scene_config
from env.seed import validate_seed
from env.simulation.config import load_config as simulation_config
from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.episode_log import EpisodeLog, read_report
from scripts.episode_plan import add_robot_options, cases, scene_pool, select_layouts, start
from scripts.episode_report import compare, suite_report
from tasks.registry import list_tasks, load_task
from tasks.rounds import DEFAULT_ROUNDS


class Policy(Protocol):
    def reset(self) -> None: ...
    def act(self, observation: dict) -> Mapping | list[Mapping] | None: ...


def environment_settings(scene_mode="clean", scene_seeds=None, *, robot_profile=None):
    """Record the resolved robot and optics, independent of where the checkout lives."""
    settings = to_jsonable_python(dict(camera=camera_config(), robot=robot_profile or robot_config(), scene=scene_config(),
                                       simulation=simulation_config()))
    # Omit the local template path. Optical settings are already resolved per channel.
    del settings["camera"]["model_templates"]
    settings["scoring"] = "submit_or_final_frame"
    pool = scene_pool(scene_mode, scene_seeds)
    settings["scene"]["sampling"] = dict(mode=scene_mode, seeds=None if pool is None else sorted(pool))
    return settings


def evaluate(env, policy: Policy, *, seed=None, rounds=None, seeds=None,
             scene_seeds=None, order_seed=None, progress: EpisodeLog | None = None):
    """Score only the submitted state or final frame. A failure may be irreversible."""
    layouts = select_layouts(env.task_name, seed=seed, rounds=rounds, seeds=seeds)
    if seeds is not None and order_seed is not None:
        raise ValueError("--seeds specifies an exact order and cannot be combined with --order-seed")
    experiment_seed = (seed or 0) if seeds is None else None
    return _evaluate_layouts(env, policy, layouts, experiment_seed, scene_seeds, order_seed, progress)


def _evaluate_layouts(env, policy, layouts, experiment_seed, scene_seeds, order_seed, progress):
    """Execute a resolved schedule and retain the original round numbers after shuffling."""
    indices = {layout: index for index, layout in enumerate(layouts)}
    plan = cases(env.task_name, env.scene_mode, layouts, scene_seeds, order_seed)
    settings = environment_settings(env.scene_mode, scene_seeds, robot_profile=env.robot_profile)
    episodes = progress.episodes(env.task_name, env.dt, plan) if progress else []
    for layout, scene_seed in plan[len(episodes):]:
        obs, _ = start(env, layout, scene_seed)
        instruction = obs["instruction"]
        policy.reset()
        done = False
        calls = 0
        while not done:
            actions = policy.act(obs)
            calls += 1
            if actions is None:
                info = env.finish()
                break
            if isinstance(actions, Mapping):
                actions = [actions]
            if not isinstance(actions, (tuple, list)) or not actions:
                raise ValueError("Policy.act must return None, a target mapping or a non-empty sequence of target mappings")
            for action in actions:
                obs, _, terminated, truncated, info = env.step(action)
                done = terminated or truncated
                if done:
                    break
        episodes.append(dict(round=indices[layout], seed=layout, scene=env.scene, instruction=instruction,
                             policy_calls=calls, **info))
        if progress:
            progress.save()
    measured = [e["visibility"]["cam_head"]["first_seen_step"] is not None
                for e in episodes if "cam_head" in e["visibility"]]
    return {
        "task": env.task_name,
        "task_config": env.config.model_dump(mode="json"),
        "environment": settings,
        "experiment_seed": experiment_seed,
        "rounds": len(layouts),
        "order_seed": order_seed,
        "policy": f"{type(policy).__module__}:{type(policy).__qualname__}",
        "camera": "fixed" if env.fixed_camera else "active",
        "step_seconds": env.dt,
        "max_steps": env.config.max_steps,
        "summary": {
            "episodes": len(episodes),
            "success_rate": float(np.mean([e["success"] for e in episodes])),
            "head_visibility_rate": float(np.mean(measured)) if measured else None,
            "mean_steps": float(np.mean([e["steps"] for e in episodes])),
            "mean_policy_calls": float(np.mean([e["policy_calls"] for e in episodes])),
            "mean_head_travel_m": float(np.mean([e["head_travel_m"] for e in episodes])),
            "mean_head_rotation_rad": float(np.mean([e["head_rotation_rad"] for e in episodes])),
        },
        "episodes": episodes,
    }


@contextmanager
def _without_evaluation_flags():
    """Keep adapters that use argparse from inheriting the evaluator's seeds and mode."""
    original = sys.argv
    sys.argv = original[:1]
    try:
        yield
    finally:
        sys.argv = original


def load_policy(reference) -> Policy:
    module, separator, name = reference.partition(":")
    if not separator or not module or not name.isidentifier():
        raise ValueError("Expected --policy importable.module:factory")
    policy = getattr(import_module(module), name)()
    for method in ("reset", "act"):
        if not callable(getattr(policy, method, None)):
            raise TypeError(f"{reference} must provide {method}()")
    return policy


def argument_parser():
    parser = argparse.ArgumentParser(prog="python -m scripts.evaluate", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="List task IDs, cue types, instructions and observation challenges")
    listing.add_argument("suite", nargs="?", choices=("core", "all"), default="all")
    show = commands.add_parser("describe", help="Validate the config and object entries without starting Isaac")
    show.add_argument("task")
    plan = commands.add_parser("plan", help="Print reproducible layout seeds by round without starting Isaac")
    run = commands.add_parser("run", help="Evaluate an external policy")
    for cmd in (plan, run):
        cmd.add_argument("task", help="A task ID, 'core' for a varied selection or 'all' for the full benchmark")
        cmd.add_argument("--seed", type=int, help="One experiment seed per run (default 0)")
        count = cmd.add_mutually_exclusive_group()
        count.add_argument("--rounds", type=int, help=f"Distinct layouts per task and scene (default {DEFAULT_ROUNDS})")
        count.add_argument("--seeds", nargs="+", type=int, help="Replay exact layout IDs in order, bypassing sampling")
    run.add_argument("--renderer-gpu", type=int, default=0, help="Physical Vulkan device index")
    run.add_argument("--scene-mode", choices=["clean", "random"], default="clean",
                     help="Use the fixed baseline or sample a reproducible environment per episode")
    run.add_argument("--scene-seeds", nargs="+", type=int,
                     help="Cross these scenes with every layout (random mode defaults to one scene per layout)")
    run.add_argument("--measure-visibility", action="store_true",
                     help="Collect optional mesh pixel counts for tasks defining cue paths")
    run.add_argument("--policy", required=True, help="Zero-argument policy factory, e.g. my_model:Policy")
    add_robot_options(run)
    run.add_argument("--fixed-camera", action="store_true",
                     help="Lock the existing camera arm, retaining its action slots. For two arms use --rig fixed_camera.")
    run.add_argument("--order-seed", type=int, help="Shuffle execution order after selecting rounds")
    run.add_argument("--output", type=Path, help="Save results to JSON and checkpoint completed episodes")
    run.add_argument("--resume", action="store_true", help="Resume a matching --output file from its .partial file")
    pair = commands.add_parser("compare", help="Compare active and fixed-camera JSON results by seed")
    pair.add_argument("active", type=Path)
    pair.add_argument("fixed", type=Path)
    return parser


def main():
    parser = argument_parser()
    args = parser.parse_args()
    if args.command == "compare":
        print(json.dumps(compare(read_report(args.active), read_report(args.fixed)), indent=2))
        return
    if args.command == "list":
        for name in list_tasks(args.suite):
            task = load_task(name, check_assets=False)
            config = task.config
            first, = select_layouts(name, rounds=1)
            print(name, config.cue.kind, task.instruction_for(first), config.cue.description, sep="\t")
        return
    if args.command == "describe":
        print(load_task(args.task).config.model_dump_json(indent=2))
        return
    suite = args.task in ("core", "all")
    tasks = list_tasks(args.task) if suite else [args.task]
    configs = {name: load_task(name, check_assets=args.command != "plan").config for name in tasks}
    selection = dict(seed=args.seed, rounds=args.rounds, seeds=args.seeds)
    try:
        layouts = {name: select_layouts(name, **selection) for name in tasks}
        if args.command == "plan":
            print(json.dumps(layouts, indent=2))
            return
        if args.order_seed is not None:
            validate_seed(args.order_seed, "order")
        scene_order = scene_pool(args.scene_mode, args.scene_seeds)
    except ValueError as exc:
        parser.error(str(exc))
    for name, config in configs.items():
        if args.measure_visibility and not config.cue.paths:
            parser.error(f"{name} has no mesh visibility diagnostics. Use --measure-visibility on a supported task.")
    progress = None
    if args.seeds is not None and args.order_seed is not None:
        parser.error("--seeds specifies an exact order and cannot be combined with --order-seed")
    if args.resume and not args.output:
        parser.error("--resume requires --output")
    profile = profile_path(args.rig, args.robot)
    if args.output:
        robot = robot_config(profile)
        settings = dict(policy=args.policy, fixed_camera=args.fixed_camera or robot.fixed_camera is not None, **selection,
                        measure_visibility=args.measure_visibility, scene_order=scene_order,
                        order_seed=args.order_seed,
                        environment=environment_settings(args.scene_mode, args.scene_seeds, robot_profile=robot),
                        tasks={name: cfg.model_dump(mode="json") for name, cfg in configs.items()})
        progress = EpisodeLog(args.output, settings, resume=args.resume)
    with application(args.renderer_gpu), _without_evaluation_flags():
        policy = load_policy(args.policy)
        results = {}
        for name in tasks:
            with TaskEnv(name, robot_config=profile, fixed_camera=args.fixed_camera,
                         scene_mode=args.scene_mode,
                         measure_visibility=args.measure_visibility) as env:
                experiment = (args.seed or 0) if args.seeds is None else None
                report = _evaluate_layouts(env, policy, layouts[name], experiment, args.scene_seeds,
                                           args.order_seed, progress)
                report["policy"] = args.policy
                results[name] = report
        result = suite_report(results) if suite else results[args.task]
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if progress:
            progress.finish(text)
        print(text, flush=True)


if __name__ == "__main__":
    main()
