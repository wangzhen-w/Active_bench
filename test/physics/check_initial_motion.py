"""Measure motion after reset during the first second of a stationary robot hold."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.settling import motion_mm
from tasks.rounds import round_layouts
from test.demos.driver import Pilot
from test.demos.runner import Rehearsal
from test.layouts.bank import seeds_for
from test.layouts.poses import settled_poses

TASKS = ("play_claw_machine", "steady_monitor_riser", "connect_monitor_power",
         "unplug_mouse", "recover_screw")


def radii_mm(stage, paths):
    """Include the motion of the ends of rotating parts, even if the origins stay still."""
    from pxr import UsdGeom

    # The continuous cable surfaces hide the individual link
    # jackets. Their original bounds still describe the mass in motion.
    cache = UsdGeom.BBoxCache(0., [UsdGeom.Tokens.default_, UsdGeom.Tokens.render],
                              useExtentsHint=False, ignoreVisibility=True)
    radii = []
    for path in paths:
        box = cache.ComputeUntransformedBound(stage.GetPrimAtPath(path)).ComputeAlignedRange()
        if box.IsEmpty():
            raise ValueError(f"No bounds for {path}")
        half = np.maximum(np.abs(box.GetMin()), np.abs(box.GetMax()))
        radii.append(np.linalg.norm(half) * 1000)
    return np.array(radii)


def check(name, seed):
    with Rehearsal(name) as env:
        initial, _ = env.reset(seed=seed)
        pilot = Pilot(env, initial, verbose=False)
        poses = settled_poses(env)
        paths = list(poses)
        start = np.stack(list(poses.values()))
        radii = radii_mm(env._stage, paths)
        travel = np.zeros(len(paths))
        for _ in range(round(1 / env.dt)):
            pilot.step()
            current = settled_poses(env)
            matrices = np.stack([current[path] for path in paths])
            travel = np.maximum(travel, motion_mm(start, matrices, radii))
        path = paths[travel.argmax()]
        print(name, seed, len(paths), "bodies", path, f"{travel.max():.5f} mm", flush=True)
        # A quarter millimetre at the home view is well under one pixel.
        if not np.isfinite(travel).all() or travel.max() > .25:
            raise AssertionError(f"{name} seed {seed}: {path} moved after reset")


def layouts_for(name, *, all_layouts, experiment_seeds):
    if all_layouts:
        yield from seeds_for(name)
    elif not experiment_seeds:
        yield seeds_for(name)[0]
    for experiment in experiment_seeds:
        yield from round_layouts(name, experiment)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="*", default=TASKS)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--all-layouts", action="store_true", help="Check all development layouts")
    parser.add_argument("--experiment-seeds", type=int, nargs="+", default=[],
                        help="Check each complete experiment plan. Combine with --all-layouts to include development.")
    args = parser.parse_args()
    with application(args.renderer_gpu):
        for task in args.tasks:
            for layout in layouts_for(task, all_layouts=args.all_layouts, experiment_seeds=args.experiment_seeds):
                check(task, layout)
