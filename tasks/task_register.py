"""Discover tasks without starting Isaac Sim."""

from importlib import import_module
from pathlib import Path

import yaml

from .base import BaseTask

_ROOT = Path(__file__).parent


def list_tasks() -> list[str]:
    configs = {p.stem for p in (_ROOT / "config").glob("*.yaml") if p.is_file()}
    modules = {p.stem for p in (_ROOT / "tasks").glob("*.py") if p.is_file()}
    return sorted(name for name in configs & modules if name.isidentifier())


def load_task(name: str, *, check_assets=True) -> BaseTask:
    code = _ROOT / "tasks" / f"{name}.py"
    path = _ROOT / "config" / f"{name}.yaml"
    if not name.isidentifier() or not (code.is_file() or path.is_file()):
        raise ValueError(f"Unknown task {name!r}. Available: {', '.join(list_tasks())}")
    for file in (code, path):
        if not file.is_file():
            raise FileNotFoundError(f"Incomplete task: missing {file}")
    module = import_module(f"{__package__}.tasks.{name}")
    if not isinstance(getattr(module, "Task", None), type) or not issubclass(module.Task, BaseTask):
        raise TypeError(f"{module.__file__} must define a Task subclass of BaseTask")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    try:
        config = module.Task.Config.model_validate(raw)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if check_assets:
        for obj in config.objects.values():
            if not obj.entry.is_file():
                raise FileNotFoundError(f"{path}: missing object {obj.entry}")
    return module.Task(config)
