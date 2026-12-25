"""Motor replay controls for identical placements with a different hidden state.

The positioning stream is held fixed locally in this test. Full RGB from the
initial cameras still goes through TaskEnv. This compares physical responses
to the same actions, without evaluating any vision or language policy.
"""

import argparse
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from env.seed import sample_xy
from env.simulation.runtime import application
from tasks.registry import task_class
from test.demos.runner import run_one
from test.layouts.poses import same_placement, settled_poses

# Hold the placement still while changing the bearing, sleeves, buried wood,
# or which of the two 6 mm stacks has an internal sliding surface.
PAIRS = {
    "load_device_stands": (1, 0),
    "inspect_casters": (0, 2),
    "find_album": (8, 1),
    "water_basil": (9, 0),
    "select_acrylic_sheet": (0, 1),
}


def acrylic_layers(poses):
    """Compare the same occupied volumes when one 6 mm solid trades sides with two 3 mm sheets."""
    frames = poses.copy()
    blank = frames.pop("/World/Blank")
    for layer, sign in (("Lower", -1), ("Upper", 1)):
        thin = frames.pop("/World/" + layer)
        half = blank.copy()
        half[:3, 3] += sign * 0.0015 * blank[:3, 2]
        left, right = sorted((thin, half), key=lambda frame: -frame[1, 3])
        frames["Left" + layer], frames["Right" + layer] = left, right
    return frames


def compare(name):
    reference, changed = PAIRS[name]
    task = task_class(name)
    module = import_module(task.__module__)
    plan = task.play_once
    starts = []

    def fixed_xy(_, *bounds):
        return sample_xy(reference, *bounds)

    def episode(seed, replay=None):
        def control(self, pilot):
            starts.append(settled_poses(pilot.env))
            if replay is None:
                plan(self, pilot)
            else:
                # The runner holds the same pose before and after each performance.
                for row in replay[len(pilot.history) :]:
                    pilot.step(L=row[:7], R=row[7:14], C=row[14:])
            inputs.append(np.asarray(pilot.history))

        inputs = []
        with TemporaryDirectory() as root, patch.object(task, "play_once", control):
            result = run_one(Path(root), name, seed, verbose=False, check_contacts=True)
        return result["success"], inputs[0]

    with patch.object(module, "sample_xy", fixed_xy):
        original, actions = episode(reference)
        repeated, copy = episode(changed, actions)
        adjusted, alternate = episode(changed)
    if name == "select_acrylic_sheet":
        starts = [acrylic_layers(s) for s in starts]
    assert all(same_placement(starts[0], s) for s in starts[1:]), (name, "unmatched pose")
    assert np.array_equal(actions, copy), (name, "motor commands changed in replay")
    assert original and not repeated and adjusted, (name, original, repeated, adjusted)
    n = min(len(actions), len(alternate))
    diff = np.flatnonzero(np.max(abs(actions[:n] - alternate[:n]), axis=1) > 1.0e-5)
    assert len(diff), (name, "missing response to the new evidence")
    print(
        name,
        "matched placement, original / replay / adjusted:",
        original,
        repeated,
        adjusted,
        "first changed command",
        int(diff[0]),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="*", help=", ".join(PAIRS))
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    if set(args.tasks) - PAIRS.keys():
        parser.error("Expected a task in " + ", ".join(PAIRS))
    with application(args.renderer_gpu):
        for name in args.tasks or PAIRS:
            compare(name)
