"""Check the development bank or experiment rounds across four backgrounds without Kit."""

import argparse
from collections import Counter
import hashlib

from pxr import Usd

from env.robot.config import profile_path
from scripts.episode_plan import add_robot_options
from tasks.registry import list_tasks, load_task
from tasks.rounds import round_layouts
from test.layouts.bank import seeds_for
from test.layouts.poses import authored_poses, same_placement
from test.layouts.scenes import REFERENCE_SCENES, reference_stage


def episode_signature(stage, spec, seed, *, measure):
    """Capture all authored task changes, including variants, joints and initial poses."""
    layer = stage.GetSessionLayer()
    with Usd.EditContext(stage, layer):
        task = type(spec)(spec.config)
        task.setup(stage, seed=seed)
        for path in task.config.cue.paths:
            assert stage.GetPrimAtPath(path), f"Missing diagnostic path {path}"
        edits = layer.ExportToString()
        assert edits.strip() != "#usda 1.0", "Expected task objects in the session layer"
        signature = hashlib.sha256(edits.encode()).digest(), task.instruction
        poses = authored_poses(task.objects) if measure else None
    layer.Clear()
    return signature, poses


def schedules(name, experiments):
    if experiments is None:
        return [seeds_for(name)]
    batches = [round_layouts(name, run) for run in experiments]
    seeds = [seed for batch in batches for seed in batch]
    if len(seeds) != len(set(seeds)):
        raise ValueError(f"{name} has duplicate layout seeds across experiments")
    return batches


def check_task(name, spec, stage, batches, *, measure):
    """Check exact duplicates across runs and nearly identical placements within a run."""
    signatures = {}
    for seeds in batches:
        placements = {}
        for seed in seeds:
            signature, poses = episode_signature(stage, spec, seed, measure=measure)
            edits, goal = signature
            assert goal == spec.instruction_for(seed), f"Inconsistent goal for {name} {seed}"
            # Changing only the instruction does not change the physical scene.
            assert edits not in signatures, f"{name} has identical initial scenes for {signatures[edits]}, {seed}"
            signatures[edits] = seed
            if measure:
                for other, previous in placements.items():
                    assert not same_placement(poses, previous, position_mm=1.), (
                        name, "nearly identical starts", other, seed)
                placements[seed] = poses
            yield seed, signature


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-seeds", type=int, nargs="+",
                        help="Check public round plans together instead of the development bank")
    add_robot_options(parser)
    args = parser.parse_args()
    profile = profile_path(args.rig, args.robot)
    tasks = {name: load_task(name) for name in list_tasks()}
    batches = {name: schedules(name, args.experiment_seeds) for name in tasks}
    layouts = {}
    counts = Counter()
    for scene_seed in (None, *REFERENCE_SCENES):
        # Tasks with the same table and lights can share an immutable room and rig.
        stages = {}
        measure = scene_seed is None and args.experiment_seeds is not None
        for name, spec in tasks.items():
            limits = spec.config.scene_limits
            key = tuple((k, tuple(v)) for k, v in limits.items())
            if key not in stages:
                stage = reference_stage(scene_seed, limits, robot_config=profile)
                scene = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
                for axis, allowed in limits.items():
                    assert scene[axis] in allowed, (scene_seed, name, axis, allowed)
                stages[key] = stage
            for seed, signature in check_task(name, spec, stages[key], batches[name], measure=measure):
                previous = layouts.setdefault((name, seed), signature)
                assert previous == signature, f"{name} {seed} changed with scene {scene_seed}"
                counts[scene_seed] += 1
        print("scene", "clean" if scene_seed is None else scene_seed, counts[scene_seed], "layouts", flush=True)
    assert all(n == len(layouts) for n in counts.values())
    print(len(tasks), "tasks,", len(layouts), "layouts,", sum(counts.values()), "compositions verified")


if __name__ == "__main__":
    main()
