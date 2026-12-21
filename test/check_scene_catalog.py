"""Check the whole evaluation schedule without Kit. No rendering, trajectories or policy scoring."""

from collections import Counter
import hashlib

from pxr import Usd

from scripts.episode_plan import REFERENCE_SCENES
from tasks.registry import list_tasks, load_task
from test.test_reference_scenes import reference_stage


def episode_signature(stage, spec, seed):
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
    layer.Clear()
    return signature


def main():
    tasks = {name: load_task(name) for name in list_tasks()}
    layouts = {}
    counts = Counter()
    for scene_seed in (None, *REFERENCE_SCENES):
        # Tasks with the same table and lights can share an immutable room and rig.
        stages = {}
        for name, spec in tasks.items():
            limits = spec.config.scene_limits
            key = tuple((k, tuple(v)) for k, v in limits.items())
            if key not in stages:
                stage = reference_stage(scene_seed, limits)
                scene = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
                for axis, allowed in limits.items():
                    assert scene[axis] in allowed, (scene_seed, name, axis, allowed)
                stages[key] = stage
            placements = {}
            for layout_seed in spec.config.evaluation_seeds:
                signature = episode_signature(stages[key], spec, layout_seed)
                # A different instruction is not evidence that the physical scene changed.
                other = placements.setdefault(signature[0], layout_seed)
                assert other == layout_seed, f"{name} has identical initial scenes for layouts {other}, {layout_seed}"
                assert signature[1] == spec.instruction_for(layout_seed), f"Inconsistent goal for {name} {layout_seed}"
                previous = layouts.setdefault((name, layout_seed), signature)
                assert previous == signature, f"{name} {layout_seed} changed with scene {scene_seed}"
                counts[scene_seed] += 1
        print("scene", "clean" if scene_seed is None else scene_seed, counts[scene_seed], "layouts", flush=True)
    assert all(n == len(layouts) for n in counts.values())
    print(len(tasks), "tasks,", len(layouts), "layouts,", sum(counts.values()), "compositions verified")


if __name__ == "__main__":
    main()
