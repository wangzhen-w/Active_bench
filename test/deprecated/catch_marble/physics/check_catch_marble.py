"""Passive mechanism tests in Isaac Sim.

Force-limited fixture pads contact the actual handles, lid and socket. The pads
stand in for fingers in the contact views. No camera, planner or VLA is used.
"""

import argparse
from unittest.mock import patch

import numpy as np
from tasks.definitions.catch_marble import LANES_MM

from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.registry import load_task
from test.physics.fixtures import check_mass, physics, ram, scene, slide
from test.layouts.bank import seeds_for


def initialize(sim, task, pads):
    for _ in range(100):
        sim.step(render=False)
    for name in task.objects:
        key = task.lane if name == "Run" else "default"
        check_mass(sim.scene.rigid_objects["/World/"+name], task.config.objects[name].asset, key)
    paths = ["/World/"+name for name in pads]
    pairs = [(i, i+1) for i in range(0, len(pads), 2)]
    with patch("tasks.core.contact_sensors.robot_links", return_value=(paths, pairs)):
        task.reset(sim)


def marble(ctx, seed, miss=False):
    stage = scene(ctx)
    task = load_task("catch_marble")
    task.setup(stage, seed=seed)
    lane = LANES_MM[task.lane]
    distance = (-lane if miss else lane)-task.start_mm
    sign = np.sign(distance)

    def pusher(name, x, y, z):
        origin = (-.115-.001*y, .001*x, .76504+.001*z)
        pad = ram(stage, name, origin, (.010, .014, .022))
        return slide(stage, pad, None, "X", origin, 3000., 28., 6.)

    gate = pusher("GatePad", 161, 94, 138)
    cup = pusher("CupPad", -233, task.start_mm-21*sign, 61)
    with physics() as sim:
        initialize(sim, task, ["GatePad", "CupPad"])
        at_window = at_rim = None
        for step in range(4000):
            t = step*sim.control_dt
            gate.Set(float(-.001*np.clip(min((t-.20)*100, (1.3-t)*100), 0, 26)))
            if at_window is not None:
                # Apply a 130 mm/s slide after 160 ms. Measure the available
                # travel time from X=0 on the track to the 66 mm high cup rim.
                timer = t-at_window-.16
                end = abs(distance)+4
                ds = np.clip(min(timer*130, end-(timer-.95)*80), 0, end)
                cup.Set(-.001*float(sign*ds))
            sim.step(render=False)
            result = task.evaluate()
            x, y, z = np.linalg.solve(body_pose(task._run), body_pose(task._ball))[:3, 3]*1000
            if x <= 0 and at_window is None:
                at_window = t
                assert abs(y-lane) < 2.2 and 108 < z < 110
            if z < 66 and at_rim is None:
                at_rim = t
            if not miss:
                assert z >= 38.6, (seed, z)
            if result.success or result.failure:
                break
        print("Ball", seed, "window to rim (s)", round(at_rim-at_window, 3), result, flush=True)
        assert at_rim-at_window > 1.
        if miss:
            assert result.failure == "missed_cup"
        else:
            assert result.success
            assert abs(result.metrics["cup_mm"]-lane) < 3
            assert result.metrics["stable_seconds"] >= .5


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        for number in seeds_for("catch_marble"):
            marble(context, number)
        marble(context, 1, miss=True)
