"""Exercise paired layouts, scene resets and explicit submission on real Isaac observations."""

import argparse
import json

from env.scene.layout import select_layout
from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.episode_report import compare, suite_report
from scripts.evaluate import evaluate
from tasks.registry import list_tasks, load_task
from test.layouts.bank import seeds_for
from test.layouts.scenes import REFERENCE_SCENES


class ObserveOnce:
    """Small, common camera command followed by submission. No manipulation or answer labels."""

    def reset(self):
        self.seen = False

    def act(self, observation):
        assert set(observation) == {"instruction", "state", "vision"}
        assert all(set(v) == {"intrinsics", "rgb"} for v in observation["vision"].values())
        assert all(v["rgb"].shape == (480, 640, 3) for v in observation["vision"].values())
        if self.seen:
            return None
        self.seen = True
        command = {k: q.copy() for k, q in observation["state"].items()}
        command["camera_arm"][0] += .018
        return command


def run(name, fixed):
    # Reverse the schedule on the second pass so comparison must pair by both seeds.
    pool = list(REFERENCE_SCENES)
    if fixed:
        pool.reverse()
    with TaskEnv(name, fixed_camera=fixed, scene_mode="random") as env:
        report = evaluate(env, ObserveOnce(), seeds=seeds_for(env.task_name)[:1], scene_seeds=pool)
        episodes = report["episodes"]
        assert [e["scene"]["seed"] for e in episodes] == pool
        # Dedicated rooms and work surfaces can constrain room diversity.
        # The three reference seeds still exercise different skies in each room.
        assert len({e["scene"]["sky"] for e in episodes}) == len(pool)
        for episode in episodes:
            assert episode["steps"] == 1 and episode["policy_calls"] == 2
            assert episode["reason"] == "incomplete" and not episode["success"]
            assert episode["metrics"] and not episode["visibility"]
            scene = episode["scene"]
            room, choices, _, _ = select_layout(None, "random", scene["seed"], {}, env.config.scene_limits)
            assert scene["room"] == room, (name, scene["room"], room)
            for axis, expected in choices.items():
                assert scene[axis] == expected, (name, axis, scene[axis], expected)
            for axis, allowed in env.config.scene_limits.items():
                assert scene[axis] in allowed, (name, axis, scene[axis], allowed)
            print(name, report["camera"], scene["seed"], scene["table"], scene["lamps"],
                  "rotation (rad)", episode["head_rotation_rad"], flush=True)
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    names = [name for name in list_tasks() if load_task(name).config.scene_limits]
    with application(args.renderer_gpu):
        active, fixed = (suite_report({name: run(name, locked) for name in names}) for locked in (False, True))
        for name in names:
            motion = [suite["tasks"][name]["summary"]["mean_head_rotation_rad"] for suite in (active, fixed)]
            assert motion[0] > motion[1] + .005, motion
        result = compare(*(json.loads(json.dumps(s, allow_nan=False)) for s in (active, fixed)))
        assert result["summary"]["pairs"] == 3*len(names) and result["summary"]["macro_success_delta_pp"] == 0
        print("Paired random scene resets and submission passed", result["summary"], flush=True)
