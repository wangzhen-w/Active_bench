"""Optional VP9 mirrors for browsers that lack H.264 decoding. Keep native dimensions and timing."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from test.demos.catalog import DEMO_SUITES, select_tasks


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def validate(path, width, height, record):
    info = subprocess.check_output(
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
            "stream=codec_name,width,height:frame=best_effort_timestamp_time",
            "-of",
            "json",
            str(path),
        ]
    )
    data = json.loads(info)
    if data["streams"] != [dict(codec_name="vp9", width=width, height=height)]:
        raise ValueError(f"{path}: unexpected codec or resolution")
    frames = data["frames"]
    if len(frames) != record["frames"] or any(
        abs(float(f["best_effort_timestamp_time"]) - i / record["fps"]) > 0.0001 for i, f in enumerate(frames)
    ):
        raise ValueError(f"{path}: timestamps or frame count differ from MP4")


def video_sources(folder, record):
    """Resolve each published recording to its original file and native dimensions."""
    task = record["task"]
    sources = {
        "head": (folder / (task + ".mp4"), 640, 480),
        "four": (folder / "multiview" / (task + ".mp4"), 1280, 960),
    }
    if record.get("phone_frames"):
        sources["phone"] = (folder / "episodes" / task / "phone.mp4", 900, 1200)
    return sources


def encode(folder, task):
    episode = folder / "episodes" / task
    result = episode / "result.json"
    if not result.exists():
        return
    data = json.loads(result.read_text())
    cache = episode / "web.json"
    hashes = json.loads(cache.read_text()) if cache.exists() else {}
    for name, (movie, width, height) in video_sources(folder, data).items():
        dest = episode / (name + ".webm")
        src_hash = digest(movie)
        if hashes.get(name) == src_hash and dest.is_file():
            continue
        print(f"{task} {name}", flush=True)
        temp = episode / (name + ".part.webm")
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-xerror",
                "-nostdin",
                "-y",
                "-threads",
                "1",
                "-i",
                str(movie),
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
                "50",
                "-pix_fmt",
                "yuv420p",
                str(temp),
            ],
            check=True,
        )
        validate(temp, width, height, data)
        if digest(movie) != src_hash:
            raise ValueError(f"The source {movie} changed during encoding")
        temp.replace(dest)
        hashes[name] = src_hash
        cache.write_text(json.dumps(hashes, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tasks", nargs="*", help=f"Task names or one suite ({', '.join(DEMO_SUITES)}), default all")
    args = parser.parse_args()
    try:
        tasks = select_tasks(args.tasks)
    except ValueError as error:
        parser.error(str(error))
    for name in tasks:
        encode(args.folder, name)
