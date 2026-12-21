"""Reproducible, independent random choices for each environment setting."""

import random

BENCHMARK_SEEDS = (0, 1, 2)
DEFAULT_ROUNDS = 50


def new_seed():
    return random.SystemRandom().randrange(2**31)


def sample_choice(seed, axis, options):
    # Independent streams preserve paired comparisons when another axis is pinned.
    return random.Random(f"{seed}/{axis}").choice(sorted(options))


def sample_uniform(seed, axis, lo, hi):
    """Independent bounded displacement in the task's units (millimetres or degrees)."""
    if lo > hi:
        raise ValueError(f"Reversed interval for {axis}: {lo} > {hi}")
    return round(random.Random(f"{seed}/{axis}").uniform(lo, hi), 3)


def sample_xy(seed, axis, x_mm, y_mm):
    """Planar displacement within a rectangle about a fixture's nominal position."""
    return (sample_uniform(seed, axis+".x", -x_mm, x_mm),
            sample_uniform(seed, axis+".y", -y_mm, y_mm))


def _benchmark_order(task, registered, seed):
    """Deal consecutive 50-layout batches from one shuffled bank, then vary the order."""
    bank = list(registered)
    random.Random(f"order/0/{task}").shuffle(bank)
    orders = [bank]
    for run in range(1, seed + 1):
        start = run * DEFAULT_ROUNDS % len(bank)
        rotated = bank[start:] + bank[:start]
        batch, spare = rotated[:DEFAULT_ROUNDS], rotated[DEFAULT_ROUNDS:]
        rng = random.Random(f"order/{run}/{task}")
        rng.shuffle(batch)
        # Avoid replaying the same placement at the same round in another run.
        while any(layout == earlier[i] for earlier in orders for i, layout in enumerate(batch)):
            rng.shuffle(batch)
        rng.shuffle(spare)
        orders.append(batch + spare)
    return orders[-1]


def round_layouts(task, registered, seed, rounds=None):
    """Sample verified layouts without replacement. A shorter run is the same prefix."""
    if type(seed) is not int or not 0 <= seed < 2**63:
        raise ValueError("Expected a non-negative 63-bit experiment seed")
    if len(set(registered)) != len(registered):
        raise ValueError(f"Duplicate registered layout seeds for {task}")
    count = len(registered) if rounds is None else rounds
    if type(count) is not int or not 1 <= count <= len(registered):
        raise ValueError(f"{task} supports 1 to {len(registered)} distinct rounds, got {count}")
    if seed in BENCHMARK_SEEDS and len(registered) >= DEFAULT_ROUNDS:
        return _benchmark_order(task, registered, seed)[:count]
    layouts = list(registered)
    random.Random(f"order/{seed}/{task}").shuffle(layouts)
    return layouts[:count]


def resolve_layout(task, registered, seed, options):
    """A plain Gym reset replays one layout. An indexed reset addresses an experiment round."""
    if "round" not in options:
        if seed is not None and (type(seed) is not int or not 0 <= seed < 2**63):
            raise ValueError("Expected a non-negative 63-bit layout seed")
        return new_seed() if seed is None else seed
    index = options["round"]
    if type(index) is not int or not 0 <= index < len(registered):
        raise ValueError(f"{task} round must be in [0, {len(registered)})")
    return round_layouts(task, registered, seed)[index]
