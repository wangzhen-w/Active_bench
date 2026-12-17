"""Audit the delivered files without starting Kit or using a policy."""

import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

from test.demos.catalog import CATALOG, moments
from test.demos.check import check, check_trace
from test.demos.compat import digest, validate
from test.demos.gallery import lens_series


def panel_quality(head, four, n):
    """Compare the head stream with the decoded upper-left tile at every presentation time.

    H.264 encodes the two images in different contexts, so they need not be byte-identical.
    This only checks file synchronization and layout. It does not score perception.
    """
    scores = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-threads",
            "1",
            "-i",
            str(head),
            "-threads",
            "2",
            "-i",
            str(four),
            "-filter_complex_threads",
            "1",
            "-filter_complex",
            "[1:v]crop=640:480:0:0[panel];[0:v][panel]psnr=stats_file=-",
            "-f",
            "null",
            "-",
        ],
        text=True,
    )
    samples = [dict(field.split(":", 1) for field in line.split()) for line in scores.splitlines()]
    if [int(row["n"]) for row in samples] != list(range(1, n + 1)):
        raise ValueError(f"Missing paired frames in {four}")
    psnr = np.array([float(row["psnr_avg"]) for row in samples])
    if np.isnan(psnr).any() or psnr.min() < 30.0:
        frame = psnr.argmin()
        raise ValueError(f"Check head tile and frame alignment in {four} at {frame} ({psnr[frame]} dB)")
    return None if np.isinf(psnr.min()) else float(psnr.min())


def read_stills(movie, labels):
    wanted = "+".join(f"eq(n\\,{n})" for _, n, _ in labels)
    frames = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-nostdin",
            "-threads",
            "2",
            "-i",
            movie,
            "-vf",
            "select=" + wanted,
            "-vsync",
            "0",
            "-pix_fmt",
            "rgb24",
            "-threads",
            "1",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    return np.frombuffer(frames, np.uint8).reshape(len(labels), 480, 640, 3)


def replay_evidence(folder, record, checksum):
    path = folder / "replay" / (record["task"] + ".json")
    if not path.is_file():
        return None
    data = json.loads(path.read_text())
    if (
        data["actions_sha256"] != checksum
        or data["seed"] != record["seed"]
        or data["task"] != record["task"]
        or data["scene_seed"] != record["scene"].get("seed")
        or data["recorded_steps"] != record["frames"] - 1
    ):
        raise ValueError(f"Stale replay metrics at {path}")
    steps = data["replay_steps"]
    errors = np.array([data["max_joint_difference_rad"], data["max_opening_difference"]])
    if (
        not 0 < steps <= data["recorded_steps"]
        or data["success"] is not (data["reason"] == "success" and steps == data["recorded_steps"])
        or not np.isfinite(errors).all()
        or (errors < 0).any()
    ):
        raise ValueError(f"Inconsistent replay outcome at {path}")
    summary = {
        k: data[k]
        for k in ("success", "reason", "replay_steps", "max_joint_difference_rad", "max_opening_difference")
    }
    summary["identical_metrics"] = data["metrics"] == record["result"]["metrics"]
    return summary


def audit(folder, task, entry):
    root = folder / "episodes" / task
    record = check(root, gallery=folder)
    stats = check_trace(root, record)
    if entry["camera_trace"] != lens_series(root, record["fps"]):
        raise ValueError(f"Camera plots differ from the measured poses in {root}")
    n = record["frames"]
    for key in ("task", "frames", "fps", "instruction"):
        if record[key] != entry[key]:
            raise ValueError(f"{task} index and capture differ for {key}")
    if record["task"] != task or not entry["success"] or entry["metrics"] != record["result"]["metrics"]:
        raise ValueError(f"Check verdict for {task}")

    primary = folder / (task + ".mp4")
    secondary = folder / "multiview" / primary.name
    if folder / entry["primary"] != primary or folder / entry["multiview"] != secondary:
        raise ValueError(f"Check video links for {task}")
    sources = {"head": digest(primary), "four": digest(secondary)}
    minimum = panel_quality(primary, secondary, n)
    cache = json.loads((root / "frames.json").read_text())
    if cache["sha256"] != sources["head"]:
        raise ValueError(f"Stale preview images for {task}")
    labels = moments(record)
    frames = read_stills(primary, labels)
    for (stem, frame, caption), item, reference in zip(labels, entry["moments"], frames, strict=True):
        path = root / (stem + ".png")
        if (
            frame != cache["frames"][stem]
            or frame != item["frame"]
            or caption != item["text"]
            or folder / item["image"] != path
        ):
            raise ValueError(f"Check keyframe {task}/{stem}")
        with Image.open(path) as picture:
            if picture.size != (640, 480):
                raise ValueError(f"Wrong still dimensions at {path}")
            if picture.mode != "RGB" or not np.array_equal(np.asarray(picture), reference):
                raise ValueError(f"Still does not match frame {frame} in {primary}")
    if entry["webm"]:
        if set(entry["webm"]) != {"head", "four"}:
            raise ValueError(f"Missing one VP9 stream for {task}")
        if json.loads((root / "web.json").read_text()) != sources:
            raise ValueError(f"Stale VP9 files for {task}")
        for label, scale in (("head", 1), ("four", 2)):
            validate(folder / entry["webm"][label], 640 * scale, 480 * scale, record)
    checksum = digest(root / "actions.npy")
    return dict(
        task=task,
        success=True,
        seed=record["seed"],
        scene_seed=record["scene"].get("seed"),
        frames=n,
        steps=n - 1,
        seconds=record["result"]["seconds"],
        fps=record["fps"],
        mp4_sha256=sources,
        actions_sha256=checksum,
        trace_sha256=digest(root / "trace.npz"),
        replay=replay_evidence(folder, record, checksum),
        stills=len(labels),
        webm=bool(entry["webm"]),
        min_head_tile_psnr_db=minimum,
        **stats,
    )


def viewing_guide(gallery, report):
    """A linked table for readers using a file browser or Markdown viewer."""
    links = ["[本地播放器](index.html)"]
    for flag, title, path in (
        ("highlights", "速览", "highlights.mp4"),
        ("compilation", "主动相机合辑", "collections/head.mp4"),
        ("compilation", "四视角合辑", "collections/four.mp4"),
        ("compilation", "合辑字幕", "collections/tasks.srt"),
        ("overview", "关键帧图册", "overview.pdf"),
        ("changes", "新旧画面对照", "changes/index.html"),
        ("validation", "布局与判分", "validation/index.html"),
        ("rooms", "房间和日光", "rooms/index.html"),
        ("objects", "物体和贴图", "objects/index.html"),
        ("materials", "材质样片与接触参数", "materials/index.html"),
    ):
        if gallery[flag]:
            links.append(f"[{title}]({path})")
    lines = [
        "# Active Bench 任务录像",
        "",
        " · ".join(links),
        "",
        f"每项选一个已注册布局。{report['tasks']} 段原速录像都通过了任务判分，"
        f"每路共 {report['frames_per_stream']:,} 帧，{gallery['fps']} 帧/秒，"
        f"合计 {report['video_seconds']:.2f} 秒。脚本用已知布局和物体位姿规划动作，结果不能用来估计 VLA 成功率。",
        "",
        "点击任务名打开主动相机录像。四视角的上排为主动相机和旁观全景，下排为左右腕部相机。"
        "旁观全景只用于录像。时间按每段录像的第一帧从零起算。点击线索时间可查看原帧。",
        "",
        "| 任务 | 同步录像 | 布局种子 | 场景种子 | 线索帧 | 播放时长 | 最大侧倾 | 末段停留 | 动作重放 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row, stats in zip(gallery["episodes"], report["episodes"], strict=True):
        cue = row["moments"][1]
        scene = stats["scene_seed"] if stats["scene_seed"] is not None else "固定"
        replay = stats["replay"]
        verdict = "未重放"
        if replay:
            label = "通过" if replay["success"] else "未通过"
            verdict = f"[{label}](replay/{row['task']}.json)"
        lines.append(
            f"| [{row['number']:02} {row['title']}]({row['primary']}) | [四视角]({row['multiview']}) "
            f"| {stats['seed']} | {scene} | [{cue['frame'] / row['fps']:.2f} s]({cue['image']}) "
            f"| {stats['frames'] / row['fps']:.2f} s | {stats['roll_deg']:.2f}° "
            f"| {stats['final_view']['duration_s']:.2f} s | {verdict} |"
        )
    lines += [
        "",
        "末段停留指直到提交时，镜头与末帧的距离持续不超过 0.1 mm、朝向偏差不超过 0.05° 的时长。"
        "这只反映相机是否停稳，操作臂仍可能短暂遮挡物体。",
        "",
        f"在普通评测环境中原样重放了 {report['replayed']} 条动作序列，"
        f"其中 {report['replay_successes']} 条通过。重放只使用保存的关节目标和夹爪开度指令。"
        "每项的 `episodes/<任务>/` 目录包含 `actions.npy`、`trace.npz` 和带有判分详情的 `result.json`。",
        "",
        "完整数据见[任务清单](results.json)和[逐帧检查报告](verification.json)。",
        "",
    ]
    return "\n".join(lines)


def verify(folder):
    gallery = json.loads((folder / "results.json").read_text())
    entries = gallery["episodes"]
    if gallery["tasks"] != len(CATALOG) or list(CATALOG) != [row["task"] for row in entries]:
        raise ValueError("Rebuild the full index with test.demos.gallery")
    evidence = [audit(folder, task, entry) for task, entry in zip(CATALOG, entries, strict=True)]
    frames = sum(v["frames"] for v in evidence)
    if frames != gallery["frames"]:
        raise ValueError("Frame total differs from the gallery")
    report = dict(
        source="scripted demonstration",
        tasks=len(entries),
        replayed=sum(x["replay"] is not None for x in evidence),
        replay_successes=sum(x["replay"]["success"] for x in evidence if x["replay"]),
        verified_stills=sum(x["stills"] for x in evidence),
        frames_per_stream=frames,
        video_seconds=frames / gallery["fps"],
        simulation_seconds=sum(x["steps"] for x in evidence) / gallery["fps"],
        max_abs_roll_deg=max(x["roll_deg"] for x in evidence),
        max_turn_deg_s=max(x["max_turn_deg_s"] for x in evidence),
        max_speed_m_s=max(x["max_speed_m_s"] for x in evidence),
        episodes=evidence,
    )
    index = folder / "index.md.part"
    index.write_text(viewing_guide(gallery, report), encoding="utf-8")
    tmp = folder / "verification.json.part"
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    tmp.replace(folder / "verification.json")
    index.replace(folder / "index.md")
    print("Verified", len(evidence), "pairs and", frames, "synchronized frames")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Completed directory from test.demos.gallery")
    verify(parser.parse_args().folder)
