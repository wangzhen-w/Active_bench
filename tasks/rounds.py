"""Resolve a reproducible experiment round or replay a specific task layout."""

from collections import defaultdict
from math import dist
import random

from env.seed import new_seed, validate_seed
from tasks.core.base_task import LayoutKey
from tasks.registry import task_class

DEFAULT_ROUNDS = 50


def _separated(key: LayoutKey, previous: LayoutKey) -> bool:
    """Compare two starts with the same initial control setting."""
    # Require a visible shift even when the target changes. For identical
    # targets, exceed the 2.2 mm tick pitch of the measuring gauge.
    spacing_mm = 3.0 if key.variant == previous.variant else 1.0
    offsets = zip(key.offsets_mm, previous.offsets_mm, strict=True)
    return any(dist(a, b) >= spacing_mm for a, b in offsets)


def round_layouts(task: str, seed: int, rounds: int = DEFAULT_ROUNDS) -> list[int]:
    """Draw distinct starts from a task-specific stream. Short runs use the same prefix."""
    validate_seed(seed, "experiment")
    if type(rounds) is not int or not 1 <= rounds <= DEFAULT_ROUNDS:
        raise ValueError(f"Expected 1 to {DEFAULT_ROUNDS} rounds, got {rounds!r}")
    definition = task_class(task)
    # Take disjoint batches of mechanical settings before starting another draw.
    capacity = definition.layout_count or DEFAULT_ROUNDS
    stream, batch = divmod(seed, max(1, capacity // DEFAULT_ROUNDS))
    start = batch * DEFAULT_ROUNDS
    rng = random.Random(f"layouts/{task}/{stream}")
    accepted = []
    settings = defaultdict(list)
    # Bound rejection sampling so a task with too few settings fails explicitly.
    for candidate in rng.sample(range(2**31), 10 * (start + DEFAULT_ROUNDS)):
        key = definition.layout_key(candidate)
        previous = settings[key.setting]
        if all(_separated(key, other) for other in previous):
            previous.append(key)
            accepted.append(candidate)
            if len(accepted) == start + rounds:
                return accepted[start:]
    raise ValueError(f"{task} produced only {len(accepted)} distinct starts, needed {start + rounds}")


def resolve_layout(task: str, seed: int | None, options: dict) -> int:
    """A seed alone replays a layout. With a round it names the whole experiment."""
    if "round" not in options:
        return new_seed() if seed is None else validate_seed(seed, "layout")
    index = options["round"]
    if type(index) is not int or not 0 <= index < DEFAULT_ROUNDS:
        raise ValueError(f"{task} round must be in [0, {DEFAULT_ROUNDS})")
    return round_layouts(task, seed, index + 1)[-1]
