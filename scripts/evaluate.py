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
from env.robot.config import load_config as robot_config
from env.scene.config import load_config as scene_config
from env.simulation.config import load_config as simulation_config
from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.episode_log import EpisodeLog, read_report
from scripts.episode_plan import DEFAULT_ROUNDS, cases, episode_key, scene_pool, select_layouts, start
from tasks.registry import list_tasks, load_task


class Policy(Protocol):
    def reset(self) -> None: ...
    def act(self, observation: dict) -> Mapping | list[Mapping] | None: ...


def environment_settings(scene_mode="clean", scene_seeds=None):
    """Record the resolved TaskEnv defaults, independent of where the checkout lives."""
    settings = to_jsonable_python(dict(camera=camera_config(), robot=robot_config(), scene=scene_config(),
                                       simulation=simulation_config()))
    # Omit the local template path. Optical settings are already resolved per channel.
    del settings["camera"]["model_templates"]
    settings["scoring"] = "submit_or_final_frame"
    settings["scene"]["sampling"] = dict(mode=scene_mode, seeds=sorted(scene_pool(scene_mode, scene_seeds)))
    return settings


def evaluate(env, policy: Policy, *, seed=None, rounds=None, all_layouts=False, seeds=None,
             scene_seeds=None, order_seed=None, progress: EpisodeLog | None = None):
    """Score only the submitted state or final frame. A failure may be irreversible."""
    layouts = select_layouts(env.task_name, env.config.evaluation_seeds, seed=seed, rounds=rounds,
                             seeds=seeds, all_layouts=all_layouts)
    if seeds is not None and order_seed is not None:
        raise ValueError("--seeds specifies an exact order and cannot be combined with --order-seed")
    indices = {layout: index for index, layout in enumerate(layouts)}
    experiment_seed = (seed or 0) if seeds is None else None
    plan = cases(env.task_name, env.scene_mode, layouts, scene_seeds, order_seed)
    settings = environment_settings(env.scene_mode, scene_seeds)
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


def compare_task(active, fixed):
    """Pair two evaluations by seed and report the active minus fixed success rate."""
    if active["camera"] != "active" or fixed["camera"] != "fixed":
        raise ValueError("Expected the active run followed by the fixed-camera run")
    for key in ("task", "task_config", "environment", "step_seconds", "max_steps", "policy"):
        if key not in active or key not in fixed:
            raise ValueError(f"Both reports must include {key}")
        if active[key] != fixed[key]:
            raise ValueError(f"Cannot compare runs with different {key}")

    def by_seed(report):
        episodes = report["episodes"]
        indexed = {episode_key(e): e for e in episodes}
        if not indexed or len(indexed) != len(episodes):
            raise ValueError("Each run must have at least one episode and no repeated task/scene seed pairs")
        return indexed

    a, f = by_seed(active), by_seed(fixed)
    if a.keys() != f.keys():
        raise ValueError("Both runs must have the same seeds")
    labels = {(True, False): "active_only", (False, True): "fixed_only",
              (True, True): "both", (False, False): "neither"}
    outcomes = {label: [] for label in labels.values()}
    for seed in sorted(a):
        if a[seed]["instruction"] != f[seed]["instruction"]:
            raise ValueError(f"Different instructions for seed {seed}")
        if a[seed]["scene"] != f[seed]["scene"]:
            raise ValueError(f"Different resolved scenes for seed {seed}")
        pair = a[seed]["success"], f[seed]["success"]
        layout, scene = seed
        outcomes[labels[pair]].append(layout if scene is None else dict(seed=layout, scene_seed=scene))
    active_only, fixed_only, both = (len(outcomes[k]) for k in ("active_only", "fixed_only", "both"))
    return {
        "task": active["task"], "policy": active["policy"], "pairs": len(a),
        "active_success_rate": (active_only + both) / len(a),
        "fixed_success_rate": (fixed_only + both) / len(a),
        "success_delta_pp": 100 * (active_only - fixed_only) / len(a),
        "seeds": outcomes,
    }


def suite_report(runs, fixed=None):
    """Average success within each task first. A long seed list must not outweigh a short one."""
    if not runs or (fixed is not None and runs.keys() != fixed.keys()):
        raise ValueError("Expected the same non-empty task set")
    results = {}
    groups = {}
    for name, report in runs.items():
        if report["task"] != name:
            raise ValueError(f"Incorrect task key for {name}")
        results[name] = compare_task(report, fixed[name]) if fixed is not None else report
        groups.setdefault(report["task_config"]["cue"]["kind"], []).append(name)

    def aggregate(names):
        entries = [results[n] for n in names]
        if fixed is None:
            return dict(tasks=len(names), episodes=sum(len(r["episodes"]) for r in entries),
                        macro_success_rate=float(np.mean([r["summary"]["success_rate"] for r in entries])))
        return dict(tasks=len(names), pairs=sum(r["pairs"] for r in entries),
                    macro_active_success_rate=float(np.mean([r["active_success_rate"] for r in entries])),
                    macro_fixed_success_rate=float(np.mean([r["fixed_success_rate"] for r in entries])),
                    macro_success_delta_pp=float(np.mean([r["success_delta_pp"] for r in entries])))

    return {"summary": aggregate(results), "by_cue": {k: aggregate(v) for k, v in groups.items()}, "tasks": results}


def compare(active, fixed):
    if "completed" in active or "completed" in fixed:
        raise ValueError("Resume partial evaluations before comparing them")
    if ("tasks" in active) != ("tasks" in fixed):
        raise ValueError("Cannot compare a suite with one task")
    if "tasks" in active:
        return suite_report(active["tasks"], fixed["tasks"])
    return compare_task(active, fixed)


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
    parser = argparse.ArgumentParser(prog="python -m scripts.evaluate", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="List task IDs, cue types, instructions and observation challenges")
    listing.add_argument("suite", nargs="?", choices=("core", "all"), default="all")
    show = commands.add_parser("describe", help="Validate the config and object entries without starting Isaac")
    show.add_argument("task")
    plan = commands.add_parser("plan", help="Print reproducible layout seeds by round without starting Isaac")
    smoke = commands.add_parser("check", help="Check selected layouts and their first observations and actions")
    run = commands.add_parser("run", help="Evaluate an external policy")
    for cmd in (plan, smoke, run):
        cmd.add_argument("task", help="A task ID, 'core' for a varied selection or 'all' for the full benchmark")
        cmd.add_argument("--seed", type=int, help="One experiment seed per run (benchmark 0, 1, 2, default 0)")
        count = cmd.add_mutually_exclusive_group()
        count.add_argument("--rounds", type=int, help=f"Distinct layouts per task and scene (default {DEFAULT_ROUNDS})")
        count.add_argument("--all-layouts", action="store_true", help="Use the full bank of verified layouts")
        count.add_argument("--seeds", nargs="+", type=int, help="Replay exact layout IDs in order, bypassing sampling")
    for cmd in (smoke, run):
        cmd.add_argument("--renderer-gpu", type=int, default=0, help="Physical Vulkan device index")
        cmd.add_argument("--scene-mode", choices=["clean", "random"], default="clean",
                         help="Use the fixed baseline or sample a reproducible environment per episode")
        cmd.add_argument("--scene-seeds", nargs="+", type=int,
                         help="Cross these scene seeds with every layout in random mode (default: 1 24 49)")
        cmd.add_argument("--measure-visibility", action="store_true",
                         help="Collect optional mesh pixel counts for tasks defining cue paths")
    run.add_argument("--policy", required=True, help="Zero-argument policy factory, e.g. my_model:Policy")
    run.add_argument("--fixed-camera", action="store_true", help="Hold the camera arm at its initial target")
    run.add_argument("--order-seed", type=int, help="Shuffle execution order after selecting rounds")
    run.add_argument("--output", type=Path, help="Save results to JSON and checkpoint completed episodes")
    run.add_argument("--resume", action="store_true", help="Resume a matching --output file from its .partial file")
    pair = commands.add_parser("compare", help="Compare active and fixed-camera JSON results by seed")
    pair.add_argument("active", type=Path)
    pair.add_argument("fixed", type=Path)
    args = parser.parse_args()
    if args.command == "compare":
        print(json.dumps(compare(read_report(args.active), read_report(args.fixed)), indent=2))
        return
    if args.command == "list":
        for name in list_tasks(args.suite):
            task = load_task(name, check_assets=False)
            config = task.config
            print(name, config.cue.kind, task.instruction_for(config.evaluation_seeds[0]), config.cue.description, sep="\t")
        return
    if args.command == "describe":
        print(load_task(args.task).config.model_dump_json(indent=2))
        return
    suite = args.task in ("core", "all")
    tasks = list_tasks(args.task) if suite else [args.task]
    configs = {name: load_task(name, check_assets=args.command != "plan").config for name in tasks}
    selection = dict(seed=args.seed, rounds=args.rounds, seeds=args.seeds, all_layouts=args.all_layouts)
    try:
        layouts = {name: select_layouts(name, cfg.evaluation_seeds, **selection) for name, cfg in configs.items()}
        if args.command == "plan":
            print(json.dumps(layouts, indent=2))
            return
        scene_order = scene_pool(args.scene_mode, args.scene_seeds)
    except ValueError as exc:
        parser.error(str(exc))
    for name, config in configs.items():
        if args.measure_visibility and not config.cue.paths:
            parser.error(f"{name} has no mesh visibility diagnostics. Use --measure-visibility on a supported task.")
    progress = None
    if args.command == "run":
        if args.seeds is not None and args.order_seed is not None:
            parser.error("--seeds specifies an exact order and cannot be combined with --order-seed")
        if args.resume and not args.output:
            parser.error("--resume requires --output")
        if args.output:
            settings = dict(policy=args.policy, fixed_camera=args.fixed_camera, **selection,
                            measure_visibility=args.measure_visibility, scene_order=scene_order,
                            order_seed=args.order_seed, environment=environment_settings(args.scene_mode, args.scene_seeds),
                            tasks={name: cfg.model_dump(mode="json") for name, cfg in configs.items()})
            progress = EpisodeLog(args.output, settings, resume=args.resume)
    with application(args.renderer_gpu), _without_evaluation_flags():
        policy = load_policy(args.policy) if args.command == "run" else None
        results = {}
        for name in tasks:
            with TaskEnv(name, fixed_camera=args.command == "run" and args.fixed_camera,
                         scene_mode=args.scene_mode,
                         measure_visibility=args.measure_visibility) as env:
                if args.command == "check":
                    check(env, layouts[name], args.scene_seeds)
                else:
                    report = evaluate(env, policy, **selection, scene_seeds=args.scene_seeds,
                                      order_seed=args.order_seed, progress=progress)
                    report["policy"] = args.policy
                    results[name] = report
        if args.command == "check":
            return
        result = suite_report(results) if suite else results[args.task]
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if progress:
            progress.finish(text)
        print(text, flush=True)


if __name__ == "__main__":
    main()
