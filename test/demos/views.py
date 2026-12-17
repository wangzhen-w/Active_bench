"""Head movements use the camera robot's six joints. No camera cuts or screen-space correction."""

from pathlib import Path
import json

import numpy as np
from scipy.interpolate import PchipInterpolator

from env.motion.motion import smoothstep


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


def load_views(task):
    """Joint knots for each observation action used by a task's play_once."""
    paths = json.loads(Path(__file__).with_name("paths.json").read_text())
    return {view["tag"]: view for view in paths[task]}
