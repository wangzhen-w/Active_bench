"""Development layouts and their historical sampling order."""

from functools import cache
from pathlib import Path
import random

import yaml

from env.seed import validate_seed

# Historical regression batches keep their original size as the benchmark evolves.
DEVELOPMENT_ROUNDS = 50
SEED_FILE = Path(__file__).with_name("seeds.yaml")


@cache
def _bank() -> dict[str, list[int]]:
    return yaml.safe_load(SEED_FILE.read_text(encoding="utf-8"))


def seeds_for(task: str) -> list[int]:
    """Return a fresh copy in the curated order, including paired counterexamples."""
    if task not in _bank():
        raise ValueError(f"No development layouts for {task!r} in {SEED_FILE}")
    seeds = list(_bank()[task])
    for seed in seeds:
        validate_seed(seed, f"{task} layout")
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError(f"Expected unique development seeds for {task} in {SEED_FILE}")
    return seeds


def development_layouts(task: str, seed: int = 0, rounds: int | None = DEVELOPMENT_ROUNDS) -> list[int]:
    """Replay the original development batches. Use rounds=None for the full bank."""
    validate_seed(seed, "experiment")
    bank = seeds_for(task)
    count = len(bank) if rounds is None else rounds
    if type(count) is not int or not 1 <= count <= len(bank):
        raise ValueError(f"{task} supports 1 to {len(bank)} development rounds, got {count!r}")
    if seed in (0, 1, 2) and len(bank) >= DEVELOPMENT_ROUNDS:
        return _regression_order(task, bank, seed)[:count]
    random.Random(f"order/{seed}/{task}").shuffle(bank)
    return bank[:count]


def _regression_order(task, registered, seed):
    """Deal consecutive 50-layout batches from one shuffled bank, then vary the order."""
    bank = list(registered)
    random.Random(f"order/0/{task}").shuffle(bank)
    orders = [bank]
    for run in range(1, seed + 1):
        start = run * DEVELOPMENT_ROUNDS % len(bank)
        rotated = bank[start:] + bank[:start]
        batch, spare = rotated[:DEVELOPMENT_ROUNDS], rotated[DEVELOPMENT_ROUNDS:]
        rng = random.Random(f"order/{run}/{task}")
        rng.shuffle(batch)
        # Avoid replaying the same placement at the same round in another run.
        while any(layout == earlier[i] for earlier in orders for i, layout in enumerate(batch)):
            rng.shuffle(batch)
        rng.shuffle(spare)
        orders.append(batch + spare)
    return orders[-1]
