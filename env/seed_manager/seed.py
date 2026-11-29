"""Reproducible, independent random choices for each environment setting."""

import random


def new_seed():
    return random.SystemRandom().randrange(2**31)


def sample_choice(seed, axis, options):
    # Independent streams preserve paired comparisons when another axis is pinned.
    return random.Random(f"{seed}/{axis}").choice(sorted(options))
