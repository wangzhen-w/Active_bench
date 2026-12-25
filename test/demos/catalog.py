"""The run order, registered demonstration seeds and annotated film frames."""

from pathlib import Path

import yaml

from tasks.registry import list_tasks, load_task


CATALOG = yaml.safe_load(Path(__file__).with_suffix(".yaml").read_text(encoding="utf-8"))
DEMO_SUITES = ("all", "core", "probes")
# Every selected view retains the full 640 x 480 native frame.
PANEL_ORIGINS = {"left": (0, 480), "right": (640, 480), "observer": (640, 0)}
CAMERAS = {"head": "头部", "left": "左腕", "right": "右腕", "observer": "旁观"}
ACTION_HZ = 25
DEFAULT_VIDEO_FPS = 2 * ACTION_HZ
VIDEO_RATES = (ACTION_HZ, DEFAULT_VIDEO_FPS)


def frames_per_step(record):
    """Phases and camera plans use action indices. The movies can sample twice as often."""
    if record["time_step"] != 1 / ACTION_HZ or record["fps"] not in VIDEO_RATES:
        raise ValueError("Expected 25 Hz commands and 25 or 50 fps video")
    return int(record["fps"]) // ACTION_HZ


def select_tasks(names):
    """Use the same order and task selection for recording, replay and web copies."""
    tasks = list(names)
    if not tasks or tasks == ["all"]:
        return list(CATALOG)
    if tasks == ["probes"]:
        return [key for key in CATALOG if load_task(key, check_assets=False).config.cue.kind == "probe"]
    if tasks == ["core"]:
        tasks = list_tasks("core")
    if len(set(tasks)) != len(tasks) or not set(tasks) <= CATALOG.keys():
        raise ValueError("Choose core, probes, all or unique names from " + ", ".join(CATALOG))
    return tasks


def moments(record):
    """Return four zero-based frame numbers for this exact episode."""
    marks = record["phases"]
    last = record["frames"] - 1
    stride = frames_per_step(record)
    selected = [("initial", 0, "初始视角")]
    for stem, (phase, offset, text) in zip(
        ("cue", "action"), CATALOG[record["task"]]["moments"], strict=True
    ):
        (match,) = (n for n, label in marks if label == phase)
        frame = (match + offset) * stride
        if not selected[-1][1] < frame < last:
            raise ValueError(f"{record['task']}: invalid frame for {phase!r}")
        selected.append((stem, frame, text))
    return [*selected, ("outcome", last, "最终状态")]
