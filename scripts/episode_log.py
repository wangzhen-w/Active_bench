"""Keep completed episodes across interruptions without treating a partial run as a result."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from scripts.episode_plan import episode_key


def _partial_path(output):
    return output.with_name(output.name + ".partial")


def read_report(output: Path):
    """An interrupted rerun can leave the previous report at the requested path."""
    partial = _partial_path(output)
    if partial.exists():
        raise ValueError(f"Found {partial}. Resume the pending run before comparing {output}.")
    return json.loads(output.read_text(encoding="utf-8"))


def _replace(path, text):
    # Write in the same directory so a reader sees either the old or the new file.
    stream = NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(text + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
        # A reboot can otherwise lose the new directory entry after the rename.
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temp.unlink(missing_ok=True)


class EpisodeLog:
    """One output file and a sibling .partial file. Only the evaluator accesses these records."""

    def __init__(self, output: Path, settings: dict, *, resume: bool):
        self.output = output
        self.partial = _partial_path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        if resume:
            data = json.loads(self.partial.read_text(encoding="utf-8"))
            if data["settings"] != settings:
                raise ValueError(f"Run settings changed since {self.partial}")
            self.data = data
        else:
            if self.partial.exists():
                raise FileExistsError(f"{self.partial} exists. Use --resume or a different --output path.")
            self.data = {"settings": settings, "completed": {}}

    def episodes(self, task, step_seconds, plan):
        schedule = [list(pair) for pair in plan]
        saved = self.data["completed"].setdefault(
            task, {"step_seconds": step_seconds, "schedule": schedule, "episodes": []})
        episodes = saved["episodes"]
        if saved["step_seconds"] != step_seconds:
            raise ValueError(f"Control period changed for {task}")
        if saved["schedule"] != schedule or [episode_key(e) for e in episodes] != plan[:len(episodes)]:
            raise ValueError(f"Saved episodes do not match the seed order for {task}")
        return episodes

    def save(self):
        _replace(self.partial, json.dumps(self.data, ensure_ascii=False, allow_nan=False))

    def finish(self, text):
        _replace(self.output, text)
        self.partial.unlink(missing_ok=True)
