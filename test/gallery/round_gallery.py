"""Save clean-reset evidence outside the policy and compare original frames offline."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
import yaml

from tasks.registry import list_tasks, load_task
from tasks.rounds import round_layouts
from test.demos.catalog import CAMERAS, PANEL_ORIGINS
from test.layouts.bank import development_layouts


def variants(objects):
    """Include selections authored on task prims without traversing referenced asset geometry."""
    choices = {}

    def visit(spec):
        for key, value in spec.variantSelections.items():
            choices[f"{str(spec.path).removeprefix('/World/')} · {key}"] = value
        for child in spec.nameChildren:
            visit(child)

    for prim in objects.values():
        layer = prim.GetStage().GetEditTarget().GetLayer()
        visit(layer.GetPrimAtPath(prim.GetPath()))
    return choices


def capture(folder, name, seed, index, layout, obs, poses, objects, *, experiment=False):
    target = folder / name
    target.mkdir(exist_ok=True, parents=True)
    tag = f"{index:02d}_{layout}"
    rgb = obs["vision"]["cam_head"]["rgb"]
    Image.fromarray(rgb).save(target / f"{tag}_cam_head.png")
    # Store the original world-space millimetres and the row-major rotation matrix.
    transforms = {key: np.r_[pose[:3, 3]*1000, pose[:3, :3].ravel()].tolist()
                  for key, pose in poses.items()}
    return dict(task=name, master=seed, round=index, layout=layout, instruction=obs["instruction"],
                schedule="experiment" if experiment else "development",
                tag=tag, poses=transforms, variants=variants(objects),
                rgb_sha256={"cam_head": hashlib.sha256(rgb.tobytes()).hexdigest()})


def write_records(folder, frames, first, replays):
    errors = []
    for options, replay in replays:
        drift = max(np.linalg.norm(first[k][:3, 3] - pose[:3, 3]) for k, pose in replay.items())
        turn = max(np.linalg.norm(first[k][:3, :3] - pose[:3, :3]) for k, pose in replay.items())
        errors.append(dict(options=options, error_mm=float(drift * 1000), matrix_norm=float(turn)))
    for name, items in [("rounds", frames), ("replay", errors)]:
        (folder / f"{name}.json").write_text(json.dumps(items, ensure_ascii=False, allow_nan=False, indent=1) + "\n")


def _pose(values):
    q = Rotation.from_matrix(np.reshape(values[3:], (3, 3))).as_quat()
    return [round(x, 4) for x in values[:3]] + q.round(8).tolist()


def _stills(album, root, head, four, meta):
    """Verify the source videos for each selected camera before showing a phase."""
    cache = album / root / "frames.json"
    if not cache.is_file():
        return None
    index = json.loads(cache.read_text())
    keys = ("cue", "action", "outcome")
    numbers = [index["frames"][key] for key in keys]
    if not (0 < numbers[0] < numbers[1] < numbers[2] == meta["frames"] - 1):
        return None
    if not all((album / root / f"{key}.png").is_file() for key in keys):
        return None
    panels = index.get("panels", {})
    if set(panels) - index["frames"].keys() or set(panels.values()) - PANEL_ORIGINS.keys():
        return None
    hashes = {head: index["sha256"]}
    if panels:
        hashes[four] = index.get("four_sha256")
    for path, expected in hashes.items():
        with (album / path).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                return None
    return [dict(image=f"../{root.as_posix()}/{key}.png", frame=n, camera=CAMERAS[panels.get(key, "head")],
                 seconds=round(n / meta["fps"], 2)) for key, n in zip(keys, numbers)]


def _recording(album, name, layout, instruction):
    """An album can contain one default demonstration and additional recorded layouts."""
    take = Path("takes", name, str(layout))
    for root, head, four in (
        (take, take / "head.mp4", take / "four.mp4"),
        (Path("episodes", name), Path(f"{name}.mp4"), Path("multiview", f"{name}.mp4")),
    ):
        result = album / root / "result.json"
        if not result.is_file():
            continue
        meta = json.loads(result.read_text())
        if (meta.get("task") != name or meta.get("seed") != layout
                or meta.get("instruction") != instruction or meta.get("mode") != "record"
                or meta.get("scene", {}).get("mode") != "clean" or not meta.get("result", {}).get("success")):
            continue
        if all((album / p).is_file() and (album / p).stat().st_size for p in (head, four)):
            return dict(head=f"../{head.as_posix()}", four=f"../{four.as_posix()}",
                        stills=_stills(album, root, head, four, meta))
    return None


def _run(folder, page, task, name, labels):
    records = json.loads((folder / name / "rounds.json").read_text())
    errors = json.loads((folder / name / "replay.json").read_text())
    planners = {"development": development_layouts, "experiment": round_layouts}
    if not records or records[0].get("schedule") not in planners:
        raise ValueError(f"Expected development or experiment captures in {folder / name / 'rounds.json'}")
    seed = records[0]["master"]
    schedule = records[0]["schedule"]
    planner = planners[schedule]
    expected = planner(name, seed=seed, rounds=len(records))
    # Frobenius distance of two rotation matrices at the 0.1 degree replay tolerance.
    threshold = 2 * np.sqrt(2) * np.sin(np.deg2rad(.1) / 2)
    by_round = (dict(seed=seed, options={"round": 0}) if schedule == "experiment"
                else dict(development_seed=seed, round=0))
    options = [dict(seed=expected[0]), by_round]
    if ([e["options"] for e in errors] != options
            or any(not (0 <= e["error_mm"] < .1 and 0 <= e["matrix_norm"] < threshold) for e in errors)):
        raise ValueError(f"Unverified post-settle replays for {name}")
    source = quote(Path(os.path.relpath(folder / name, page)).as_posix())
    frames = []
    for i, (layout, row) in enumerate(zip(expected, records, strict=True)):
        tag = f"{i:02d}_{layout}"
        if (row["schedule"], row["task"], row["master"], row["round"], row["layout"], row["tag"],
                row["instruction"]) != (schedule, name, seed, i, layout, tag, task.instruction_for(layout)):
            raise ValueError(f"Wrong layout or instruction for {name} round {i}")
        image = folder / name / f"{tag}_cam_head.png"
        with Image.open(image) as rgb:
            if (rgb.mode != "RGB" or rgb.size != (640, 480)
                    or hashlib.sha256(rgb.tobytes()).hexdigest() != row["rgb_sha256"]["cam_head"]):
                raise ValueError(f"Wrong head frame in {image}")
        poses = {key.removeprefix("/World/"): _pose(v) for key, v in row["poses"].items()}
        instances = {key: spec.resolve(key, layout).asset
                     for key, spec in task.config.objects.items() if spec.instances}
        choices = {f"{key} · instance": asset for key, asset in instances.items()}
        movie = _recording(page.parent, name, layout, row["instruction"])
        frames.append(dict(layout=layout, instruction=row["instruction"], image=f"{source}/{image.name}",
                           poses=poses, variants={**choices, **row["variants"]}, movie=movie,
                           instances={key: labels[asset] for key, asset in instances.items()}))
    # JavaScript numbers cannot represent all 63-bit experiment seeds exactly.
    return dict(seed=str(seed), schedule=schedule, source=source, frames=frames)


def build(folder, names, *, compare=()):
    """Compare captured experiments locally using their original images."""
    here = Path(__file__).parent
    views = yaml.safe_load((here / "task_views.yaml").read_text())
    labels = yaml.safe_load((here / "object_labels.yaml").read_text())
    sources = [folder, *compare]
    tasks = []
    for name in names:
        task = load_task(name, check_assets=False)
        objects = {key: labels[spec.asset] for key, spec in task.config.objects.items() if not spec.instances}
        runs = [_run(source, folder, task, name, labels) for source in sources]
        tasks.append(dict(title=views[name]["title"], task=name, objects=objects, runs=runs))
    if not tasks:
        raise ValueError(f"No clean captures found in {folder}")
    data = json.dumps(dict(tasks=tasks, movies=(folder.parent / "results.json").is_file()),
                      allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    template = (here / "round_gallery.html").read_text()
    (folder / "index.html").write_text(template.replace("__CAPTURES__", data.replace("<", r"\u003c")))
    count = sum(len(run["frames"]) for t in tasks for run in t["runs"])
    print(f"Compared {count} clean resets in {folder}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Clean captures from test.checks.check_clean_rounds")
    parser.add_argument("--compare", nargs="+", type=Path, default=[], help="Other experiments with the same tasks")
    args = parser.parse_args()
    build(args.folder, [k for k in list_tasks() if (args.folder / k / "rounds.json").is_file()],
          compare=args.compare)
