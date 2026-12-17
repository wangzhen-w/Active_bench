"""Join complete episodes with named chapters and an optional Chinese subtitle file."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from test.demos.catalog import CATALOG
from test.demos.check import probe
from test.demos.compat import digest


def timecode(ms):
    seconds, fraction = divmod(ms, 1000)
    minutes, s = divmod(seconds, 60)
    h, m = divmod(minutes, 60)
    return f"{h:02}:{m:02}:{s:02},{fraction:03}"


def timeline(entries):
    chapters, labels = [], []
    offset = 0
    for i, row in enumerate(entries, 1):
        if row["fps"] != 25 or not row["success"]:
            raise ValueError(f"Check original recording for {row['task']}")
        start, end = offset * 40, (offset + row["frames"]) * 40
        title = f"{i:02}  {row['title']}"
        chapters.append(dict(task=row["task"], title=title, start_ms=start, end_ms=end))
        # Keep the default picture unobstructed. These short captions are optional in players.
        labels.append((start, title))
        for item in row["moments"][1:3]:
            labels.append((start + 40 * item["frame"], item["text"]))
        offset += row["frames"]
    srt = []
    for i, (start, text) in enumerate(labels):
        latest = labels[i + 1][0] if i + 1 < len(labels) else offset * 40
        end = min(start + 2200, latest)
        if end <= start:
            raise ValueError("Timeline out of order")
        srt.append(f"{i + 1}\n{timecode(start)} --> {timecode(end)}\n{text}\n")
    return chapters, "\n".join(srt)


def decoded(path):
    """Hash the decoded image planes, ignoring container and key-frame flags."""
    lines = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-threads",
            "2",
            "-i",
            path,
            "-map",
            "0:v:0",
            "-threads",
            "1",
            "-f",
            "framemd5",
            "-",
        ],
        text=True,
    )
    return [line.rsplit(",", 1)[1].strip() for line in lines.splitlines() if not line.startswith("#")]


def check_movie(path, chapters, sources, scale):
    n = chapters[-1]["end_ms"] // 40
    probe(path, 640 * scale, 480 * scale, n, 25)
    info = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_chapters",
                "-of",
                "json",
                path,
            ]
        )
    )
    for actual, row in zip(info["chapters"], chapters, strict=True):
        times = [round(1000 * float(actual[k + "_time"])) for k in ("start", "end")]
        if times != [row["start_ms"], row["end_ms"]] or actual["tags"]["title"] != row["title"]:
            raise ValueError(f"Chapter does not match {row['task']}")
    full = decoded(path)
    for source, row in zip(sources, chapters, strict=True):
        if decoded(source) != full[row["start_ms"] // 40 : row["end_ms"] // 40]:
            raise ValueError(f"Decoded frames differ from {source}")


def make(folder, entries, scratch):
    chapters, srt = timeline(entries)
    meta = [";FFMETADATA1", "title=Active Bench"]
    for chapter in chapters:
        meta.extend(
            [
                "[CHAPTER]",
                "TIMEBASE=1/1000",
                f"START={chapter['start_ms']}",
                f"END={chapter['end_ms']}",
                f"title={chapter['title']}",
            ]
        )
    (scratch / "info.txt").write_text("\n".join(meta) + "\n", encoding="utf-8")
    (scratch / "tasks.srt").write_text(srt, encoding="utf-8")
    index = dict(chapters=chapters, fps=25, frames=chapters[-1]["end_ms"] // 40, files={})
    for name, scale in (("head", 1), ("four", 2)):
        prefix = "" if scale == 1 else "multiview/"
        paths = [prefix + row["task"] + ".mp4" for row in entries]
        (scratch / "playlist.txt").write_text("".join(f"file '../{p}'\n" for p in paths))
        target = scratch / (name + ".mp4")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                "playlist.txt",
                "-f",
                "ffmetadata",
                "-i",
                "info.txt",
                "-map",
                "0:v:0",
                "-map_metadata",
                "1",
                "-map_chapters",
                "1",
                "-c:v",
                "copy",
                "-movflags",
                "+faststart",
                target.name,
            ],
            cwd=scratch,
            check=True,
        )
        check_movie(target, chapters, (folder / p for p in paths), scale)
        index["files"][target.name] = digest(target)
        print(f"{target.name} matches all {index['frames']} original frames", flush=True)
    (scratch / "chapters.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n")
    dest = folder / "collections"
    dest.mkdir(exist_ok=True)
    for name in ("head.mp4", "four.mp4", "chapters.json", "tasks.srt"):
        (scratch / name).replace(dest / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    root = parser.parse_args().folder.resolve()
    films = json.loads((root / "results.json").read_text())["episodes"]
    if [f["task"] for f in films] != list(CATALOG):
        raise ValueError("Build the complete gallery before joining episodes")
    with tempfile.TemporaryDirectory(dir=root) as temp:
        make(root, films, Path(temp))
