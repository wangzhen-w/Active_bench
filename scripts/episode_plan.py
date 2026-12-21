"""Independent task and scene seeds. The full schedule never travels through a policy."""

import random

from env.seed import DEFAULT_ROUNDS, round_layouts

# Cross the workshop, lab and pantry with every layout. Skies and surface
# finishes may vary while each task retains its required table.
REFERENCE_SCENES = (1, 24, 49)


def select_layouts(task, registered, *, seed=None, rounds=None, seeds=None, all_layouts=False):
    """Use one experiment seed or an explicit sequence of replay seeds."""
    if seeds is not None:
        if seed is not None or rounds is not None or all_layouts:
            raise ValueError("Explicit --seeds cannot be combined with --seed, --rounds or --all-layouts")
        values = list(seeds)
        if (not values or any(type(s) is not int or not 0 <= s < 2**63 for s in values)
                or len(set(values)) != len(values)):
            raise ValueError("Expected unique, non-negative 63-bit layout seeds")
        return values
    if all_layouts and rounds is not None:
        raise ValueError("Choose either --rounds or --all-layouts")
    if rounds is None and not all_layouts:
        rounds = min(DEFAULT_ROUNDS, len(registered))
    return round_layouts(task, registered, 0 if seed is None else seed, rounds)


def scene_pool(mode, seeds):
    if mode == "clean":
        if seeds is not None:
            raise ValueError("Scene seeds require random scene mode")
        return [None]
    if mode != "random":
        raise ValueError(f"Unknown scene mode {mode!r}")
    values = list(REFERENCE_SCENES if seeds is None else seeds)
    if (not values or any(type(n) is not int or not 0 <= n < 2**63 for n in values)
            or len(set(values)) != len(values)):
        raise ValueError("Expected unique, non-negative 63-bit scene seeds")
    return values


def cases(task, mode, layout_seeds, scene_seeds, order_seed=None):
    pairs = [(layout, scene) for scene in scene_pool(mode, scene_seeds) for layout in layout_seeds]
    if order_seed is not None:
        random.Random(f"execution/{order_seed}/{task}").shuffle(pairs)
    return pairs


def episode_key(episode):
    return episode["seed"], episode["scene"].get("seed")


def start(env, layout_seed, scene_seed):
    if scene_seed is None:
        return env.reset(seed=layout_seed)
    return env.reset(seed=layout_seed, options={"scene_seed": scene_seed})
