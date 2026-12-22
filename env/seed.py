"""Reproducible, independent random choices for each environment setting."""

import random


def validate_seed(seed: int, kind: str) -> int:
    if type(seed) is not int or not 0 <= seed < 2**63:
        raise ValueError(f"Expected a non-negative 63-bit {kind} seed")
    return seed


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
