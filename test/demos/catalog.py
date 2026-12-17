"""The run order, registered demonstration seeds and annotated film frames."""

from pathlib import Path

import yaml

from tasks.registry import list_tasks


CATALOG = yaml.safe_load(Path(__file__).with_suffix(".yaml").read_text(encoding="utf-8"))


def select_tasks(names):
    """Use the same order and task selection for recording, replay and web copies."""
    tasks = list(names)
    if not tasks or tasks == ["all"]:
        return list(CATALOG)
    if tasks == ["core"]:
        tasks = list_tasks("core")
    if len(set(tasks)) != len(tasks) or not set(tasks) <= CATALOG.keys():
        raise ValueError("Choose core, all or unique names from " + ", ".join(CATALOG))
    return tasks


def moments(record):
    """Return four zero-based frame numbers for this exact episode."""
    marks = record["phases"]
    last = record["frames"] - 1
    selected = [("initial", 0, "初始视角")]
    for stem, (phase, offset, text) in zip(
        ("cue", "action"), CATALOG[record["task"]]["moments"], strict=True
    ):
        (match,) = (n for n, label in marks if label == phase)
        frame = match + offset
        if not selected[-1][1] < frame < last:
            raise ValueError(f"{record['task']}: invalid frame for {phase!r}")
        selected.append((stem, frame, text))
    return [*selected, ("outcome", last, "最终状态")]
