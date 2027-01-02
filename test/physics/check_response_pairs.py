"""Change one physical condition, keeping the instruction and unrelated placements fixed."""

import argparse
from contextlib import contextmanager
from importlib import import_module
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from env.seed import sample_choice, sample_uniform
from env.simulation.runtime import application
from test.demos.catalog import CATALOG
from test.demos.replay import command
from test.demos.runner import Rehearsal, run_one


# A new location or connection changes the visible scene itself. These
# comparisons do not assume identical initial images or root transforms.
TARGET_AXES = {
    "connect_monitor_power": "monitor.socket",
    "play_claw_machine": "crane.seat",
    "recover_screw": "Nut.y",
    "unplug_mouse": "usb.connections",
}


@contextmanager
def other_answer(name):
    """Change only the sampled physical property. Keep all unrelated streams untouched."""
    key = TARGET_AXES[name]
    changes = set()

    def choose(seed, axis, options):
        values = sorted(options)
        original = sample_choice(seed, axis, values)
        if axis != key:
            return original
        if axis == "usb.connections":
            # Exchange mouse and keyboard leads without moving the webcam lead.
            replacement = tuple({"M": "K", "K": "M", "W": "W"}[k] for k in original)
        elif axis == "crane.seat":
            # Same column, different depth. The front view alone can mislead.
            replacement = original ^ 2
        else:
            replacement = values[(values.index(original)+1) % len(values)]
        changes.add((original, replacement))
        return replacement

    def opposite_limit(seed, axis, lo, hi):
        original = sample_uniform(seed, axis, lo, hi)
        if axis != key:
            return original
        replacement = hi if original < .5*(lo+hi) else lo
        changes.add((original, replacement))
        return replacement

    task = import_module("tasks.definitions."+name)
    if key == "Nut.y":
        with patch.object(task, "sample_uniform", opposite_limit):
            yield
    else:
        with patch.object(task, "sample_choice", choose):
            yield
    assert changes and all(a != b for a, b in changes), (name, key, changes)


def demonstrate(folder, name, seed):
    result = run_one(folder, name, seed, mode="probe", verbose=False, check_contacts=True)
    assert result["success"], (name, seed, result)
    info = json.loads((folder / "result.json").read_text())
    return info["instruction"], np.load(folder / "actions.npy", allow_pickle=False)


def compare(folder, name, seed, instruction, original):
    axis = TARGET_AXES[name]
    with Rehearsal(name) as env:
        with other_answer(name):
            obs, _ = env.reset(seed=seed)
        assert obs["instruction"] == instruction and not env._task.check_success()
        for row in original:
            _, _, end, limit, result = env.step(command(row))
            if end or limit:
                break
        else:
            result = env.finish()
        assert not result["success"], (name, axis, "unchanged commands also succeeded", result)
    with other_answer(name):
        alternate, revised = demonstrate(folder, name, seed)
    assert alternate == instruction and not np.array_equal(original, revised)
    print(f"PAIR {name} {seed} {axis} replay {result['reason']} revised success", flush=True)


def check(name):
    seed = CATALOG[name]["seed"]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        instruction, original = demonstrate(root / "original", name, seed)
        compare(root / "alternate", name, seed, instruction, original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="*", help="Task names. By default run all registered pairs.")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    if unknown := set(args.tasks) - TARGET_AXES.keys():
        parser.error(f"No comparison defined for {sorted(unknown)}")
    with application(args.renderer_gpu):
        for task_name in args.tasks or TARGET_AXES:
            check(task_name)
