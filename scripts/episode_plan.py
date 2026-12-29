"""Select task rounds and pair them with scene seeds outside the policy."""

import random

from env.robot.config import ARM_MODELS, RIGS
from env.seed import validate_seed
from tasks.registry import task_class
from tasks.rounds import DEFAULT_ROUNDS, round_layouts


def add_robot_options(parser):
    """Use the same rig selection for policy runs and scene checks."""
    parser.add_argument("--rig", choices=RIGS, default="camera_arm",
                        help="Head on a Piper arm (default) or a static stand. Both wrists keep cameras.")
    parser.add_argument("--robot", choices=ARM_MODELS, default="x5", help="Model of both manipulating arms (default x5)")


def _explicit_seeds(seeds, kind):
    values = [validate_seed(seed, kind) for seed in seeds]
    if not values or len(set(values)) != len(values):
        raise ValueError(f"Expected at least one {kind} seed and no duplicates")
    return values


def select_layouts(task, *, seed=None, rounds=None, seeds=None):
    """Use a single experiment seed or replay an exact list of layout seeds."""
    if seeds is not None:
        if seed is not None or rounds is not None:
            raise ValueError("Explicit --seeds cannot be combined with --seed or --rounds")
        task_class(task)
        return _explicit_seeds(seeds, "layout")
    return round_layouts(task, 0 if seed is None else seed, DEFAULT_ROUNDS if rounds is None else rounds)


def scene_pool(mode, seeds):
    """None means one reproducible random scene for each layout."""
    if mode == "clean":
        if seeds is not None:
            raise ValueError("Scene seeds require random scene mode")
        return [None]
    if mode != "random":
        raise ValueError(f"Unknown scene mode {mode!r}")
    return None if seeds is None else _explicit_seeds(seeds, "scene")


def cases(task, mode, layout_seeds, scene_seeds, order_seed=None):
    scenes = scene_pool(mode, scene_seeds)
    if scenes is None:
        pairs = [(layout, layout) for layout in layout_seeds]
    else:
        pairs = [(layout, scene) for scene in scenes for layout in layout_seeds]
    if order_seed is not None:
        validate_seed(order_seed, "order")
        random.Random(f"execution/{order_seed}/{task}").shuffle(pairs)
    return pairs


def episode_key(episode):
    return episode["seed"], episode["scene"].get("seed")


def start(env, layout_seed, scene_seed):
    if scene_seed is None:
        return env.reset(seed=layout_seed)
    return env.reset(seed=layout_seed, options={"scene_seed": scene_seed})
