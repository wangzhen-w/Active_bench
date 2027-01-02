"""Verify successful episodes, joint tracking, camera motion and both uncut H.264 streams."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np
from scipy.spatial.transform import Rotation

from env.scene.config import load_config
from tasks.registry import load_task
from test.demos.catalog import CATALOG, frames_per_step, moments
from test.demos.contacts import check_report
from test.demos.views import MAX_ROLL_DEG, load_views, peak_roll_deg, samples
from test.layouts.bank import seeds_for


def probe(path, w, h, n, fps):
    data = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-threads",
                "2",
                "-select_streams",
                "v",
                "-show_frames",
                "-show_entries",
                "stream=codec_name,width,height,pix_fmt,avg_frame_rate,duration:frame=best_effort_timestamp_time",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    (stream,) = data["streams"]
    if (stream["width"], stream["height"], stream["codec_name"], stream["pix_fmt"]) != (
        w,
        h,
        "h264",
        "yuv420p",
    ):
        raise ValueError(f"Unexpected stream in {path}")
    stamps = [float(f["best_effort_timestamp_time"]) for f in data["frames"]]
    if len(stamps) != n or not np.allclose(stamps, np.arange(n) / fps, atol=0.0001, rtol=0):
        raise ValueError(f"Missing or retimed frame in {path}")
    if stream["avg_frame_rate"] != f"{fps}/1" or abs(float(stream["duration"]) - n / fps) > 0.001:
        raise ValueError(f"Unexpected frame rate or duration for {path}")
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-threads",
            "1",
            "-i",
            str(path),
            "-map",
            "0:v",
            "-f",
            "null",
            "-",
        ],
        check=True,
    )


def final_view(poses, fps):
    """Last continuous interval within 0.1 mm and 0.05 degrees of the submitted view."""
    distance = np.linalg.norm(poses[:, :3, 3] - poses[-1, :3, 3], axis=1) * 1000
    relative = poses[:, :3, :3] @ poses[-1, :3, :3].T
    turn = np.degrees(Rotation.from_matrix(relative).magnitude())
    outside = np.flatnonzero((distance > 0.1) | (turn > 0.05))
    first = int(outside[-1]) + 1 if outside.size else 0
    return dict(
        first_frame=first,
        start_s=first / fps,
        duration_s=(len(poses) - first - 1) / fps,
        max_distance_mm=float(distance[first:].max()),
        max_turn_deg=float(turn[first:].max()),
    )


def _increments(poses):
    r = poses[:, :3, :3]
    travel = np.linalg.norm(np.diff(poses[:, :3, 3], axis=0), axis=1)
    rotation = Rotation.from_matrix(r[:-1].swapaxes(1, 2) @ r[1:]).magnitude()
    return travel, rotation


def motion(actions, state, poses, fps, stride=1):
    """Measure recorded motion, including lead/lag of the physical arm relative to commands."""
    n = len(state)
    if (n < 2 or (n - 1) % stride or actions.shape != ((n - 1) // stride, 20)
            or state.shape != (n, 20) or poses.shape != (n, 4, 4)):
        raise ValueError("Incomplete action, state or camera trace")
    if not all(np.isfinite(a).all() for a in (actions, state, poses)):
        raise ValueError("Non-finite trajectory")
    r = poses[:, :3, :3]
    if not (
        np.allclose(poses[:, 3], [0, 0, 0, 1])
        and np.allclose(r @ r.swapaxes(1, 2), np.eye(3), atol=5e-5)
        and np.allclose(np.linalg.det(r), 1.0, atol=5e-5)
    ):
        raise ValueError("Invalid rigid transform")
    roll = peak_roll_deg(r)
    travel, rotation = _increments(poses)
    # Compare peak speeds at video rate, but integrate travel between policy observations.
    path, turn = _increments(poses[::stride]) if stride > 1 else (travel, rotation)
    speed = float(np.degrees(rotation).max() * fps)
    # Gripper commands describe the desired opening. Physical contact stops the
    # fingers short of that target, so only compare actuated arm joints here.
    errors = np.max(np.abs(actions - state[stride::stride]), axis=0)
    camera = errors[14:].max()
    arm = max(errors[:6].max(), errors[7:13].max())
    if np.any(r[:, 2, 1] <= 0) or roll > MAX_ROLL_DEG or speed > 75.0:
        raise ValueError(f"Review camera motion. Roll {roll:.2f} deg, rotation speed {speed:.2f} deg/s")
    if camera > 0.01 or arm > 0.04:
        raise ValueError(f"Review tracking errors. Camera {camera:.4f} rad, working arm {arm:.4f} rad")
    return dict(
        roll_deg=float(roll),
        min_up_z=float(r[:, 2, 1].min()),
        final_view=final_view(poses, fps),
        travel_m=float(path.sum()),
        rotation_rad=float(turn.sum()),
        max_speed_m_s=float(travel.max() * fps),
        max_turn_deg_s=speed,
        camera_error_rad=float(camera),
        arm_error_rad=float(arm),
    )


def check_path(camera_actions, record):
    """Compare the complete saved targets with the camera plan in this source tree."""
    task = record["task"]
    dt = record["time_step"]
    marks = record["phases"]
    expected = np.tile(camera_actions[0], (len(camera_actions), 1))
    cursor = round(0.4 / dt)
    views = load_views(task, record.get("seed"))
    if not record["views"]:
        raise ValueError(f"{task}: missing head movements")
    for start, tag in record["views"]:
        if start < cursor:
            raise ValueError(f"{task}: overlapping camera segments at {tag}")
        segment = views[tag]
        steps = round(segment["t"] / dt)
        cursor = start + steps
        if cursor > len(expected):
            raise ValueError(f"{task}: unfinished camera path at {tag}")
        q = samples(np.array([expected[start - 1], *segment["q"]]), steps)
        expected[start:cursor] = q
        expected[cursor:] = q[-1]
        if not segment.get("track"):
            cursor += round(segment.get("linger", 0.52) / dt)
            if [cursor, tag] not in marks:
                raise ValueError(f"{task}: inconsistent phase at {tag}")
    if cursor > len(expected) or not np.allclose(expected, camera_actions, rtol=0, atol=1e-7):
        raise ValueError(f"{task}: camera commands differ from paths.json")


def check_trace(root, record):
    actions = np.load(root / "actions.npy", allow_pickle=False)
    with np.load(root / "trace.npz", allow_pickle=False) as data:
        if len(data["state"]) != record["frames"]:
            raise ValueError(f"{root}: number of states differs from number of frames")
        stats = motion(actions, data["state"], data["world_from_lens_usd"], record["fps"], frames_per_step(record))
    check_path(actions[:, 14:], record)
    result = record["result"]
    if not (
        np.isclose(stats["roll_deg"], record["max_abs_roll_deg"])
        and np.isclose(stats["min_up_z"], record["min_up_z"])
        and np.isclose(stats["travel_m"], result["head_travel_m"], atol=2e-5)
        and np.isclose(stats["rotation_rad"], result["head_rotation_rad"], atol=2e-5)
        and stats["travel_m"] > 0.01
        and stats["rotation_rad"] > 0.01
    ):
        raise ValueError(f"{root}: head motion inconsistent with episode")
    return stats


def check_phone(root, record):
    """The phone is a filming device. Only the shutter task publishes its images."""
    from PIL import Image

    phone = record.get("phone_frames", {})
    stride = frames_per_step(record)
    phases = {tag: step * stride for step, tag in record["phases"]}
    if not (
        {"framed", "ready", "take photo"} <= phases.keys()
        and set(phone) == {"initial", "framed", "exposure"}
        and all(type(frame) is int for frame in phone.values())
        and phone["initial"] == 0 < phone["framed"] == phases["framed"]
        and phone["framed"] < phases["ready"] < phone["exposure"] <= phases["take photo"]
    ):
        raise ValueError("Phone images do not match the shutter sequence")
    for tag in phone:
        with Image.open(root / f"phone_{tag}.png") as still:
            if still.mode != "RGB" or still.size != (900, 1200):
                raise ValueError(f"Unexpected phone image at {tag}")
            still.verify()


def check(root, *, gallery=None, layout=None):
    """Only the published gallery uses layout-specific captions and cue frames."""
    record = json.loads((root / "result.json").read_text())
    task = record["task"]
    definition = load_task(task)
    spec = definition.config
    expected = (task, CATALOG[task]["seed"]) if layout is None else layout
    scene = record["scene"]
    defaults = load_config()
    # A task can require a dedicated room with its own clean material palette.
    # Resume checks also run before Kit starts, so resolve this without opening USD.
    room = spec.room or defaults.room.default
    palette = defaults.tabletop.by_room.get(room)
    finish = spec.finish or (palette[0] if palette else defaults.tabletop.default)
    lamps = defaults.lamps.default
    if spec.cue.lamps and lamps not in spec.cue.lamps:
        lamps = spec.cue.lamps[0]
    result = record["result"]
    if not (
        record["mode"] == "record"
        and (task, record["seed"]) == expected
        and record["seed"] in seeds_for(task)
        and scene.get("seed") is None
        and scene["mode"] == "clean"
        and scene["room"] == room
        and scene["table"] == (spec.table or defaults.table.default)
        and scene["finish"] == finish
        and scene["lamps"] == lamps
        and record["instruction"] == definition.instruction_for(record["seed"])
    ):
        raise ValueError(f"{task}: check layout, scene, recording mode and instruction")
    if result["success"] is not True or result["reason"] != "success":
        raise ValueError(f"{task}: unsuccessful submission {result['reason']}")
    if "arm_contacts" in record:
        check_report(record["arm_contacts"])
    n, fps = record["frames"], record["fps"]
    stride = frames_per_step(record)
    marks = record["phases"]
    if not (
        0 < result["steps"] <= spec.max_steps
        and n == result["steps"] * stride + 1
        and np.isclose(result["seconds"], (n - 1) / fps)
        and marks[0] == [0, "initial"]
        and marks[-1] == [result["steps"], "end"]
        and all(a[0] <= b[0] for a, b in zip(marks, marks[1:]))
    ):
        raise ValueError(f"{task}: incomplete or inconsistent timeline")
    if layout is None:
        moments(record)
    if task == "photograph_homework":
        check_phone(root, record)
        probe(root / "phone.mp4", 900, 1200, n, fps)
    elif record.get("phone_frames"):
        raise ValueError(f"{task} does not have a phone camera")
    stats = check_trace(root, record)
    primary = root / "head.mp4" if gallery is None else gallery / (task + ".mp4")
    secondary = root / "four.mp4" if gallery is None else gallery / "multiview" / (task + ".mp4")
    probe(primary, 640, 480, n, fps)
    probe(secondary, 1280, 960, n, fps)
    print(
        f"{task}  {n} frames  {result['seconds']} s  roll {stats['roll_deg']:.2f} deg  "
        f"head tracking error {stats['camera_error_rad']:.4f} rad",
        flush=True,
    )
    return record


def publish(root, out):
    record = check(root)
    task = record["task"]
    episode = out / "episodes" / task
    episode.mkdir(exist_ok=True, parents=True)
    (out / "multiview").mkdir(exist_ok=True)
    for stream, folder in [("head", out), ("four", out / "multiview")]:
        temp = folder / (task + ".part")
        shutil.copyfile(root / (stream + ".mp4"), temp)
        temp.replace(folder / (task + ".mp4"))
    photos = []
    if record.get("phone_frames"):
        photos.append("phone.mp4")
        photos.extend(f"phone_{tag}.png" for tag in record["phone_frames"])
    for file in ("actions.npy", "trace.npz", *photos, "result.json"):
        temp = episode / (file + ".part")
        shutil.copy2(root / file, temp)
        temp.replace(episode / file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--publish", type=Path)
    target.add_argument("--seed", type=int, help="Verify a standalone recording with this seed")
    opts = parser.parse_args()
    if opts.publish:
        publish(opts.root, opts.publish)
    else:
        layout = None
        if opts.seed is not None:
            layout = (json.loads((opts.root / "result.json").read_text())["task"], opts.seed)
        check(opts.root, layout=layout)
