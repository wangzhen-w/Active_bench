"""X5 motor regression on stamp_carton, layout 0. The viewpoint and answer are scripted."""

import argparse
from contextlib import closing
from pathlib import Path

import numpy as np

from env.camera.observation import cue_pixels
from env.motion.motion import smoothstep
from env.robot.config import profile_path
from env.simulation.runtime import application
from env.task_env import TaskEnv
from tasks.core.base_task import body_pose
from test.demos.contacts import ArmContacts, enable_arm_reports
from test.gallery.render_task_views import save


def check(env, output):
    """Keep the stamp under load while only the empty hand can see the printed wall."""
    enable_arm_reports(env)
    obs, _ = env.reset(seed=0)
    assert set(obs["state"]) == {"left_arm", "right_arm"}
    assert all(q.shape == (7,) for q in obs["state"].values())
    assert set(obs["vision"]) == {"cam_head", "cam_left_wrist", "cam_right_wrist"}
    stamp = env._sim.scene.rigid_objects["/World/Stamp"]
    initial_z = body_pose(stamp)[2, 3]
    target = {k: np.zeros(7) for k in obs["state"]}

    def move(hand, goal, frames, settle=3):
        start = target[hand]
        for t in range(1, frames + settle + 1):
            target[hand] = start + smoothstep(t / frames) * (goal - start)
            frame, reward, done, truncated, info = env.step(target)
            assert not (reward or done or truncated or info), info
        return frame

    # Joint targets (radians, then opening) for this one X5 fixture. No object or camera teleports.
    above = [-.118631, 1.686641, 1.439524, -1.323679, 0., -.118631]
    stem = [-.118631, 1.731408, 1.199470, -1.038858, 0., -.118631]
    side = [-.144566, 1.460154, .423073, .149417, -1.287255, -.867637]
    over_box = [-.794821, 2.141954, 2.054966, -1.483809, 0., .775975]
    press = [-.794821, 2.132236, 1.948866, -1.387426, 0., .775975]
    opened, held = 43 / 88, 24.5 / 88
    with closing(ArmContacts(env)) as contacts:
        move("left_arm", np.r_[above, opened], 63)
        move("left_arm", np.r_[stem, opened], 26)
        move("left_arm", np.r_[stem, held], 9, 4)
        move("left_arm", np.r_[above, held], 25)
        assert all(not v["max_pixels"] for v in env._cameras.visibility.values())
        view = move("right_arm", np.r_[side, .86], 39, 9)
        assert body_pose(stamp)[2, 3] > initial_z + .06
        pixels = {name: cue_pixels(mask.get_data(), env.config.cue.paths)
                  for name, mask in env._cameras.annotators.items()}
        assert pixels["cam_head"] == pixels["cam_left_wrist"] == 0, pixels
        assert pixels["cam_right_wrist"] >= env.config.cue.min_pixels, pixels
        move("right_arm", np.zeros(7), 42)
        move("left_arm", np.r_[over_box, held], 46)
        move("left_arm", np.r_[press, held], 37, 8)
        move("left_arm", np.r_[over_box, held], 24)
        # Withdraw with the die still facing the printed side, exposing the impression.
        final = move("left_arm", np.r_[above[:5], above[5] + np.pi / 2, held], 41, 21)
        result = env.finish()
        contacts.check()
    assert result["success"], result
    assert result["head_travel_m"] == result["head_rotation_rad"] == 0.
    if output:
        output.mkdir(parents=True, exist_ok=True)
        for name, camera in view["vision"].items():
            save(output, name, camera["rgb"])
        save(output, "outcome", final["vision"]["cam_head"]["rgb"])
    print("OPEN pixels during lift", pixels, "stamp and contact checks passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--output", type=Path, help="Optional directory for synchronous RGB views")
    args = parser.parse_args()
    with application(args.renderer_gpu), TaskEnv(
        "stamp_carton", robot_config=profile_path("fixed_camera"), measure_visibility=True
    ) as env:
        check(env, args.output)
