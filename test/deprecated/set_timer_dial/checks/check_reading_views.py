"""Check measured camera poses during dial, bore and rear-panel inspections."""

import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np

from env.camera.config import load_config
from tasks.registry import load_task
from test.demos.catalog import frames_per_step
from test.demos.check import check_path
from test.demos.kinematics import table
from test.demos.views import load_views


# Degrees from the surface normal: target-to-lens ray, then camera axis.
LIMITS = {
    "balance_scale": (.2, .2),
    "set_dosing_volume": (.2, .2),
    "fit_clevis_pin": (.2, .2),
    "set_timer_dial": (.2, .2),
}
INSPECTIONS = (*LIMITS, "insert_usb")


def frame(stage, path):
    from pxr import UsdGeom

    prim = stage.GetPrimAtPath("/World/" + path)
    return table(np.asarray(UsdGeom.XformCache().GetLocalToWorldTransform(prim)).T.copy())


def vertices(stage, path):
    from pxr import UsdGeom

    pose = frame(stage, path)
    points = UsdGeom.Mesh.Get(stage, "/World/" + path).GetPointsAttr().Get()
    return 1000 * np.asarray(points) @ pose[:3, :3].T + pose[:3, 3]


def visible_solid(stage, root, parts):
    """Concatenate visible triangles in table coordinates for occlusion checks."""
    from pxr import UsdGeom
    import trimesh

    pieces = []
    for part in parts:
        path = f"{root}/Visuals/{part}"
        faces = UsdGeom.Mesh.Get(stage, "/World/" + path).GetFaceVertexIndicesAttr().Get()
        pieces.append(trimesh.Trimesh(vertices(stage, path), np.asarray(faces).reshape(-1, 3), process=False))
    return trimesh.util.concatenate(pieces)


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


def volume_mark(stage, ml):
    scale = frame(stage, "Measure/Frame/Graduation")
    ticks = vertices(stage, "Measure/Frame/Graduation/Visuals/Ticks")
    x = (ticks - scale[:3, 3]) @ scale[:3, 0]
    # The 34 mm bore determines the selected graduation's distance from zero.
    tick = ticks[abs(x - 1000 * ml / (np.pi * 17**2)) < .6]
    top = tick[tick[:, 2] > tick[:, 2].max() - .1]
    return top.mean(axis=0), face_normal(ticks)


def targets(stage, name, seed=None):
    """Reference point and outward normal in the assembled layout, in table-relative mm."""
    if name == "balance_scale":
        return {"poise and needle": zero_mark(stage)}
    if name == "set_dosing_volume":
        from tasks.definitions.set_dosing_volume import target_ml

        scale = frame(stage, "Measure/Frame/Graduation")
        zero = np.linalg.solve(frame(stage, "Measure/Frame"), scale)[0, 3]
        tag = {0: "left graduation", 13: "millilitre scale", 26: "right graduation"}[round(zero)]
        return {tag: volume_mark(stage, 50 if seed is None else target_ml(seed))}
    if name == "fit_clevis_pin":
        # The pin guide defines the fixed axis while the lug slides across it.
        axis = frame(stage, "Clevis/Frame")[:3, 1]
        pin = frame(stage, "Clevis/Pin")[:3, 3]
        lug = frame(stage, "Clevis/Lug/Bore")[:3, 3]
        return {"offset bore": (pin + axis * ((lug - pin) @ axis), axis)}
    if name == "insert_usb":
        from tasks.definitions.insert_usb import requested_port

        number = 2 if seed is None else requested_port(seed)
        port = frame(stage, f"MiniPC/Port{number}")
        return {"back panel": (port[:3, 3], port[:3, 0])}
    if name == "set_timer_dial":
        centre = frame(stage, "Timer/Knob")[:3, 3]
        normal = face_normal(vertices(stage, "Timer/Frame/Visuals/Markings"))
        return {tag: (centre, normal) for tag in ("read dial", "check dial")}
    raise ValueError(f"No inspection defined for {name}")


def hold_frames(views, tag, duration, step, last, stride=1):
    """Frame zero precedes any action. The next move starts *after* its start frame."""
    matches = [i for i, (_, label) in enumerate(views) if label == tag]
    if len(matches) != 1:
        raise ValueError(f"Expected one inspection at {tag!r}, found {len(matches)}")
    i = matches[0]
    # The pilot rounds to whole commands before the recorder samples substeps.
    first = (views[i][0] + round(duration / step)) * stride
    end = views[i + 1][0] * stride if i + 1 < len(views) else last
    if not 0 <= first <= end <= last:
        raise ValueError(f"Invalid hold at {tag!r}: {first} through {end}, last frame {last}")
    return range(first, end + 1)


def check_usb_bays(stage, poses):
    """Return minimum projected mouth dimensions across a full view of the three bays."""
    head = load_config().cameras["cam_head"]
    half = np.asarray(head.resolution) / 2
    focal = half / np.tan(np.radians(head.fov) / 2)
    port = frame(stage, "MiniPC/Port1")
    # Use the assembled rear-panel normal, including the case yaw.
    distance = (poses[:, :3, 3] - port[:3, 3]) @ port[:3, 0]
    if np.any(distance <= 0):
        raise ValueError("USB inspection did not reach the rear of the case")

    # At native resolution a legible number and an open slot must fit
    # together. Keep the lens off the case, even on the nearest layout.
    if np.any(distance < 80):
        raise ValueError("USB inspection lens under 80 mm from the panel")

    def project(points):
        delta = points[None, :, :] - poses[:, None, :3, 3]
        local = delta @ poses[:, :3, :3]
        if not np.isfinite(local).all() or np.any(local[:, :, 2] >= 0):
            raise ValueError("Invalid USB inspection pose")
        return focal * local[:, :, :2] / -local[:, :, 2:]

    ports = [frame(stage, f"MiniPC/Port{number}") for number in (1, 2, 3)]
    label_heights = []
    for number in (1, 2, 3):
        for part in ("Bezel", "Number"):
            pixels = project(vertices(stage, f"MiniPC/Port{number}/Visuals/{part}"))
            if np.any(abs(pixels) >= half):
                raise ValueError(f"Clipped rear bay {number} ({part}) in USB inspection")
            if part == "Number":
                label_heights.append(np.ptp(pixels[:, :, 1], axis=1))

    # Project each 12.5 by 5.12 mm mouth. Use the shorter of the two
    # long edges and the perpendicular distance between the edges.
    points = []
    for port in ports:
        y, z = port[:3, 1] * 6.25, port[:3, 2] * 2.56
        points.extend(port[:3, 3] + np.array([-y-z, y-z, y+z, -y+z]))
    corners = project(np.asarray(points)).reshape(-1, 4, 2)
    along = corners[:, [1, 2]] - corners[:, [0, 3]]
    across = corners[:, [3, 2]] - corners[:, [0, 1]]
    width = np.linalg.norm(along, axis=-1)
    if np.any(width < 24):
        raise ValueError("USB aperture narrower than 24 pixels")
    normal = np.stack([-along[:, :, 1], along[:, :, 0]], axis=2) / width[:, :, None]
    height = np.abs(normal @ across.transpose(0, 2, 1))
    if np.any(height < 9):
        raise ValueError("USB aperture shallower than 9 pixels")
    if np.min(label_heights) < 11:
        raise ValueError("USB port number under 11 pixels tall")
    for port in ports:
        rays = poses[:, :3, 3] - port[:3, 3]
        if np.any(rays @ port[:3, 0] <= np.linalg.norm(rays, axis=1) * np.cos(np.pi/4)):
            raise ValueError("USB inspection ray at least 45 degrees from aperture normal")
    return round(float(width.min()), 2), round(float(height.min()), 2)


def measure(name, seed, views, dt, cameras, *, stride=1):
    """Use observed poses in table coordinates, including the first frame after approach."""
    from pxr import Usd

    stage = Usd.Stage.CreateInMemory()
    load_task(name).setup(stage, seed=seed)
    plan = load_views(name, seed)
    head = load_config().cameras["cam_head"]
    focal = np.asarray(head.resolution) / (2 * np.tan(np.radians(head.fov) / 2))
    for tag, (point, normal) in targets(stage, name, seed).items():
        hold = hold_frames(views, tag, plan[tag]["t"], dt, len(cameras) - 1, stride)
        poses = cameras[hold.start:hold.stop]
        ray, axis = np.array([sight(pose, point, normal) for pose in poses]).T
        local = np.einsum("bi,bij->bj", point - poses[:, :3, 3], poses[:, :3, :3])
        if not np.isfinite(poses).all() or np.any(local[:, 2] >= 0):
            raise ValueError(f"{name} seed {seed}: invalid camera pose at {tag}")
        offsets = np.linalg.norm(focal * local[:, :2] / -local[:, 2:], axis=1)
        width = height = None
        if name == "insert_usb":
            width, height = check_usb_bays(stage, poses)
        else:
            for angles, limit, label in zip((ray, axis), LIMITS[name], ("target ray", "optical axis")):
                if not np.all(angles < limit):
                    i = int(np.argmax(angles))
                    raise ValueError(f"{name} seed {seed} frame {hold[i]}: {label} {angles[i]:.4f}° at {tag}")
        yield dict(task=name, seed=seed, view=tag, first_frame=hold[0], last_frame=hold[-1],
                   frames=len(hold), max_ray_deg=round(float(ray.max()), 5),
                   max_axis_deg=round(float(axis.max()), 5), max_offset_px=round(float(offsets.max()), 4),
                   min_mouth_width_px=width, min_mouth_height_px=height)


def recorded(folder):
    record = json.loads((folder / "result.json").read_text())
    actions = np.load(folder / "actions.npy", allow_pickle=False)
    check_path(actions[:, 14:], record)
    with np.load(folder / "trace.npz", allow_pickle=False) as data:
        cameras = np.stack([table(pose) for pose in data["world_from_lens_usd"]])
    stride = frames_per_step(record)
    if len(cameras) != len(actions) * stride + 1 or len(cameras) != record["frames"]:
        raise ValueError(f"Incomplete measured camera trace in {folder}")
    yield from measure(record["task"], record["seed"], record["views"], record["time_step"], cameras, stride=stride)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Demo gallery or a single recorded episode directory")
    root = parser.parse_args().directory
    if (root / "result.json").is_file():
        folders = [root]
    else:
        folders = [root / "episodes" / name for name in INSPECTIONS]
        for name in INSPECTIONS:
            folders.extend(sorted((root / "takes" / name).glob("*/")))
        folders = [p for p in folders if (p / "result.json").is_file()]
    if not folders:
        parser.error(f"No recorded inspections in {root}")
    rows = [row for folder in folders for row in recorded(folder)]
    output = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    output.writeheader()
    output.writerows(rows)
