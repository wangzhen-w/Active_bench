"""Independent task and scene seeds. The full schedule never travels through a policy."""

import random

# One workshop, lab and pantry. Distinct skies, benches and surfaces. Each is crossed
# with every task layout so a background cannot predict the correct answer.
REFERENCE_SCENES = (1, 24, 49)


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
        random.Random(f"order/{order_seed}/{task}").shuffle(pairs)
    return pairs


def episode_key(episode):
    return episode["seed"], episode["scene"].get("seed")


def start(env, layout_seed, scene_seed):
    if scene_seed is None:
        return env.reset(seed=layout_seed)
    return env.reset(seed=layout_seed, options={"scene_seed": scene_seed})
