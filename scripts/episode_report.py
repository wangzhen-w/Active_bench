"""Pair active and fixed runs and aggregate per-task results with equal weights."""

import numpy as np

from scripts.episode_plan import episode_key
from tasks.categories import CATEGORY_BY_CUE
from tasks.registry import list_tasks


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
    unknown = set(runs).difference(list_tasks())
    if unknown:
        raise ValueError(f"Unknown tasks in report: {', '.join(sorted(unknown))}")
    results = {}
    categories = {}
    cues = {}
    for name, report in runs.items():
        if report["task"] != name:
            raise ValueError(f"Incorrect task key for {name}")
        results[name] = compare_task(report, fixed[name]) if fixed is not None else report
        kind = report["task_config"]["cue"]["kind"]
        cues.setdefault(kind, []).append(name)
        categories.setdefault(CATEGORY_BY_CUE[kind], []).append(name)

    def aggregate(names):
        entries = [results[n] for n in names]
        if fixed is None:
            return dict(tasks=len(names), episodes=sum(len(r["episodes"]) for r in entries),
                        macro_success_rate=float(np.mean([r["summary"]["success_rate"] for r in entries])))
        return dict(tasks=len(names), pairs=sum(r["pairs"] for r in entries),
                    macro_active_success_rate=float(np.mean([r["active_success_rate"] for r in entries])),
                    macro_fixed_success_rate=float(np.mean([r["fixed_success_rate"] for r in entries])),
                    macro_success_delta_pp=float(np.mean([r["success_delta_pp"] for r in entries])))

    return {
        "summary": aggregate(results),
        "by_category": {key: aggregate(names) for key, names in categories.items()},
        "by_cue": {key: aggregate(names) for key, names in cues.items()},
        "tasks": results,
    }


def compare(active, fixed):
    if "completed" in active or "completed" in fixed:
        raise ValueError("Resume partial evaluations before comparing them")
    if ("tasks" in active) != ("tasks" in fixed):
        raise ValueError("Cannot compare a suite with one task")
    if "tasks" in active:
        return suite_report(active["tasks"], fixed["tasks"])
    return compare_task(active, fixed)
