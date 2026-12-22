"""Mechanical fixtures. No camera motion, perception algorithms or task policies."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.registry import load_task
from test.physics.fixtures import add, check_mass, physics, scene


def stacks(ctx):
    """Gravity-load all four fill levels."""

    stage = scene(ctx)
    cases = []
    for n in (2, 3, 4, 5):
        x = (n-3.5)*185
        root = add(stage, f"Rack{n}", "coaster_caddy", x, 250)
        select_variant(root, "Level", n)
        for j in range(n):
            disk = f"Round{n}_{j}"
            add(stage, disk, "cork_round", x, 250, 14.1+10.2*j, j*42.)
            lower = f"Round{n}_{j-1}" if j else f"Rack{n}"
            cases.append((disk, lower, 10 if j else 14, n-j))
    with physics() as sim:
        bodies = sim.scene.rigid_objects
        mass = bodies["/World/Round2_0"].data.default_mass.item()
        check_mass(bodies["/World/Round2_0"], "cork_round", "default")
        views = [Contacts(sim, "/World/"+key, "/World/"+lower) for key, lower, _, _ in cases]
        force = []
        for tick in range(250):
            sim.step(render=False)
            if 55 <= tick < 90:
                force.append([view.read(.005).support[0, 2] for view in views])
        force = np.mean(force, axis=0)
        for i, (key, below, h, count) in enumerate(cases):
            relative = np.linalg.solve(body_pose(bodies["/World/"+below]), body_pose(bodies["/World/"+key]))
            np.testing.assert_allclose(relative[:3, 3]*1000, (0, 0, h), atol=.22)
            np.testing.assert_allclose(force[i], 9.81*mass*count, rtol=.05)
        print("Cork load through 5 layers (N)", force[len(cases)-5:len(cases)], flush=True)


def sequential_refill(ctx):
    """Release one spare at a time after the preceding layers have had time to sleep."""
    for seed in (0, 5):  # Two or one original layers, both needing three further releases.
        refill(ctx, seed)


def refill(ctx, seed):
    from tasks.definitions.restock_coasters import SPARES, layout

    task = load_task("restock_coasters")
    task.setup(scene(ctx), seed=seed)
    original, add = layout(seed)
    with physics() as sim:
        for _ in range(100):
            sim.step(render=False)
        task.reset(sim)
        for i, key in enumerate((None, *SPARES[:add])):
            if key:
                disk = sim.scene.rigid_objects["/World/"+key]
                base = sim.scene.rigid_objects["/World/BaseA"]
                pose = base.data.root_link_pose_w.clone()
                pose[:, 2] += .010*(original+i-1) + .003
                disk.write_root_link_pose_to_sim(pose)
                disk.write_root_velocity_to_sim(disk.data.root_vel_w.new_zeros((1, 6)))
            for _ in range(330):
                sim.step(render=False)
                outcome = task.evaluate()
            metrics = outcome.metrics
            print("Refill", key, metrics, flush=True)
            assert metrics["original_at_bottom"] and outcome.failure is None
            assert metrics["stacked"] == original+i
            # The initial stack can already be asleep when the evaluator binds its sensors.
            # The first falling spare must wake and load the entire stack.
            if key:
                assert metrics["supported_layers"] == original+i
            assert not outcome.success  # Gravity alone cannot supply evidence of a grasp.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        stacks(context)
        sequential_refill(context)
