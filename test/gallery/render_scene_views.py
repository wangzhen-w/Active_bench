"""Render room overviews and fixed-lens reflection studies from actual benchmark resets."""

import argparse
import json
from pathlib import Path

import numpy as np
import yaml

from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.episode_plan import start
from test.gallery.render_task_views import aim, save
from test.layouts.bank import seeds_for
from test.layouts.scenes import REFERENCE_SCENES

# Include the standard evaluation scenes and examples of every other tabletop finish and shape.
ROOMS = {
    None: "insert_usb",
    1: "connect_monitor_power",
    24: "set_dosing_volume",
    49: "serve_tea_tin",
    13: "balance_scale",
    22: "set_timer_dial",
    7: "recover_remote",
    5: "hang_picture",
    11: "unplug_fan",
}
# In each triple, only the exterior light changes. These are real scene seeds,
# in overcast / cloudy / sunny order. Keep the layout within each room fixed.
DAYLIGHT = {
    "maker_workshop": ("insert_usb", (None, 1538, 1533)),
    "inspection_lab": ("set_dosing_volume", (415, 24, 577)),
    "pantry_studio": ("serve_tea_tin", (49, 2394, 4722)),
}
ROOM_CAMERAS = {
    "maker_workshop": ((-1.77, -1.22, 1.56), (.27, .08, 1.06)),
    "pantry_studio": ((-1.45, -1.50, 1.55), (.70, .36, 1.04)),
    "inspection_lab": ((-1.53, -1.23, 1.53), (.90, .24, 1.08)),
}
# Use a front view for freestanding fixtures and a high view for their support.
COUNTER_CAMERAS = {
    "hang_picture": (
        ((-1.44, -.56, 1.92), (-.10, .0, 1.03)),
        ((-.76, .93, 1.86), (-.14, .0, 1.04)),
    ),
    "unplug_fan": (
        ((-1.22, -.88, 1.88), (.085, .0, .73)),
        ((1.24, .97, 1.88), (.025, .0, .80)),
    ),
}
# These open-loop camera joint targets are common to every answer and lighting setup
# in each study. Both manipulation arms hold their initial targets. No object poses,
# segmentation, rewards or external planning calls enter the motion.
FORWARD = (0., 1.005310, -.838532, 0., .541022, 0.)
KEYFRAMES = {
    "set_audio_mix": (FORWARD, (.239957, 2.218858, -1.079094, -.415102, .671218, .592327)),
    "pack_spare_battery": (FORWARD, (.376893, 2.256069, -.125975, .249718, -1.087440, .190138)),
    "mark_surface_defect": (FORWARD, (-.0111634, 2.3718878, -.7822808, -.0121507, -.645673, .001269)),
    # The plan sits above the deck. Match the reading stop used by the camera
    # arm in this task, keeping both rows and the chimney inside the frame.
    "build_card_house": (FORWARD, (-.0112874, 2.5812418, -.8598866, -.0101222, -.5584819, -.0013473)),
}


def lens_pose(env):
    return env._cameras.poses["cam_head"]() @ np.diag([1., -1., -1., 1.])


def move_camera(env, obs, name, path, video):
    """Use regular 25 Hz observations for both comparisons. Never teleport a camera here."""
    import subprocess

    action = {k: np.clip(q, env.action_space[k].low, env.action_space[k].high)
              for k, q in obs["state"].items()}
    views, trajectory, frames = {}, [], []
    milestones = {"cam_head": 0}

    def capture(obs):
        actual = obs["state"]["camera_arm"]
        trajectory.append({"target_rad": action["camera_arm"].tolist(), "measured_rad": actual.tolist()})
        if video:
            frames.append(obs["vision"]["cam_head"]["rgb"].tobytes())

    capture(obs)
    for label, goal, duration in zip(("translate", "cue"), KEYFRAMES[name], (24, 52)):
        begin = action["camera_arm"].copy()
        for t in range(1, duration+13):
            u = min(1., t/duration)
            action["camera_arm"] = begin + (u*u*(3-2*u)) * (np.array(goal)-begin)
            obs, reward, done, truncated, info = env.step(action)
            if reward or done or truncated or info:
                raise RuntimeError(f"Episode ended during {label}: {info}")
            capture(obs)
        save(path, label, obs["vision"]["cam_head"]["rgb"])
        views[label] = lens_pose(env)
        milestones[label] = len(trajectory)-1
        error = float(np.max(np.abs(obs["state"]["camera_arm"]-goal)))
        print(label, "max joint error (rad)", round(error, 6),
              "eye (m)", np.round(views[label][:3, 3], 4), flush=True)
        if error > .012:
            raise RuntimeError(f"{label} missed its camera target by {error} rad")
    if video:
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-s:v", "640x480", "-framerate", str(round(1/env.dt)), "-i", "-",
                        "-an", "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p", "-crf", "15",
                        "-movflags", "+faststart", str(path/"motion.mp4")], input=b"".join(frames), check=True)
    return views, dict(control_period_s=env.dt, frames=milestones, camera_arm=trajectory, video=video)


def look_at(eye, target):
    z = np.subtract(eye, target, dtype=float)
    z /= np.linalg.norm(z)
    x = np.cross([0., 0., 1.], z)
    x /= np.linalg.norm(x)
    pose = np.eye(4)
    pose[:3, :3] = np.array([x, np.cross(z, x), z]).T
    pose[:3, 3] = eye
    return pose


def study_id(scene_seed, name=None):
    tag = "clean" if scene_seed is None else f"random_{scene_seed}"
    return f"{name}_{tag}" if name else f"room_{tag}"


def studies():
    for scene, task in ROOMS.items():
        yield study_id(scene), scene, task, "room"
    for task in KEYFRAMES:
        for scene in (None, *REFERENCE_SCENES):
            yield study_id(scene, task), scene, task, "reflection"


def daylight_studies():
    for task, seeds in DAYLIGHT.values():
        for seed in seeds:
            yield study_id(seed), seed, task, "room"


def render(path, scene_seed, name, study_type, spec, video):
    path.mkdir(exist_ok=True, parents=True)
    mode = "clean" if scene_seed is None else "random"
    with TaskEnv(name, scene_mode=mode) as env:
        seed = spec["seed"]
        obs, info = start(env, seed, scene_seed)
        assert not info and env.scene.get("seed") == scene_seed and seed in seeds_for(env.task_name)
        head = obs["vision"]["cam_head"]
        original = lens_pose(env)
        motion = None
        save(path, "cam_head", head["rgb"])
        if study_type == "room":
            if name in COUNTER_CAMERAS:
                front, back = COUNTER_CAMERAS[name]
            else:
                front = ROOM_CAMERAS[env.scene["room"]]
                back = ((1.53, 1.50, 1.62), (-.52, .10, 1.14))
            views = {"overview": look_at(*front), "reverse": look_at(*back)}
            for label, pose in views.items():
                save(path, label, aim(env, pose))
        else:
            views, motion = move_camera(env, obs, name, path, video)
        actual = env._cameras.sensors["cam_head"].get_intrinsics_matrix()
        np.testing.assert_allclose(actual, head["intrinsics"], atol=1e-5)
        record = dict(task=name, seed=seed, title=spec["title"], study=study_type, scene=env.scene, motion=motion,
                      intrinsics=head["intrinsics"].tolist(),
                      world_from_lens_usd={k: v.tolist() for k, v in {"cam_head": original, **views}.items()})
        (path / "views.json").write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                                         encoding="utf-8")
        print("Rendered", path.name, name, seed, env.scene["room"], env.scene["lamps"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--studies", nargs="+", choices=[s[0] for s in studies()])
    group.add_argument("--daylight", action="store_true", help="Compare all nine room-specific daylight maps")
    parser.add_argument("--video", action="store_true", help="Also encode each reflection study with FFmpeg")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    specs = yaml.safe_load(Path(__file__).with_name("task_views.yaml").read_text(encoding="utf-8"))
    with application(args.renderer_gpu):
        for label, scene, name, kind in (daylight_studies() if args.daylight else studies()):
            if args.studies is None or label in args.studies:
                render(args.output / label, scene, name, kind, specs[name], args.video)
