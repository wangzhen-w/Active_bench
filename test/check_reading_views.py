"""Check the measured camera poses throughout each frontal inspection in recorded demos."""

import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np

from env.camera.config import load_config
from tasks.registry import load_task
from test.demos.check import check_path
from test.demos.kinematics import table
from test.demos.views import load_views


# Degrees from the surface normal: target-to-lens ray, then camera axis.
# The USB scan keeps the outer bay slightly off-centre near the wrist limit.
LIMITS = {
    "balance_scale": (1., 1.),
    "set_dosing_volume": (.2, .2),
    "fit_clevis_pin": (.2, .2),
    "insert_usb": (1., 3.),
    "set_timer_dial": (.2, .2),
}


def frame(stage, path):
    from pxr import UsdGeom

    prim = stage.GetPrimAtPath("/World/" + path)
    return table(np.asarray(UsdGeom.XformCache().GetLocalToWorldTransform(prim)).T.copy())


def vertices(stage, path):
    from pxr import UsdGeom

    pose = frame(stage, path)
    points = UsdGeom.Mesh.Get(stage, "/World/" + path).GetPointsAttr().Get()
    return 1000 * np.asarray(points) @ pose[:3, :3].T + pose[:3, 3]


def face_normal(points):
    # Recover the actual engraved plane, including any tilt of the instrument.
    normal = np.linalg.svd(points - points.mean(axis=0), full_matrices=False)[2][-1]
    return normal if normal[2] > 0 else -normal


def sight(camera, point, normal):
    """Measure parallax at the target separately from the optical-axis error."""
    delta = camera[:3, 3] - point
    normal = normal / np.linalg.norm(normal)
    ray = delta / np.linalg.norm(delta)
    cosines = np.array([ray @ normal, camera[:3, 2] @ normal])
    return np.degrees(np.arccos(np.clip(cosines, -1, 1)))


def zero_mark(stage):
    strip = vertices(stage, "Scale/Frame/Visuals/Neutral")
    needle = vertices(stage, "Scale/Beam/Visuals/Needle")
    along = frame(stage, "Scale/Frame")[:3, 0]
    # Use the green band at the longitudinal position of the red tip.
    tip = needle[np.isclose(needle @ along, (needle @ along).max())].mean(axis=0)
    centre = strip.mean(axis=0)
    return centre + along * ((tip - centre) @ along), face_normal(strip)


def fifty_ml(stage):
    scale = frame(stage, "Measure/Frame/Graduation")
    ticks = vertices(stage, "Measure/Frame/Graduation/Visuals/Ticks")
    x = (ticks - scale[:3, 3]) @ scale[:3, 0]
    # The 34 mm bore sets the distance from the selected zero to the 50 mL tick.
    tick = ticks[abs(x - 50000 / (np.pi * 17**2)) < .6]
    top = tick[tick[:, 2] > tick[:, 2].max() - .1]
    return top.mean(axis=0), face_normal(ticks)


def targets(stage, name):
    """Reference point and outward normal in the assembled layout, in table-relative mm."""
    if name == "balance_scale":
        return {"poise and needle": zero_mark(stage)}
    if name == "set_dosing_volume":
        scale = frame(stage, "Measure/Frame/Graduation")
        zero = np.linalg.solve(frame(stage, "Measure/Frame"), scale)[0, 3]
        tag = {0: "left graduation", 13: "millilitre scale", 26: "right graduation"}[round(zero)]
        return {tag: fifty_ml(stage)}
    if name == "fit_clevis_pin":
        # The pin guide defines the fixed axis while the lug slides across it.
        axis = frame(stage, "Clevis/Frame")[:3, 1]
        pin = frame(stage, "Clevis/Pin")[:3, 3]
        lug = frame(stage, "Clevis/Lug/Bore")[:3, 3]
        return {"offset bore": (pin + axis * ((lug - pin) @ axis), axis)}
    if name == "insert_usb":
        case = frame(stage, "MiniPC")
        port = frame(stage, "MiniPC/Port")
        y = (port[:3, 3] - case[:3, 3]) @ case[:3, 1]
        tag = {-26: "back panel", 0: "scan bays", 26: "last bay"}[round(y)]
        return {tag: (port[:3, 3], port[:3, 0])}
    if name == "set_timer_dial":
        centre = frame(stage, "Timer/Knob")[:3, 3]
        normal = face_normal(vertices(stage, "Timer/Frame/Visuals/Markings"))
        return {tag: (centre, normal) for tag in ("read dial", "check dial")}
    raise ValueError(f"No frontal inspection defined for {name}")


def hold_frames(views, tag, duration, step, last):
    """Frame zero precedes any action. The next move starts *after* its start frame."""
    matches = [i for i, (_, label) in enumerate(views) if label == tag]
    if len(matches) != 1:
        raise ValueError(f"Expected one inspection at {tag!r}, found {len(matches)}")
    i = matches[0]
    first = views[i][0] + round(duration / step)
    end = views[i + 1][0] if i + 1 < len(views) else last
    if not 0 <= first <= end <= last:
        raise ValueError(f"Invalid hold at {tag!r}: {first} through {end}, last frame {last}")
    return range(first, end + 1)


def measure(name, seed, views, dt, cameras):
    """Use observed poses in table coordinates, including the first frame after approach."""
    from pxr import Usd

    stage = Usd.Stage.CreateInMemory()
    load_task(name).setup(stage, seed=seed)
    plan = load_views(name)
    head = load_config().cameras["cam_head"]
    focal = np.asarray(head.resolution) / (2 * np.tan(np.radians(head.fov) / 2))
    for tag, (point, normal) in targets(stage, name).items():
        hold = hold_frames(views, tag, plan[tag]["t"], dt, len(cameras) - 1)
        poses = cameras[hold.start:hold.stop]
        ray, axis = np.array([sight(pose, point, normal) for pose in poses]).T
        local = np.einsum("bi,bij->bj", point - poses[:, :3, 3], poses[:, :3, :3])
        if not np.isfinite(poses).all() or np.any(local[:, 2] >= 0):
            raise ValueError(f"{name} seed {seed}: invalid camera pose at {tag}")
        offsets = np.linalg.norm(focal * local[:, :2] / -local[:, 2:], axis=1)
        for angles, limit, label in zip((ray, axis), LIMITS[name], ("target ray", "optical axis")):
            if not np.all(angles < limit):
                i = int(np.argmax(angles))
                raise ValueError(f"{name} seed {seed} frame {hold[i]}: {label} {angles[i]:.4f}° at {tag}")
        yield dict(task=name, seed=seed, view=tag, first_frame=hold[0], last_frame=hold[-1],
                   frames=len(hold), max_ray_deg=round(float(ray.max()), 5),
                   max_axis_deg=round(float(axis.max()), 5), max_offset_px=round(float(offsets.max()), 4))


def recorded(folder):
    record = json.loads((folder / "result.json").read_text())
    actions = np.load(folder / "actions.npy", allow_pickle=False)
    check_path(actions[:, 14:], record)
    with np.load(folder / "trace.npz", allow_pickle=False) as data:
        cameras = np.stack([table(pose) for pose in data["world_from_lens_usd"]])
    if len(cameras) != len(actions) + 1 or len(cameras) != record["frames"]:
        raise ValueError(f"Incomplete measured camera trace in {folder}")
    yield from measure(record["task"], record["seed"], record["views"], record["time_step"], cameras)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Demo gallery or a single recorded episode directory")
    root = parser.parse_args().directory
    if (root / "result.json").is_file():
        folders = [root]
    else:
        folders = [root / "episodes" / name for name in LIMITS]
        for name in LIMITS:
            folders.extend(sorted((root / "takes" / name).glob("*/")))
        folders = [p for p in folders if (p / "result.json").is_file()]
    if not folders:
        parser.error(f"No recorded frontal inspections in {root}")
    rows = [row for folder in folders for row in recorded(folder)]
    output = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    output.writeheader()
    output.writerows(rows)
