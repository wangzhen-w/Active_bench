"""Finish passive settling before exposing a reset observation."""

import numpy as np

from tasks.core.base_task import body_pose


def motion_mm(start, current, radii_mm):
    """Bound travel of any point within the given radius of each body origin."""
    translation = np.linalg.norm(current[:, :3, 3] - start[:, :3, 3], axis=1) * 1000
    # The Frobenius norm of the rotation difference is sqrt(2) times the
    # chord swept by a unit vector perpendicular to the relative axis.
    chord = np.linalg.norm(current[:, :3, :3] - start[:, :3, :3], axis=(1, 2)) / np.sqrt(2)
    return translation + radii_mm * chord


def settle_bodies(simulation, steps, radii_mm, *, tolerance_mm=.08, timeout_s=10.):
    """Run gravity and contacts until every tracked body holds still for one reset window.

    Keys are world paths, values are radii in mm. Use zero for a homogeneous
    sphere whose spin does not affect the visible outline. Nothing is frozen
    or moved directly. This is only for objects with passive initial motion.
    """
    bodies = [simulation.scene.rigid_objects[path] for path in radii_mm]
    radii = np.array(list(radii_mm.values()))
    frame = simulation.settings.render_interval // simulation.settings.decimation

    def poses():
        return np.stack([body_pose(body) for body in bodies])

    start = poses()
    quiet = 0
    for _ in range(round(timeout_s / (frame * simulation.control_dt))):
        for _ in range(frame):
            simulation.step(render=False)
        current = poses()
        travel = motion_mm(start, current, radii)
        if travel.max() > tolerance_mm:
            start, quiet = current, 0
        else:
            quiet += frame
            if quiet >= steps:
                # Let temporal antialiasing see the resting pose before the
                # policy gets its first image. These renders use no task time.
                for _ in range(steps // frame):
                    simulation.render()
                return
    path = list(radii_mm)[travel.argmax()]
    raise RuntimeError(f"{path} did not settle in {timeout_s:g} s")
