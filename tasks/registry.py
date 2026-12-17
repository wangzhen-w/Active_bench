"""Discover tasks without starting Isaac Sim."""

from importlib import import_module
from pathlib import Path

import yaml

from .core.base_task import BaseTask

_ROOT = Path(__file__).parent


def list_tasks() -> list[str]:
    configs = {p.stem for p in (_ROOT / "config").glob("*.yaml") if p.is_file()}
    modules = {p.stem for p in (_ROOT / "definitions").glob("*.py") if p.is_file()}
    return sorted(name for name in configs & modules if name.isidentifier())


def load_task(name: str, *, check_assets=True) -> BaseTask:
    code = _ROOT / "definitions" / f"{name}.py"
    path = _ROOT / "config" / f"{name}.yaml"
    if not name.isidentifier() or not (code.is_file() or path.is_file()):
        raise ValueError(f"Unknown task {name!r}. Available: {', '.join(list_tasks())}")
    for file in (code, path):
        if not file.is_file():
            raise FileNotFoundError(f"Incomplete task: missing {file}")
    module = import_module(f"{__package__}.definitions.{name}")
    class_name = "".join(part.capitalize() for part in name.split("_"))
    task_type = getattr(module, class_name, None)
    if not isinstance(task_type, type) or not issubclass(task_type, BaseTask):
        raise TypeError(f"{code} must define {class_name} as a subclass of BaseTask")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    try:
        config = task_type.Config.model_validate(raw)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if check_assets:
        for obj in config.objects.values():
            if not obj.entry.is_file():
                raise FileNotFoundError(f"{path}: missing object {obj.entry}")
    return task_type(config)
