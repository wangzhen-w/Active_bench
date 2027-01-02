"""Build a self-contained local video index, using the captured H.264 files as the source."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import yaml

from tasks.categories import CATEGORY_BY_CUE, CATEGORY_LABELS
from tasks.registry import CORE_TASKS, load_task
from test.demos.catalog import CAMERAS, CATALOG, DEMO_SUITES, PANEL_ORIGINS, moments, select_tasks
from test.demos.check import check, final_view
from test.demos.compat import digest, video_sources

HERE = Path(__file__).resolve().parent
ROOMS = {"maker_workshop": "装配车间", "inspection_lab": "检验室", "pantry_studio": "茶水间", "arcade_hall": "娃娃机厅"}


def stills(movie, four, episode, labels, panels):
    """Use the head by default. Extract a whole wrist or observer tile where it shows the interaction."""
    times = {key: n for key, n, _ in labels}
    if set(panels) - times.keys() or set(panels.values()) - PANEL_ORIGINS.keys():
        raise ValueError(f"Unknown moment or camera in {episode}: {panels}")
    index = {"sha256": digest(movie), "frames": times}
    if panels:
        index.update(panels=panels, four_sha256=digest(four))
    cache = episode / "frames.json"
    paths = [episode / (key + ".png") for key in times]
    if cache.is_file() and json.loads(cache.read_text()) == index and all(p.is_file() for p in paths):
        return
    for camera in dict.fromkeys(panels.get(key) for key in times):
        shots = [
            (path, n) for path, (key, n, _) in zip(paths, labels, strict=True) if panels.get(key) == camera
        ]
        source = movie if camera is None else four
        extract_stills(source, episode, shots, camera)
    cache.write_text(json.dumps(index, indent=2) + "\n")


def extract_stills(source, episode, shots, camera):
    select = "select=" + "+".join(f"eq(n\\,{n})" for _, n in shots)
    if camera is not None:
        x, y = PANEL_ORIGINS[camera]
        select += f",format=rgb24,crop=640:480:{x}:{y}"
    with tempfile.TemporaryDirectory(dir=episode) as scratch:
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-v",
                "error",
                "-xerror",
                "-threads",
                "2",
                "-i",
                str(source),
                "-vf",
                select,
                "-vsync",
                "0",
                "-frames:v",
                str(len(shots)),
                "-threads",
                "1",
                str(Path(scratch) / "%d.png"),
            ],
            check=True,
        )
        for i, (path, _) in enumerate(shots, 1):
            (Path(scratch) / (str(i) + ".png")).replace(path)


def lens_series(root, fps):
    """Compact plotting data from the measured USD camera trace. One sample per frame."""
    with np.load(root / "trace.npz", allow_pickle=False) as trace:
        poses = trace["world_from_lens_usd"]
    positions = poses[:, :3, 3]
    distance = np.linalg.norm(positions - positions[0], axis=1)
    roll = np.degrees(np.arctan2(poses[:, 2, 0], poses[:, 2, 1]))
    return {
        "distance_mm": (1000 * distance).round(1).tolist(),
        "roll_deg": roll.round(2).tolist(),
        "final_start": final_view(poses, fps)["first_frame"],
    }


def collect(folder, partial, suite):
    views = yaml.safe_load((HERE.parent / "gallery" / "task_views.yaml").read_text())
    number = 0
    for task in select_tasks([suite]):
        plan = CATALOG[task]
        root = folder / "episodes" / task
        record = root / "result.json"
        movie = folder / (task + ".mp4")
        four = folder / "multiview" / movie.name
        if partial and not all(file.is_file() for file in (record, movie, four)):
            continue
        number += 1
        data = json.loads(record.read_text()) if partial else check(root, gallery=folder)
        result = data["result"]
        scene = data["scene"]
        if data["task"] != task or not result["success"] or data["mode"] != "record":
            raise ValueError(f"{task} needs a successful recording")
        if data["seed"] != plan["seed"] or scene.get("seed") is not None:
            raise ValueError(f"{task} was recorded on a different layout or scene")
        labels = moments(data)
        panels = plan.get("panels", {})
        stills(movie, four, root, labels, panels)
        key = load_task(task).config.cue.kind
        cache = root / "web.json"
        hashes = json.loads(cache.read_text()) if cache.is_file() else {}
        mirrors = {
            stream: f"episodes/{task}/{stream}.webm"
            for stream, (path, _, _) in video_sources(folder, data).items()
            if (root / (stream + ".webm")).is_file() and hashes.get(stream) == digest(path)
        }
        yield dict(
            number=number,
            task=task,
            title=views[task]["title"],
            core=task in CORE_TASKS,
            goal=views[task]["goal"],
            note=plan["note"],
            instruction=data["instruction"],
            category=CATEGORY_LABELS[CATEGORY_BY_CUE[key]],
            cue=key,
            room=ROOMS[scene["room"]],
            scene_seed=scene.get("seed"),
            layout_seed=data["seed"],
            light=scene["lamps"],
            sky=scene["hdri"],
            frames=data["frames"],
            steps=result["steps"],
            fps=data["fps"],
            webm=mirrors,
            seconds=result["seconds"],
            roll_deg=round(data["max_abs_roll_deg"], 3),
            camera_trace=lens_series(root, data["fps"]),
            camera_path_m=round(result["head_travel_m"], 4),
            success=result["success"],
            metrics=result["metrics"],
            phone_frames=data.get("phone_frames", {}),
            replay=(folder / "replay" / (task + ".json")).is_file(),
            primary=movie.name,
            multiview="multiview/" + movie.name,
            moments=[
                dict(
                    frame=n,
                    text=text,
                    image=f"episodes/{task}/{stem}.png",
                    camera=CAMERAS[panels.get(stem, "head")],
                )
                for stem, n, text in labels
            ],
        )


def build(folder, *, partial=False, suite="all"):
    rows = list(collect(folder, partial, suite))
    if not rows:
        raise ValueError("No published demo pairs were found")
    fps = rows[0]["fps"]
    if any(row["fps"] != fps for row in rows):
        raise ValueError("Use one recording frame rate throughout a gallery")
    materials = folder / "materials"
    has_samples = (materials / "samples.json").is_file()
    if has_samples:
        from test.gallery.material_gallery import assemble as material_gallery

        for path in material_gallery(materials):
            if not path.is_file():
                raise FileNotFoundError(path)
    payload = dict(
        suite=suite,
        episodes=rows,
        materials=has_samples,
        fps=fps,
        tasks=len(rows),
        frames=sum(r["frames"] for r in rows),
        changes=(folder / "changes" / "index.html").is_file(),
        validation=(folder / "validation" / "index.html").is_file(),
        rooms=(folder / "rooms" / "index.html").is_file(),
        objects=(folder / "objects" / "index.html").is_file(),
        highlights=(folder / "highlights.mp4").is_file(),
        overview=(folder / "overview.pdf").is_file(),
        compilation=all(
            (folder / "collections" / name).is_file()
            for name in ("head.mp4", "four.mp4", "tasks.srt", "chapters.json")
        ),
        verified=(folder / "verification.json").is_file(),
        highlights_webm=(folder / "highlights.webm").is_file(),
    )
    template = (HERE / "gallery.html").read_text(encoding="utf-8")
    embed = json.dumps(payload, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    # Use the exact goals shown in the recordings, including per-layout numbers.
    instructions = {entry["task"]: entry["instruction"] for entry in rows}
    for name, data in [
        ("results.json", json.dumps(payload, indent=2, ensure_ascii=False) + "\n"),
        ("instruction.yaml", yaml.safe_dump(instructions, allow_unicode=True, width=94)),
        ("index.html", template.replace("__FILMS__", embed)),
    ]:
        temp = folder / (name + ".part")
        temp.write_text(data, encoding="utf-8")
        temp.replace(folder / name)
    print(f"{len(rows)} episodes, {payload['frames']} frames per stream in {folder}")


def complete_gallery(folder):
    """Require the advertised suite in full, even if a partial gallery was written earlier."""
    data = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    if data["suite"] not in DEMO_SUITES:
        raise ValueError(f"Unknown demonstration suite {data['suite']!r}")
    expected = select_tasks([data["suite"]])
    if data["tasks"] != len(expected) or [row["task"] for row in data["episodes"]] != expected:
        raise ValueError(f"Build the complete {data['suite']} index with test.demos.gallery")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--suite", choices=DEMO_SUITES, default="all")
    parser.add_argument(
        "--partial", action="store_true", help="Index already-checked pairs during production"
    )
    args = parser.parse_args()
    build(args.folder, partial=args.partial, suite=args.suite)
