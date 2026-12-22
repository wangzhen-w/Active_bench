"""Assemble the offline contact and appearance comparison from rendered samples."""

from dataclasses import asdict
import json
from pathlib import Path

import yaml

from code_assets_gen.scene_materials import SURFACES


def assemble(folder):
    source = folder / "samples.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    groups = yaml.safe_load(Path(__file__).with_name("material_labels.yaml").read_text(encoding="utf-8"))
    labelled = [name for group in groups.values() for name in group]
    if sorted(labelled) != sorted(SURFACES) or set(data["samples"]) != SURFACES.keys():
        raise ValueError("The installed, labelled and rendered materials must agree")
    files = [source]
    for name, surface in SURFACES.items():
        record = data["samples"][name]
        if any(record[k] != v for k, v in asdict(surface).items()):
            raise ValueError(f"Stale material record for {name}")
        files.append(folder / (name + ".png"))
    template = Path(__file__).with_name("material_gallery.html").read_text(encoding="utf-8")
    payload = json.dumps(dict(groups=groups, samples=data["samples"]), ensure_ascii=False, allow_nan=False)
    page = folder / "index.html"
    page.write_text(template.replace("/*DATA*/", payload.replace("</", "<\\/")), encoding="utf-8")
    return [page, *files]
