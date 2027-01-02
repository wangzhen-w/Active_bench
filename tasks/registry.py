"""Discover tasks without starting Isaac Sim."""

from importlib import import_module
from pathlib import Path

import yaml

from .categories import CATEGORY_BY_CUE, CATEGORY_LABELS
from .core.base_task import BaseTask, asset_entry

_ROOT = Path(__file__).parent
SUITES = ("all", "core", *CATEGORY_LABELS)

# Sample different ways of obtaining evidence by looking, manipulating and probing. New definitions always join "all" automatically.
CORE_TASKS = (
    "align_dual_monitors",
    "hang_picture",
    "connect_monitor_power",
    "clear_printer_jam",
    "recover_remote",
    "balance_scale",
    "build_card_house",
    "steady_monitor_riser",
    "fit_clevis_pin",
    "mark_surface_defect",
    "play_claw_machine",
    "recover_screw",
)


def installed_tasks() -> list[str]:
    """Discover active tasks with both a configuration and an implementation."""
    configs = {p.stem for p in (_ROOT / "config").glob("*.yaml") if p.is_file()}
    modules = {p.stem for p in (_ROOT / "definitions").glob("*.py") if p.is_file()}
    return sorted(name for name in configs & modules if name.isidentifier())


def list_tasks(suite: str = "all") -> list[str]:
    """Scored active-perception tasks only."""
    available = installed_tasks()
    if suite == "all":
        return available
    if suite in CATEGORY_LABELS:
        return [name for name in available
                if CATEGORY_BY_CUE[load_task(name, check_assets=False).config.cue.kind] == suite]
    if suite != "core":
        raise ValueError(f"Unknown suite {suite!r}. Choose from {', '.join(SUITES)}.")
    missing = set(CORE_TASKS).difference(available)
    if missing:
        raise FileNotFoundError(f"Incomplete core tasks: {', '.join(sorted(missing))}")
    return list(CORE_TASKS)


def task_class(name: str) -> type[BaseTask]:
    code = _ROOT / "definitions" / f"{name}.py"
    path = _ROOT / "config" / f"{name}.yaml"
    if not name.isidentifier() or not (code.is_file() or path.is_file()):
        raise ValueError(f"Unknown task {name!r}. Available: {', '.join(installed_tasks())}")
    for file in (code, path):
        if not file.is_file():
            raise FileNotFoundError(f"Incomplete task: missing {file}")
    module = import_module(f"{__package__}.definitions.{name}")
    class_name = "".join(part.capitalize() for part in name.split("_"))
    task_type = getattr(module, class_name, None)
    if not isinstance(task_type, type) or not issubclass(task_type, BaseTask):
        raise TypeError(f"{code} must define {class_name} as a subclass of BaseTask")
    return task_type


def load_task(name: str, *, check_assets=True) -> BaseTask:
    task_type = task_class(name)
    path = _ROOT / "config" / f"{name}.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    try:
        config = task_type.Config.model_validate(raw)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if check_assets:
        for obj in config.objects.values():
            for asset in obj.asset_ids:
                entry = asset_entry(asset)
                if not entry.is_file():
                    raise FileNotFoundError(f"{path}: missing object {entry}")
    return task_type(config)
