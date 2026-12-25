"""Small checks for the current development cycle."""

from functools import cache
from pathlib import Path
import random

import yaml

from env.seed import validate_seed

DEVELOPMENT_ROUNDS = 2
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
    """Seed zero starts with the demo. Other seeds shuffle only the retained cases."""
    validate_seed(seed, "experiment")
    bank = seeds_for(task)
    count = len(bank) if rounds is None else rounds
    if type(count) is not int or not 1 <= count <= len(bank):
        raise ValueError(f"{task} supports 1 to {len(bank)} development rounds, got {count!r}")
    if seed:
        random.Random(f"order/{seed}/{task}").shuffle(bank)
    return bank[:count]
