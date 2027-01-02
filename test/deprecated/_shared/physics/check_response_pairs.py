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
from tasks.core import base_task
from test.demos.catalog import CATALOG
from test.demos.replay import command
from test.demos.runner import Rehearsal, run_one


# These are evaluator-only perturbations. Use the same registered scene and seed for all three trials.
AXES = {
    "adjust_mudguard": "mudguard.side",
    "chill_unsealed_jar": "preserves.unsealed",
    "circle_date": "refills",
    "cool_cakes": "loaves",
    "fill_coffee_doser": "beans.feed",
    "fit_air_deflector": "duct.supply",
    "fit_polarizer": "filter.kind",
    "focus_projector": "focus.side",
    "hang_tool_caddy": "caddy.packed",
    "isolate_leak": "irrigation.seep",
    "light_display": "display.pairing",
    "lock_food_flask": "collar.index",
    "mark_wall_stud": "stud.centre",
    "match_rack_peg": "Rail.instance",
    "pack_tennis_ball": "tennis.fresh",
    "prepare_induction_hob": "pan.cap",
    "restack_loose_block": "tower.sanded",
    "restore_work_light": "fuse.link",
    "seat_box_latch": "box.stud",
    "serve_boiled_egg": "egg.cooked",
    "set_water_hardness": "tap.hardness",
    "slide_shuffle_puck": "puck.surface",
    "steady_chopping_board": "front.pad",
    "toast_bread": "toast.rate",
    "top_up_oil": "compressor.charge",
}


# Change these independently of the primary axis. A correct first reading can
# still leave the amount of adjustment, or the decision to stop, unresolved.
SECONDARY_AXES = {
    "fill_coffee_doser": "beans.brake",
    "focus_projector": "focus.cam",
    "toast_bread": "toast.start",
    "top_up_oil": "compressor.air_ml",
}


# A new location or connection changes the visible scene itself. These
# comparisons do not assume identical initial images or root transforms.
TARGET_AXES = {
    "connect_monitor_power": "monitor.socket",
    "play_claw_machine": "crane.seat",
    "recover_screw": "Nut.y",
    "unplug_mouse": "usb.connections",
}
PRIMARY_AXES = AXES | TARGET_AXES


@contextmanager
def other_answer(name, *, axis=None):
    """Change only the sampled physical property. Keep all unrelated streams untouched."""
    key = PRIMARY_AXES[name] if axis is None else axis
    changes = set()

    def choose(seed, axis, options):
        values = sorted(options)
        original = sample_choice(seed, axis, values)
        if axis != key:
            return original
        if axis in ("display.pairing", "refills"):
            # Every position in the permutation must change.
            replacement = original[1:] + original[:1]
        elif axis == "usb.connections":
            # Exchange mouse and keyboard leads without moving the webcam lead.
            replacement = tuple({"M": "K", "K": "M", "W": "W"}[k] for k in original)
        elif axis == "crane.seat":
            # Same column, different depth. The front view alone can mislead.
            replacement = original ^ 2
        elif axis in ("stud.centre", "toast.start"):
            replacement = values[0] if original >= (values[0]+values[-1])/2 else values[-1]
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
    if key in ("beans.feed", "beans.brake", "focus.cam", "compressor.air_ml", "Nut.y"):
        with patch.object(task, "sample_uniform", opposite_limit):
            yield
    else:
        # The rack's socket is selected when its USD asset is instantiated.
        with patch.object(task, "sample_choice", choose), patch.object(base_task, "sample_choice", choose):
            yield
    assert changes and all(a != b for a, b in changes), (name, key, changes)


def demonstrate(folder, name, seed):
    result = run_one(folder, name, seed, mode="probe", verbose=False, check_contacts=True)
    assert result["success"], (name, seed, result)
    info = json.loads((folder / "result.json").read_text())
    return info["instruction"], np.load(folder / "actions.npy", allow_pickle=False)


def compare(folder, name, seed, axis, instruction, original):
    with Rehearsal(name) as env:
        with other_answer(name, axis=axis):
            obs, _ = env.reset(seed=seed)
        assert obs["instruction"] == instruction and not env._task.check_success()
        for row in original:
            _, _, end, limit, result = env.step(command(row))
            if end or limit:
                break
        else:
            result = env.finish()
        assert not result["success"], (name, axis, "unchanged commands also succeeded", result)
    with other_answer(name, axis=axis):
        alternate, revised = demonstrate(folder, name, seed)
    assert alternate == instruction and not np.array_equal(original, revised)
    print(f"PAIR {name} {seed} {axis} replay {result['reason']} revised success", flush=True)


def check(name):
    seed = CATALOG[name]["seed"]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        instruction, original = demonstrate(root / "original", name, seed)
        compare(root / "alternate", name, seed, PRIMARY_AXES[name], instruction, original)
        if name in SECONDARY_AXES:
            compare(root / "independent", name, seed, SECONDARY_AXES[name], instruction, original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="*", help="Task names. By default run all registered pairs.")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    if unknown := set(args.tasks) - PRIMARY_AXES.keys():
        parser.error(f"No comparison defined for {sorted(unknown)}")
    with application(args.renderer_gpu):
        for task_name in args.tasks or PRIMARY_AXES:
            check(task_name)
