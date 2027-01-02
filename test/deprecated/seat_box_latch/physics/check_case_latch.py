"""Compare identical presses with an offset and centred strike. The unloaded lid must stay latched."""

import argparse

import numpy as np
import torch

from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.definitions.seat_box_latch import BOX, KEEPER, LID, layout
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import physics, scene


def press(ctx, seed, align):
    from pxr import Gf, UsdGeom

    stage = scene(ctx)
    task = load_task("seat_box_latch")
    task.setup(stage, seed=seed)
    offset = task._point[1]
    if align:
        keeper = stage.GetPrimAtPath("/World/" + KEEPER)
        start = keeper.GetAttribute("xformOp:translate").Get()
        UsdGeom.XformCommonAPI(keeper).SetTranslate(start + Gf.Vec3d(0., offset, 0.))

    with physics() as sim:
        task.reset(sim)
        lid = task._body[LID]
        index = torch.zeros(1, dtype=torch.int32, device=lid.device)
        force = torch.tensor([[0., 0., -4.]], dtype=torch.float32, device=lid.device)

        def step(down):
            if down:
                tip = body_pose(lid) @ [-.122, 0., .012, 1.]
                pos = torch.as_tensor(tip[None, :3], dtype=torch.float32, device=lid.device)
                lid.root_physx_view.apply_forces_and_torques_at_position(
                    force_data=force, torque_data=None, position_data=pos, indices=index, is_global=True)
            task.before_step()
            sim.step(render=False)
            front = body_pose(lid) @ task._point
            pin = np.linalg.solve(body_pose(task._body[KEEPER]), front)
            loads = task._lid.read(task.config.success.contact_n).support
            return 1000. * pin[2], loads[:, 2]

        for _ in range(100):
            step(False)
        loaded = [step(True) for _ in range(100)]
        held = loaded[-1][0]
        contact = np.mean([v[1] for v in loaded[-25:]], axis=0)
        for _ in range(round(1.5 / sim.settings.dt)):
            height, _ = step(False)
        hinge = body_pose(task._body[BOX])[:3, :3].T @ body_pose(lid)[:3, :3]
        angle = np.degrees(np.arctan2(hinge[0, 2], hinge[2, 2]))
        print(f"Pin {1000 * offset:+.0f} mm, aligned {align}, loaded {held:.2f} mm, "
              f"released {height:.2f} mm, angle {angle:.2f} deg, loads {contact.round(2)} N", flush=True)
        if align:
            assert abs(held + 12.) < .5 and abs(height + 12.) < .5 and abs(angle) < .3
            assert contact[0] > task.config.success.support_n
        else:
            assert abs(held) < .5 and height > 55. and angle > 30.
            assert contact[1] > task.config.success.transfer_n


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        layouts = {layout(seed).variant: seed for seed in seeds_for("seat_box_latch")}
        for seed in layouts.values():
            for aligned in (False, True):
                press(omni.usd.get_context(), seed, aligned)
