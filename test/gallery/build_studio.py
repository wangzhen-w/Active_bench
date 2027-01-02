"""Pack an offline visual review from the native task images and the scene studies."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import yaml

from code_assets_gen.scene_materials import SURFACES
from tasks.categories import CATEGORY_BY_CUE, CATEGORY_LABELS
from test.gallery.build_task_gallery import STATES
from test.gallery.build_task_gallery import build as task_gallery
from test.gallery.material_gallery import assemble as material_gallery
from test.gallery.object_gallery import assemble as object_gallery
from test.gallery.render_scene_views import studies


def webm_copy(path):
    """Some open-source Chromium builds lack H.264 support. Preserve the original MP4 too."""
    target = path.with_suffix(".webm")
    if target.is_file() and target.stat().st_mtime_ns > path.stat().st_mtime_ns:
        return target
    tmp = path.with_suffix(".partial.webm")
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-threads", "1", "-i", str(path),
                    "-an", "-c:v", "libvpx-vp9", "-row-mt", "1", "-threads", "2", "-deadline", "good",
                    "-cpu-used", "3", "-crf", "23", "-b:v", "0", "-g", "25", str(tmp)], check=True)
    tmp.replace(target)
    return target


def assemble(root, webm=False):
    tasks = root/"tasks"
    task_gallery(tasks, studio=True)
    specs = yaml.safe_load(Path(__file__).with_name("task_views.yaml").read_text(encoding="utf-8"))
    data = {"tasks": [], "rooms": [], "reflections": []}
    files = [tasks/"index.html"]
    counts = Counter()
    for name, spec in specs.items():
        folder = tasks/name
        path = folder/"views.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        shot = record["shots"][spec.get("highlight", 1)-1]
        category = CATEGORY_BY_CUE[record["kind"]]
        data["tasks"].append(dict(id=name, kind=CATEGORY_LABELS[category], title=record["title"],
                                  seed=record["seed"], goal=spec["goal"], initial=spec["initial"],
                                  cue=shot["file"], caption=shot["caption"], state=STATES[shot["state"]]))
        counts[category] += 1
        files.extend([path, *(folder/(k+".png") for k in record["cameras"]),
                      *(folder/v["file"] for v in record["shots"])])
        files.extend(folder/v["file"] for v in record.get("examples", {}).values())
    data["counts"] = counts
    for study, seed, name, kind in studies():
        folder = root/"scenes"/study
        path = folder/"views.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        if (record["task"] != name or record["seed"] != specs[name]["seed"] or record["study"] != kind
                or record["scene"].get("seed") != seed):
            raise ValueError(f"Unexpected scene record in {path}")
        scene = {k: record["scene"][k] for k in ("room", "table", "finish", "floor", "wall", "sky", "lamps")}
        row = dict(id=study, task=name, title=record["title"], layout=record["seed"], seed=seed, **scene)
        shots = record["world_from_lens_usd"]
        files.extend([path, *(folder/(k+".png") for k in shots)])
        if kind == "room":
            assert set(shots) == {"cam_head", "overview", "reverse"}
            data["rooms"].append(row)
        else:
            assert set(shots) == {"cam_head", "translate", "cue"}
            motion = record["motion"]
            if motion["video"]:
                row["video"] = "motion.mp4"
                files.append(folder/row["video"])
                if webm:
                    alternate = webm_copy(folder/row["video"])
                    row["webm"] = alternate.name
                    files.append(alternate)
            row["dx"] = round(1000*(shots["translate"][0][3]-shots["cam_head"][0][3]))
            row["translationTime"] = motion["control_period_s"]*motion["frames"]["translate"]
            row["duration"] = motion["control_period_s"]*motion["frames"]["cue"]
            data["reflections"].append(row)
    if (root / "materials" / "samples.json").is_file():
        files.extend(material_gallery(root / "materials"))
        data["materials"] = len(SURFACES)
    if (root / "objects" / "catalog.json").is_file():
        pages, data["objects"] = object_gallery(root / "objects")
        files.extend(pages)
    data["pdfs"] = []
    for name, title in ((f"Active_Bench_{len(specs)}.pdf", "任务图册"), ("Scenes.pdf", "场景与反光")):
        if (root/name).is_file():
            files.append(root/name)
            data["pdfs"].append({"file": name, "title": title})
    for overview in sorted(root.glob("overview_*.png")):
        files.append(overview)
    template = Path(__file__).with_name("studio.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    home = root/"index.html"
    home.write_text(template.replace("/*DATA*/", payload), encoding="utf-8")
    files.insert(0, home)
    if len(files) != len(set(files)):
        raise ValueError("Duplicate file in review")
    for f in files:
        if not f.is_file() or f.stat().st_size == 0:
            raise FileNotFoundError(f)
    print(home, dict(Counter(f.suffix for f in files)))
    return files


def build(root, archive=False, webm=False):
    files = assemble(root, webm=webm)
    if not archive:
        return
    path = root.parent/(root.name+".zip")
    temporary = path.with_suffix(".zip.partial")
    with ZipFile(temporary, "w") as bundle:
        for file in files:
            mode = ZIP_DEFLATED if file.suffix in (".json", ".html") else ZIP_STORED
            bundle.write(file, file.relative_to(root.parent), compress_type=mode)
    with ZipFile(temporary) as bundle:
        bad = bundle.testzip()
        if bad:
            raise RuntimeError(f"Corrupt file in archive: {bad}")
    temporary.replace(path)
    print(path, f"{path.stat().st_size/1e6:.2f} MB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--zip", action="store_true")
    parser.add_argument("--webm", action="store_true", help="Add a VP9 fallback to the MP4 videos via FFmpeg")
    args = parser.parse_args()
    build(args.directory, args.zip, args.webm)
