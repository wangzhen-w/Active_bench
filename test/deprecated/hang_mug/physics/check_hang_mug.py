"""Mechanical fixtures. No camera motion, perception algorithms or task policies."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, select_variant
from tasks.registry import load_task
from test.physics.fixtures import add, physics, scene


def hanging(ctx):
    # Release through the loop, then let gravity turn the mug. The control in front of
    # the retaining knob must drop onto the base even though it looks aligned from the end.
    stage = scene(ctx)
    cases = [("left", -76, 6), ("middle", 0, 6), ("right", 76, 6), ("middle", 0, -64)]
    for i, (name, peg_x, y) in enumerate(cases):
        x0 = -180 + 355*(i//2)
        y0 = -202 + 393*(i%2)
        rack = add(stage, f"Shelf{i}", "mug_shelf", x0, y0)
        select_variant(rack, "Hook", name)
        add(stage, f"Cup{i}", "espresso_mug", x0+peg_x-42, y0+y, 80)
    task = load_task("hang_mug")
    with physics() as sim:
        bodies = sim.scene.rigid_objects
        for _ in range(1000):
            sim.step(render=False)
        for i, (name, peg_x, y) in enumerate(cases):
            cup, rack = bodies[f"/World/Cup{i}"], bodies[f"/World/Shelf{i}"]
            rel = np.linalg.solve(body_pose(rack), body_pose(cup))
            task._peg = np.eye(4)
            task._peg[:3, 3] = (peg_x/1000, .048, .112)
            ok, values = task.placement(rel)
            speed = float(cup.data.root_lin_vel_w[0].norm())
            spin = float(cup.data.root_ang_vel_w[0].norm())
            print("Mug", name, y, ok, values, "speed,spin", speed, spin, flush=True)
            assert ok == (y > 0)
            if ok:
                assert 1000*speed < task.config.success.linear_mm_s
                assert spin < task.config.success.angular_rad_s


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        hanging(context)
