"""Trace task materials to their original images and publish an offline asset catalogue."""

import argparse
import json
from math import isclose
from pathlib import Path
import shutil

import yaml

from env.paths import ASSETS
from tasks.registry import load_task


OBJECTS = ASSETS / "object"


def read_surface(prim, properties):
    from pxr import UsdPhysics, UsdShade

    # The YAML export reports densities for every part. Only contact materials
    # acquire a physics schema and friction coefficients in the authored stage.
    physics = UsdPhysics.MaterialAPI(prim)
    if bool(physics) != ("static" in properties):
        raise ValueError(f"Contact material mismatch on {prim.GetPath()}")
    if physics:
        values = dict(density_kg_m3=physics.GetDensityAttr().Get(),
                      static=physics.GetStaticFrictionAttr().Get(), dynamic=physics.GetDynamicFrictionAttr().Get(),
                      restitution=physics.GetRestitutionAttr().Get())
        for field, suffix in (("stiffness_N_m", "Stiffness"), ("damping_Ns_m", "Damping")):
            attr = prim.GetAttribute("physxMaterial:compliantContact" + suffix)
            if attr and attr.HasAuthoredValueOpinion():
                values[field] = attr.Get()
        if values.keys() != properties.keys() or any(
                not isclose(v, properties[k], rel_tol=1e-6) for k, v in values.items()):
            raise ValueError(f"Physical parameters disagree on {prim.GetPath()}")

    shader = UsdShade.Material(prim).ComputeSurfaceSource()[0]
    if shader.GetIdAttr().Get() != "UsdPreviewSurface":
        raise ValueError(f"Unsupported material {prim.GetPath()}")
    maps = {}
    for channel in ("diffuseColor", "roughness", "normal"):
        port = shader.GetInput(channel)
        if not port or not port.HasConnectedSource():
            continue
        node, _, _ = port.GetConnectedSource()
        texture = node.GetInput("file").Get()
        if not texture.resolvedPath or UsdShade.Shader(node.GetPrim()).GetIdAttr().Get() != "UsdUVTexture":
            raise ValueError(f"Missing texture on {port.GetAttr().GetPath()}")
        maps[channel] = dict(file=Path(texture.resolvedPath).relative_to(OBJECTS).as_posix(),
                             space=node.GetInput("sourceColorSpace").Get(),
                             scale=list(node.GetInput("scale").Get())[:3],
                             bias=list(node.GetInput("bias").Get())[:3])
    if maps and len(maps) != 3:
        raise ValueError(f"Expected a complete texture set on {prim.GetPath()}")
    coat = {k: shader.GetInput(k).Get() for k in ("clearcoat", "clearcoatRoughness", "ior") if shader.GetInput(k)}
    return dict(**properties, **coat, maps=maps, color=list(shader.GetInput("diffuseColor").Get()),
                metallic=shader.GetInput("metallic").Get(), roughness=shader.GetInput("roughness").Get())


def read_body(path, record):
    from pxr import Usd, UsdShade

    stage = Usd.Stage.Open(str(path / "material/material.usda"))
    surfaces = {}
    for prim in stage.Traverse():
        if prim.IsA(UsdShade.Material):
            name = prim.GetName()
            surfaces[name] = read_surface(prim, record["materials"][name])
    if surfaces.keys() != record["materials"].keys():
        raise ValueError(f"Material declarations disagree with properties in {path}")
    return dict(path=path.relative_to(OBJECTS).as_posix(), description=record["description"],
                mass_g={name: props["mass_g"] for name, props in record["bodies"].items()},
                surfaces=surfaces)


def catalogue():
    labels = yaml.safe_load(Path(__file__).with_name("object_labels.yaml").read_text(encoding="utf-8"))
    tasks = yaml.safe_load(Path(__file__).with_name("task_views.yaml").read_text(encoding="utf-8"))
    groups, products = {}, {}
    for name, spec in tasks.items():
        config = load_task(name).config
        assets = list(dict.fromkeys(obj.asset for obj in config.objects.values()))
        groups[name] = dict(title=spec["title"], assets=assets, cue=spec.get("highlight", 1))
        for key in assets:
            if key in products:
                continue
            # Some links select alternative rigid bodies. Never sum all possible links as one mass.
            folder = OBJECTS / key
            bodies = []
            for entry in sorted(folder.rglob("object.usda")):
                path = entry.with_name("properties.yaml")
                record = yaml.safe_load(path.read_text(encoding="utf-8"))
                if path.parent == folder:
                    products[key] = dict(label=labels[key], description=record["description"], bodies=bodies)
                if "bodies" in record:
                    bodies.append(read_body(path.parent, record))
            if not bodies:
                raise ValueError(f"Missing body records in {folder}")
    if products.keys() != labels.keys():
        raise ValueError("The task library and the object labels disagree")
    return dict(tasks=groups, products=products)


def sources(data):
    """Keep the USD file's relative paths so a rigid body's material layer can be opened offline."""
    files = set()
    for key, obj in data["products"].items():
        files.add(Path(key) / "properties.yaml")
        for body in obj["bodies"]:
            base = Path(body["path"])
            files.update((base / "properties.yaml", base / "material/material.usda"))
            for surface in body["surfaces"].values():
                files.update(Path(t["file"]) for t in surface["maps"].values())
    if any(p.is_absolute() or ".." in p.parts for p in files):
        raise ValueError("Object files must be relative to the library")
    return sorted(files)


def export(folder, *, videos=False):
    data = catalogue()
    if videos:
        rows = json.loads((folder.parent / "results.json").read_text(encoding="utf-8"))["episodes"]
        names = [row["task"] for row in rows]
        if len(names) != len(data["tasks"]) or set(names) != data["tasks"].keys():
            raise ValueError("Build the complete video gallery before attaching its materials")
        for name in names:
            if not (folder.parent / "episodes" / name / "cue.png").is_file():
                raise FileNotFoundError(f"Missing cue image for {name}")
        # Keep the same task numbers as the parent film index.
        data["tasks"] = {name: data["tasks"][name] for name in names}
        data["videos"] = True
    files = sources(data)
    if folder.resolve().is_relative_to(ASSETS):
        raise ValueError("Keep the gallery outside the source asset library")
    for rel in files:
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(OBJECTS / rel, folder / rel)
    (folder / "catalog.json").write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(len(data["products"]), "objects,", sum(p.suffix == ".png" for p in files), "source images")


def assemble(folder):
    catalog = folder / "catalog.json"
    data = json.loads(catalog.read_text(encoding="utf-8"))
    files = sources(data)
    data["textureCount"] = sum(p.suffix == ".png" for p in files)
    template = Path(__file__).with_name("object_gallery.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    page = folder / "index.html"
    page.write_text(template.replace("/*DATA*/", payload), encoding="utf-8")
    return [page, catalog, *(folder / rel for rel in files)], len(data["products"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--videos", action="store_true", help="Attach to the completed demonstration gallery")
    args = parser.parse_args()
    export(args.directory, videos=args.videos)
    if args.videos:
        assemble(args.directory)
