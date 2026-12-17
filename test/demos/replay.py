"""Replay recorded motor commands in a fresh evaluation environment, without the film camera or IK."""

import argparse
import json
from pathlib import Path

import numpy as np

from env.simulation.runtime import application
from env.task_env import TaskEnv
from test.demos.catalog import CATALOG
from test.demos.compat import digest


def command(row):
    return {"left_arm": row[:7], "right_arm": row[7:14], "camera_arm": row[14:]}


def measured(obs):
    return np.concatenate([obs["state"][k] for k in ("left_arm", "right_arm", "camera_arm")])


def run(episode, *, layout=None):
    """Only the pre-recorded targets are submitted. Compare measurements after execution."""
    task, expected_seed = layout if layout is not None else (episode.name, CATALOG[episode.name]["seed"])
    record = json.loads((episode / "result.json").read_text())
    actions = np.load(episode / "actions.npy", allow_pickle=False)
    seed, scene = record["seed"], record["scene"].get("seed")
    if (record["task"], seed, scene) != (task, expected_seed, None):
        raise ValueError(f"Check the saved task, layout and scene in {episode}")
    if actions.shape != (record["frames"] - 1, 20) or not len(actions):
        raise ValueError(f"Expected one action per control step in {episode}")
    with TaskEnv(task) as env:
        obs, _ = env.reset(seed=seed)
        if obs["instruction"] != record["instruction"] or env.dt != record["time_step"]:
            raise ValueError(f"Recording does not match the configured task {task}")
        states = [measured(obs)]
        for row in actions:
            obs, _, terminated, truncated, info = env.step(command(row))
            states.append(measured(obs))
            if terminated or truncated:
                break
        else:
            info = env.finish()
    with np.load(episode / "trace.npz", allow_pickle=False) as data:
        original = data["state"]
    if original.shape != (len(actions) + 1, 20):
        raise ValueError(f"Expected a measured state per recorded frame in {episode}")
    difference = np.abs(original[: len(states)] - np.stack(states))
    return dict(
        task=task,
        seed=seed,
        scene_seed=scene,
        actions_sha256=digest(episode / "actions.npy"),
        recorded_steps=len(actions),
        replay_steps=len(states) - 1,
        success=bool(info["success"]) and info["steps"] == len(actions) == len(states) - 1,
        reason=info["reason"],
        max_joint_difference_rad=float(np.delete(difference, [6, 13], axis=1).max()),
        max_opening_difference=float(difference[:, [6, 13]].max()),
        metrics=info["metrics"],
    )


if __name__ == "__main__":
    from test.demos.runner import layouts, take_dir

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Gallery containing the recordings")
    parser.add_argument("tasks", nargs="*", help="One or more task names, default all")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--seed", type=int, help="Replay an explicitly selected recording")
    selection.add_argument("--all-layouts", action="store_true", help="Replay all registered layouts")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    tasks = list(CATALOG) if not args.tasks or args.tasks == ["all"] else args.tasks
    if len(set(tasks)) != len(tasks) or not set(tasks) <= CATALOG.keys():
        parser.error("Expected a list of unique demonstration names or all")
    root = args.folder.resolve()
    standalone = args.seed is not None or args.all_layouts
    try:
        cases = layouts(tasks, seed=args.seed, all_layouts=args.all_layouts)
    except ValueError as error:
        parser.error(str(error))
    if not standalone:
        (root / "replay").mkdir(exist_ok=True)
    failed = []
    with application(args.renderer_gpu):
        for name, seed in cases:
            if standalone:
                episode = take_dir(root, name, seed)
                report = run(episode, layout=(name, seed))
                target = episode / "replay.json"
            else:
                report = run(root / "episodes" / name)
                target = root / "replay" / (name + ".json")
            temp = target.with_suffix(".json.part")
            temp.write_text(
                json.dumps(report, indent=2, allow_nan=False, default=lambda x: x.tolist()) + "\n"
            )
            temp.replace(target)
            print(
                "REPLAY",
                name, "seed", seed,
                report["reason"],
                report["replay_steps"],
                "steps, max joint difference",
                report["max_joint_difference_rad"],
                "rad",
                flush=True,
            )
            if not report["success"]:
                failed.append(f"{name} seed {seed}")
    if failed:
        raise RuntimeError(f"Replay differs from the recorded outcome for {', '.join(failed)}")
