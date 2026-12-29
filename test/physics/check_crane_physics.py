"""A powered winch and physical GO switch, with a correctly or incorrectly aimed trolley."""

import argparse

import numpy as np

from env.scene.composition import compose_scene
from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.definitions.play_claw_machine import FRONT, layout, ramp
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import check_mass, physics, ram, slide


def trial(ctx, seed, *, wrong):
    """Drive the bridge to the chosen seat. Only contacts can bring back a prize."""
    from pxr import UsdGeom

    ctx.new_stage()
    stage = ctx.get_stage()
    task = load_task("play_claw_machine")
    compose_scene(stage, limits=task.config.scene_limits)
    task.setup(stage, seed=seed)
    switch = task.objects["Crane"].GetChild("Button")
    cap = UsdGeom.XformCache().GetLocalToWorldTransform(switch).ExtractTranslation()
    start = tuple(np.asarray(cap)+[0., 0., .028])
    finger = ram(stage, "Press", start, (.014, .014, .016))
    push = slide(stage, finger, None, "Z", start, 4100., 24., 9.)
    with physics() as sim:
        for _ in range(125):
            sim.step(render=False)
        task.reset(sim)
        bodies = sim.scene.rigid_objects
        check_mass(bodies["/World/Bear"], "plush_bear", "default")
        case = bodies["/World/Crane/Case"]
        winch = task.controller

        def local(name):
            return np.linalg.solve(body_pose(case), body_pose(bodies["/World/"+name]))[:3, 3]*1000.

        # Use the other depth at the same lateral position for the miss.
        seats = list(FRONT)
        i = layout(seed)
        seats[0], seats[i] = seats[i], seats[0]
        target = seats[i ^ 2] if wrong else "Bear"
        aim = local(target)[:2]
        before = local("Bear")
        assert abs(aim[1]-before[1]) < 28.
        assert (abs(aim[0]-before[0]) > 110.) == wrong

        def tick():
            task.before_step()
            sim.step(render=False)
            return task.evaluate()

        for j in range(620):
            winch.xy = winch.home+ramp(j+1, 0., 295.)*(aim-winch.home)
            assert not tick().success
        assert winch.elapsed is None
        assert np.linalg.norm(local("Crane/Trolley")[:2]-aim) < 1.
        peak, low, high = -np.inf, np.inf, -np.inf
        for j in range(3750):
            if j <= 180:
                push.Set(-.017*(ramp(j, 0., 80.)-ramp(j, 100., 80.)))
            result = tick()
            peak = max(peak, result.metrics["prize_z_mm"])
            z = local("Crane/Head")[2]
            low, high = min(z, low), max(z, high)
            if wrong:
                assert not result.success
        # A motionless winch or inert button cannot pass even the negative case.
        assert result.metrics["coin_spent"] and winch.stop is not None
        assert high-low > 200
        assert np.linalg.norm(local("Crane/Trolley")[:2]-winch.chute) < 1.
        print("Seed", seed, "aim", target, "peak mm", round(peak, 1), result, flush=True)
        if wrong:
            assert not result.metrics["in_return"]
        else:
            assert peak > 1020. and result.metrics["lifted"] and result.metrics["over_chute"]
            assert result.metrics["supported"] and result.metrics["released"]
        assert result.success == (not wrong)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--all-layouts", action="store_true")
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        seeds = seeds_for("play_claw_machine")
        for seed in seeds if args.all_layouts else seeds[:1]:
            for miss in (False, True):
                trial(context, seed, wrong=miss)
