"""Make a chaptered sampler from real time intervals. Full episodes are never modified."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from test.demos.catalog import ACTION_HZ, VIDEO_RATES
from test.demos.check import probe
from test.demos.compat import validate
from test.demos.gallery import complete_gallery

CLIP_SECONDS = 4.4
# Keyframe index, offset from that keyframe in 25 Hz control steps. The left panel shows
# a continuous 4.4 s interval, the two panels on the right are stills.
CLIPS = {
    "connect_monitor_power": (2, -34),
    "clear_printer_jam": (2, -67),
    "recover_remote": (2, -82),
    "serve_tea_tin": (1, -92),
    "stamp_carton": (2, -29),
    "build_card_house": (1, -73),
    "insert_usb": (2, -88),
    "mark_surface_defect": (1, -21),
    "fit_clevis_pin": (2, -90),
    "set_audio_mix": (1, -60),
    "pack_spare_battery": (2, -86),
    "balance_scale": (2, -60),
    "shelve_tray": (2, -58),
    "set_dosing_volume": (2, -72),
    "set_timer_dial": (2, -63),
    "complete_domino_chain": (1, -88),
    "aim_spotlight": (2, -9),
    "unplug_fan": (2, -64),
    "align_dual_monitors": (2, -63),
    "steady_monitor_riser": (2, -69),
    "clear_spray_arm": (2, -78),
    "photograph_homework": (2, -221),
    "hang_picture": (2, -102),
    "water_basil": (2, 181),
    "select_acrylic_sheet": (2, -48),
    "inspect_casters": (2, -58),
    "separate_hangers": (2, -69),
    "find_album": (2, -85),
    "load_device_stands": (1, -55),
}
FOUR = {
    "aim_spotlight", "unplug_fan", "clear_spray_arm",
    "water_basil", "inspect_casters", "separate_hangers", "select_acrylic_sheet", "load_device_stands",
}
PAPER, INK, SECONDARY = "0xf6f5f0", "0x192421", "0x526059"


def ffmpeg(*args, cwd):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-xerror", *args], check=True, cwd=cwd)


def excerpt(folder, dest, row, *, count, draft=False):
    task = row["task"]
    moment, offset = CLIPS[task]
    fps = row["fps"]
    length = round(CLIP_SECONDS * fps)
    start = row["moments"][moment]["frame"] + offset * (fps // ACTION_HZ)
    if fps not in VIDEO_RATES or not 0 <= start <= row["frames"] - length:
        raise ValueError(f"Invalid excerpt for {task} at {start}")
    number = row["number"]
    multiscreen = task in FOUR
    source = folder / row["multiview" if multiscreen else "primary"]
    cue = row["moments"][1]
    # The moving clip already shows the pour. Keep both marker readings visible together.
    second = row["moments"][2 if task == "water_basil" else 3]
    layers = [
        "[0:v]scale=1024:768:flags=lanczos,setsar=1,pad=1600:900:36:92:color=" + PAPER + "[base]",
        "[1:v]scale=456:342:flags=lanczos[cue]",
        "[2:v]scale=456:342:flags=lanczos[end]",
        "[base][cue]overlay=x=1108:y=92[board]",
        "[board][end]overlay=x=1108:y=518",
    ]
    draw = [
        "drawbox=x=0:y=0:w=1600:h=7:t=fill:c=0xdedfd9",
        f"drawbox=x=0:y=0:w={round(1600 * number / count)}:h=7:t=fill:c=0xe9ab3e",
        "drawbox=x=36:y=31:w=66:h=43:t=fill:c=" + INK,
        "drawbox=x=1083:y=34:w=2:h=827:t=fill:c=0xd6dad5",
    ]

    def label(text, size, x, y, color=INK):
        draw.append(f"drawtext=fontfile=ui.ttf:text='{text}':fontsize={size}:fontcolor={color}:x={x}:y={y}")

    label(f"{number:02}", 27, "69-tw/2", 42, PAPER)
    label(row["title"], 36, 121, 33)
    label(row["room"] + "   /   " + row["category"], 22, "1060-tw", 45, SECONDARY)
    label(cue["text"], 24, 1108, 41)
    label(f"{cue['camera']} · {cue['frame'] / fps:.2f} s", 20, "1564-tw", 45, SECONDARY)
    label(second["text"], 24, 1108, 462)
    label(f"{second['camera']} · {second['frame'] / fps:.2f} s", 20, "1564-tw", 466, SECONDARY)
    label("Active Bench    /    运动规划示范片段", 19, 36, 870, SECONDARY)
    label("同步四视角" if multiscreen else "主动相机", 19, "1060-tw", 870, SECONDARY)
    label("完整回合见视频目录", 19, 1108, 870, SECONDARY)
    label(f"{number:02}  /  {count}", 19, "1564-tw", 870, SECONDARY)

    graph = ";".join(layers) + "," + ",".join(draw) + ",format=yuv420p[out]"
    output = f"{number:02}.mp4"
    ffmpeg(
        "-threads",
        "1",
        "-ss",
        f"{start / fps:.3f}",
        "-i",
        str(source),
        "-i",
        str(folder / cue["image"]),
        "-i",
        str(folder / second["image"]),
        "-filter_complex_threads",
        "2",
        "-filter_complex",
        graph,
        "-map",
        "[out]",
        "-frames:v",
        "1" if draft else str(length),
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-video_track_timescale",
        "25000",
        output,
        cwd=dest,
    )
    return dict(
        task=task,
        source=source.relative_to(folder).as_posix(),
        frame_first=start,
        frame_last=start + length - 1,
        movie=output,
        title=row["title"],
    )


def make(folder, font, scratch, *, webm=False):
    gallery = complete_gallery(folder)
    rows, fps = gallery["episodes"], gallery["fps"]
    length = round(CLIP_SECONDS * fps)
    shutil.copyfile(font, scratch / "ui.ttf")
    clips = []
    for row in rows:
        print("Excerpt", row["task"], flush=True)
        clips.append(excerpt(folder, scratch, row, count=len(rows)))
    (scratch / "cuts.txt").write_text("".join(f"file {c['movie']}\n" for c in clips))
    chapters = [";FFMETADATA1", "title=Active Bench · 主动感知任务速览"]
    for i, clip in enumerate(clips):
        chapters += [
            "[CHAPTER]",
            f"TIMEBASE=1/{fps}",
            f"START={i * length}",
            f"END={(i + 1) * length}",
            "title=" + clip["title"],
        ]
        del clip["movie"]
        clip["start_s"] = i * length / fps
    (scratch / "chapters.txt").write_text("\n".join(chapters) + "\n")
    ffmpeg(
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        "cuts.txt",
        "-i",
        "chapters.txt",
        "-map",
        "0:v",
        "-map_metadata",
        "1",
        "-map_chapters",
        "1",
        "-c:v",
        "copy",
        "-movflags",
        "+faststart",
        "highlights.mp4",
        cwd=scratch,
    )
    total = length * len(rows)
    probe(scratch / "highlights.mp4", 1600, 900, total, fps)
    if webm:
        ffmpeg(
            "-threads",
            "2",
            "-i",
            "highlights.mp4",
            "-map",
            "0:v",
            "-an",
            "-c:v",
            "libvpx-vp9",
            "-row-mt",
            "1",
            "-tile-columns",
            "1",
            "-threads",
            "3",
            "-deadline",
            "good",
            "-cpu-used",
            "4",
            "-b:v",
            "0",
            "-crf",
            "23",
            "-g",
            str(length),
            "-pix_fmt",
            "yuv420p",
            "highlights.webm",
            cwd=scratch,
        )
        validate(scratch / "highlights.webm", 1600, 900, dict(frames=total, fps=fps))
        (scratch / "highlights.webm").replace(folder / "highlights.webm")
    (scratch / "highlights.mp4").replace(folder / "highlights.mp4")
    (folder / "highlights.json").write_text(json.dumps(clips, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--font", required=True, type=Path, help="Path to a font covering Simplified Chinese")
    parser.add_argument("--webm", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.folder.resolve()) as temp:
        make(args.folder.resolve(), args.font, Path(temp), webm=args.webm)
