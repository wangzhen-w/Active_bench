"""Check post-settle placements and layout replay using real clean observations."""

import argparse
from pathlib import Path

from env.simulation.runtime import application
from env.task_env import TaskEnv
from tasks.registry import SUITES, list_tasks, load_task
from tasks.rounds import DEFAULT_ROUNDS, round_layouts
from test.layouts.bank import DEVELOPMENT_ROUNDS, development_layouts
from test.layouts.poses import same_placement, settled_poses


def check(name, seed, rounds, output=None, *, experiment=False):
    task = load_task(name)
    schedule = round_layouts if experiment else development_layouts
    layouts = schedule(name, seed, rounds)

    def reset_round(env, index):
        if experiment:
            return env.reset(seed=seed, options={"round": index})
        # Development seeds are resolved here so TaskEnv never needs the bank.
        return env.reset(seed=development_layouts(name, seed, index + 1)[index])

    poses, captures, replays = [], [], []
    if output is not None:
        from test.gallery.round_gallery import capture, write_records
    with TaskEnv(name, scene_mode="clean") as env:
        for index, layout in enumerate(layouts):
            obs, info = reset_round(env, index)
            assert not info and env._task.seed == layout
            assert env.scene["mode"] == "clean" and not env._task.check_success()
            assert obs["instruction"] == task.instruction_for(layout)
            assert set(obs) == {"instruction", "state", "vision"}
            assert set(obs["vision"]) == {"cam_head", "cam_left_wrist", "cam_right_wrist"}
            current = settled_poses(env)
            for earlier, previous in enumerate(poses):
                assert not same_placement(current, previous), (name, "repeated placement", earlier, index)
            poses.append(current)
            if output is not None:
                captures.append(capture(output, name, seed, index, layout, obs, current, env._task.objects,
                                        experiment=experiment))
        # A development round is addressed through the bank, never via TaskEnv's public schedule.
        by_round = dict(seed=seed, options={"round": 0}) if experiment else dict(development_seed=seed, round=0)
        for request in (dict(seed=layouts[0]), by_round):
            if "development_seed" in request:
                obs, info = reset_round(env, request["round"])
            else:
                obs, info = env.reset(**request)
            assert not info and env._task.seed == layouts[0]
            assert obs["instruction"] == task.instruction_for(layouts[0])
            replay = settled_poses(env)
            assert same_placement(replay, poses[0]), (name, "replay mismatch", request)
            if output is not None:
                replays.append((request, replay))
    if output is not None:
        write_records(output / name, captures, poses[0], replays)
    print(name, len(poses), "unique settled layouts, both replays matched", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", help=f"Task ID or suite ({', '.join(SUITES)})")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--rounds", type=int)
    parser.add_argument("--experiment", action="store_true", help="Use the public round plan instead of the development bank")
    parser.add_argument("--output", type=Path, help="Save original head frames, poses and a local comparison page")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    names = list_tasks(args.task) if args.task in SUITES else [args.task]
    default = DEFAULT_ROUNDS if args.experiment else DEVELOPMENT_ROUNDS
    rounds = default if args.rounds is None else args.rounds
    with application(args.renderer_gpu):
        for name in names:
            check(name, args.seed, rounds, args.output, experiment=args.experiment)
        if args.output is not None:
            from test.gallery.round_gallery import build

            build(args.output, names)
