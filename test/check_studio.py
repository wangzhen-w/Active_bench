"""Audit a rendered review against the installed task, camera and scene configuration, without Kit."""

import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image
from pxr import Usd
import yaml

from env.camera.config import load_config
from env.scene.composition import compose_scene
from tasks.registry import list_tasks, load_task
from test.object_gallery import OBJECTS, catalogue, sources
from test.render_scene_views import studies


def video_info(path):
    args = ["ffprobe", "-v", "error", "-threads", "1", "-count_frames", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames", "-of", "json", str(path)]
    stream, = json.loads(subprocess.check_output(args))["streams"]
    return stream["width"], stream["height"], Fraction(stream["r_frame_rate"]), int(stream["nb_read_frames"])


def check_lens(camera, matrix):
    w, h = camera.resolution
    fx, fy = np.array([w, h]) / 2 / np.tan(np.radians(camera.fov) / 2)
    np.testing.assert_allclose(matrix, [[fx, 0., w/2], [0., fy, h/2], [0., 0., 1.]], atol=.01)


def check_rgb(folder, pose, camera):
    pose = np.array(pose)
    np.testing.assert_allclose(pose[3], [0, 0, 0, 1])
    np.testing.assert_allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=1e-5)
    assert np.linalg.det(pose[:3, :3]) > 0
    with Image.open(folder) as image:
        assert image.size == tuple(camera.resolution) and image.mode == "RGB", folder
        image.verify()


def check(root):
    specs = yaml.safe_load(Path(__file__).with_name("task_views.yaml").read_text())
    assert sorted(specs) == list_tasks()
    cams = load_config().cameras
    head = cams["cam_head"]
    stage = compose_scene(Usd.Stage.CreateInMemory())
    clean = stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
    counts, trajectories = Counter(), {}
    for name, spec in specs.items():
        folder = root / "tasks" / name
        report = json.loads((folder / "views.json").read_text())
        task = load_task(name)
        assert report["seed"] == spec["seed"] in task.config.evaluation_seeds, name
        with Usd.EditContext(stage, stage.GetSessionLayer()):
            task.setup(stage, seed=spec["seed"])
            assert report["instruction"] == task.instruction
        stage.GetSessionLayer().Clear()
        limits = task.config.scene_limits
        task_scene = clean
        if any(clean[key] not in options for key, options in limits.items()):
            custom = compose_scene(Usd.Stage.CreateInMemory(), limits=limits)
            task_scene = custom.GetDefaultPrim().GetCustomDataByKey("activeBench:environment")
        assert report["kind"] == task.config.cue.kind and report["scene"] == task_scene, name
        assert report["cameras"].keys() == cams.keys()
        for channel, view in report["cameras"].items():
            check_lens(cams[channel], view["intrinsics"])
            check_rgb(folder / (channel + ".png"), view["world_from_lens_usd"], cams[channel])
            counts["reset"] += 1
        for view, shot in zip(report["shots"], spec["shots"], strict=True):
            assert view["caption"] == shot["caption"], name
            check_rgb(folder / view["file"], view["world_from_lens_usd"], head)
            counts["cue"] += 1
    for study, seed, name, kind in studies():
        folder = root / "scenes" / study
        record = json.loads((folder / "views.json").read_text())
        assert record["task"] == name and record["seed"] == specs[name]["seed"] and record["study"] == kind
        compose_scene(stage, mode="clean" if seed is None else "random", seed=seed,
                      limits=load_task(name).config.scene_limits)
        assert record["scene"] == stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment"), study
        check_lens(head, record["intrinsics"])
        for frame, pose in record["world_from_lens_usd"].items():
            check_rgb(folder / (frame + ".png"), pose, head)
            counts[kind] += 1
        if kind == "reflection":
            motion = record["motion"]
            frames = motion["camera_arm"]
            assert len(frames) == motion["frames"]["cue"] + 1
            commands = np.array([row["target_rad"] for row in frames])
            np.testing.assert_allclose(commands, trajectories.setdefault(name, commands), atol=1e-5)
            for label in ("translate", "cue"):
                i = motion["frames"][label]
                np.testing.assert_allclose(frames[i]["measured_rad"], commands[i], atol=.012)
            if motion["video"]:
                rate = 1 / Fraction(str(motion["control_period_s"]))
                for path in (folder / "motion.mp4", *folder.glob("motion.webm")):
                    assert video_info(path) == (*head.resolution, rate, len(frames)), path
                    counts["videos"] += 1
    folder = root / "materials"
    if folder.is_dir():
        samples = json.loads((folder / "samples.json").read_text())
        check_lens(head, samples["intrinsics"])
        assert samples["scene"] == clean
        for material in samples["samples"]:
            check_rgb(folder / (material + ".png"), samples["world_from_lens_usd"], head)
            counts["material"] += 1
    folder = root / "objects"
    if folder.is_dir():
        data = json.loads((folder / "catalog.json").read_text(encoding="utf-8"))
        assert data == catalogue(), "Object catalogue does not match the installed USD assets"
        for rel in sources(data):
            assert (folder / rel).read_bytes() == (OBJECTS / rel).read_bytes(), rel
            if rel.suffix == ".png":
                counts["texture"] += 1
        counts["product"] = len(data["products"])
    print("Verified original frames, camera settings and included assets:", dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    check(parser.parse_args().directory)
