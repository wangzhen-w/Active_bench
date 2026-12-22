"""Discover tasks without starting Isaac Sim."""

from importlib import import_module
from pathlib import Path

import yaml

from .core.base_task import BaseTask, asset_entry

_ROOT = Path(__file__).parent

# Sample different reasons to change view without counting several variants of
# the same dial-reading problem. New definitions always join "all" automatically.
CORE_TASKS = (
    "align_dual_monitors",
    "unplug_fan",
    "aim_spotlight",
    "hang_picture",
    "connect_monitor_power",
    "clear_printer_jam",
    "recover_remote",
    "serve_tea_tin",
    "balance_scale",
    "build_card_house",
    "complete_domino_chain",
    "fit_clevis_pin",
    "mark_surface_defect",
)


def list_tasks(suite: str = "all") -> list[str]:
    configs = {p.stem for p in (_ROOT / "config").glob("*.yaml") if p.is_file()}
    modules = {p.stem for p in (_ROOT / "definitions").glob("*.py") if p.is_file()}
    available = {name for name in configs & modules if name.isidentifier()}
    if suite == "all":
        return sorted(available)
    if suite != "core":
        raise ValueError(f"Unknown suite {suite!r}. Choose 'core' or 'all'.")
    missing = set(CORE_TASKS) - available
    if missing:
        raise FileNotFoundError(f"Incomplete core tasks: {', '.join(sorted(missing))}")
    return list(CORE_TASKS)


def task_class(name: str) -> type[BaseTask]:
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
