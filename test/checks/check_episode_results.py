"""Two-frame integration check for real task metrics, action chunks and result files."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from env.robot.config import DEFAULT_ROBOT_CONFIG, load_config, profile_path
from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.episode_log import EpisodeLog
from scripts.episode_plan import add_robot_options
from scripts.episode_report import suite_report
from scripts.evaluate import environment_settings, evaluate
from tasks.registry import list_tasks
from test.layouts.bank import seeds_for


class Hold:
    def __init__(self, space):
        self.space = space

    def reset(self):
        self.calls = 0

    def act(self, obs):
        assert set(obs) == {"instruction", "state", "vision"}
        assert obs["state"].keys() == self.space.spaces.keys()
        assert set(obs["vision"]) == {"cam_head", "cam_left_wrist", "cam_right_wrist"}
        assert all(set(v) == {"intrinsics", "rgb"} for v in obs["vision"].values())
        self.calls += 1
        target = {k: np.clip(q, self.space[k].low, self.space[k].high) for k, q in obs["state"].items()}
        return [target] * 3


def check(folder, robot_config=DEFAULT_ROBOT_CONFIG):
    path = folder / "trial.json"
    profile = load_config(robot_config)
    settings = dict(environment=environment_settings(robot_profile=profile), fixed_camera=True)
    log = EpisodeLog(path, settings, resume=False)
    reports = {}
    for name in list_tasks():
        with TaskEnv(name, robot_config=robot_config, fixed_camera=profile.fixed_camera is None) as env:
            assert env.fixed_camera and env.action_space.spaces.keys() == profile.robots.keys()
            # Change only this test's in-memory budget. These are deliberately unfinished tasks.
            env.config.max_steps = 2
            seeds = seeds_for(env.task_name)[:1]
            hold = Hold(env.action_space)
            report = evaluate(env, hold, seeds=seeds, progress=log)
            episode, = report["episodes"]
            assert episode["reason"] == "timeout" and episode["steps"] == 2 and not episode["success"]
            assert episode["policy_calls"] == hold.calls == 1 and episode["metrics"]
            if profile.fixed_camera:
                assert episode["head_travel_m"] == episode["head_rotation_rad"] == 0.
            assert not episode["visibility"] and report["summary"]["head_visibility_rate"] is None
            assert report["environment"] == settings["environment"]
            assert episode["seed"] == seeds[0] and episode["round"] == 0
            reports[name] = report
            progress = EpisodeLog(path, settings, resume=True)
            restored = evaluate(env, hold, seeds=seeds, progress=progress)
            assert restored == report
            print("Result round trip passed", name, flush=True)
    suite = suite_report(reports)
    log.finish(json.dumps(suite, allow_nan=False))
    assert json.loads(path.read_text()) == suite and not log.partial.exists()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    add_robot_options(parser)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu), TemporaryDirectory() as folder:
        check(Path(folder), profile_path(args.rig, args.robot))
