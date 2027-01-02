"""Head movements use the camera robot's six joints. No camera cuts or screen-space correction."""

from pathlib import Path
from functools import lru_cache
import json

import numpy as np
from scipy.interpolate import PchipInterpolator

from env.motion.motion import smoothstep


MAX_ROLL_DEG = 8.


def peak_roll_deg(poses):
    return np.abs(np.degrees(np.arctan2(poses[:, 2, 0], poses[:, 2, 1]))).max()


def samples(joints, steps):
    spline = PchipInterpolator(np.linspace(0.0, 1.0, len(joints)), joints, axis=0)
    return spline(smoothstep(np.arange(1, steps + 1) / steps))


def trajectory(p, knots, seconds):
    start = p.current("C")
    joints = np.array([start, *knots])
    camera = p.chains["C"]
    if np.any(joints > camera.high + 1e-5) or np.any(joints < camera.low - 1e-5):
        raise ValueError("Camera path outside joint limits")
    q = samples(joints, round(seconds / p.env.dt))
    if np.any(np.abs(np.diff(np.vstack([start, q]), axis=0)) > camera.rate * p.env.dt):
        raise ValueError("Camera path too fast")
    return q


def move(p, segment):
    q = trajectory(p, segment["q"], segment["t"])
    if p.tracking:
        raise ValueError("The previous camera move is still in progress")
    # On low side views a parked wrist can cover the clue or block the lens.
    # Swing the idle arm out at the shoulder while the head descends.
    sides = segment.get("shoulders", {})
    if segment.get("track"):
        if sides:
            raise ValueError("A tracking shot cannot also move an idle arm")
        p.tracking.extend(q)
        return
    sweeps = {}
    for side, angle in sides.items():
        start = p.current(side)
        arm = p.chains[side]
        if not arm.low[0] <= angle <= arm.high[0]:
            raise ValueError("Shoulder target outside joint limits")
        u = np.arange(1, len(q) + 1) / len(q)
        if angle:
            u = np.minimum(2 * u, 1.0)
        else:
            u = np.maximum(2 * u - 1.0, 0.0)
        commands = np.tile(start, (len(q), 1))
        commands[:, 0] += (angle - start[0]) * smoothstep(u)
        sweeps[side] = commands
    for i, frame in enumerate(q):
        p.step(C=frame, **{side: rows[i] for side, rows in sweeps.items()})
    p.hold(segment.get("linger", 0.52), segment["tag"])


@lru_cache(maxsize=1)
def _head():
    from test.demos.kinematics import offline_chains

    return offline_chains()["C"]


def load_views(task, seed=None, camera=None):
    """Adapt the recorded camera stops to the placement of the instrument.

    A task may provide camera_offsets(seed) keyed by shot name. These are
    lens translations in table mm. Keep each shot's optical axis and roll,
    then blend joint corrections along its path so the camera never cuts.
    Passing no seed gives the original knots for planning.
    """
    from tasks.registry import load_task

    paths = json.loads(Path(__file__).with_name("paths.json").read_text())
    views = {view["tag"]: view for view in paths[task]}
    if seed is None:
        return views
    offsets = getattr(load_task(task, check_assets=False), "camera_offsets", None)
    if offsets is None:
        return views
    head = camera or _head()
    translations = offsets(seed)
    if unknown := translations.keys() - views.keys():
        raise ValueError(f"{task}: unknown camera stops {sorted(unknown)}")

    def translate(tag, q, delta):
        if not np.any(delta):
            return q
        goal = head.fk(q)
        goal[:3, 3] += delta
        solved = head.refine(goal, q)
        if solved is None:
            raise ValueError(f"{task} seed {seed}: unreachable lens position for {tag}")
        return solved

    start = np.zeros(3)
    last = head.home
    previous = np.zeros(6)
    for tag, view in views.items():
        end = np.asarray(translations.get(tag, (0., 0., 0.)))
        q = np.asarray(view["q"])
        u = np.arange(1, len(q) + 1)[:, None] / len(q)
        shift = translate(tag, q[-1], end) - q[-1]
        adjusted = np.clip(q + (1-u)*previous + u*shift, head.low, head.high)
        # Preserve the original blend unless the shifted swing tips the
        # horizon past the same limit used to accept the recording.
        path = samples(np.vstack([last, adjusted]), round(view["t"] * 50))
        if peak_roll_deg(np.stack([head.fk(row) for row in path])) > MAX_ROLL_DEG:
            # Apply the translations at either end in lens coordinates.
            # Keep the middle third of the swing clear of joint limits.
            delta = smoothstep(np.maximum(1-3*u, 0.))*start + smoothstep(np.maximum(3*u-2, 0.))*end
            adjusted = np.stack([translate(tag, knot, d) for knot, d in zip(q, delta, strict=True)])
        view["q"] = adjusted.tolist()
        start, previous, last = end, shift, adjusted[-1]
    return views
