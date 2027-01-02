"""Pull on a seated lid before and after the locking turn, with both parts free."""

import argparse

import numpy as np
import torch

from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.definitions.lock_food_flask import layout
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import check_mass, physics, scene


def pull(ctx, seed, turn):
    from pxr import Gf, UsdGeom

    stage = scene(ctx)
    task = load_task("lock_food_flask")
    task.setup(stage, seed=seed)
    pot = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(task.objects["Flask"])).T
    rim = pot @ task._rim
    index = layout(seed).variant
    transform = UsdGeom.XformCommonAPI(task.objects["Lid"])
    transform.SetTranslate(Gf.Vec3d(*(rim[:3, 3] + [0., 0., .0001])))
    transform.SetRotate(Gf.Vec3f(0., 0., index - turn))
    with physics() as sim:
        flask = sim.scene.rigid_objects["/World/Flask"]
        lid = sim.scene.rigid_objects["/World/Lid"]
        check_mass(flask, "lunch_flask", index)
        check_mass(lid, "flask_lid", "default")

        def opening():
            return 1000.*np.linalg.solve(body_pose(flask) @ task._rim, body_pose(lid))[2, 3]

        for _ in range(100):
            sim.step(render=False)
        assert abs(opening()) < .1
        # The lug top lies 4 mm below the underside of the lip at rest.
        # Pull for 120 ms. In the entry slot it should lift clear of the entire neck.
        force = torch.zeros((1, 1, 3), device=lid.device)
        force[0, 0, 2] = 2.*9.81*lid.data.default_mass.item()
        lid.set_external_force_and_torque(force, torch.zeros_like(force), is_global=True)
        travel = []
        for _ in range(round(.12 / sim.settings.dt)):
            sim.step(render=False)
            travel.append(opening())
        print(f"Collar {index}°, turn {turn}°, peak {max(travel):.3f} mm, held {travel[-1]:.3f} mm", flush=True)
        if turn:
            # Impact can overshoot by a single 4 ms step before the contact solver responds.
            impact_speed = np.sqrt(2.*9.81*.004)
            assert max(travel) < 4.1 + 1000.*impact_speed*sim.settings.dt
            assert 3.8 < min(travel[-5:]) <= max(travel[-5:]) < 4.2
        else:
            assert max(travel) > 30.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        layouts = {layout(seed).variant: seed for seed in seeds_for("lock_food_flask")}
        for seed in layouts.values():
            for turn in (0., 25.):
                pull(omni.usd.get_context(), seed, turn)
