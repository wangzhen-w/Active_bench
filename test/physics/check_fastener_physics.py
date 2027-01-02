"""Check screw advance under torque and retention under an upward pull on the upper shear blade."""

import argparse

import numpy as np
import torch

from env.scene.composition import compose_scene
from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.definitions.recover_screw import Engagement, azimuth
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import check_mass, physics


def pull(sim, task):
    """Lift at the upper blade pivot with twice its own weight. Measure travel relative to the lower blade."""
    bodies = sim.scene.rigid_objects
    pivot = bodies["/World/Pivot"]
    blade = bodies["/World/Blade"]
    force = torch.zeros((1, 1, 3), device=blade.device)
    weight = blade.data.default_mass.item() * 9.81
    travel = []
    for scale in np.r_[np.linspace(0., 2., 10), np.full(13, 2.), 0.]:
        force[0, 0, 2] = scale * weight
        # Pull near the pivot. A lift at the COM would pry the blade up at the tip.
        com = blade.root_physx_view.get_coms()[0, :3].cpu().numpy()
        offset = torch.as_tensor(-body_pose(blade)[:3, :3] @ com, device=blade.device, dtype=force.dtype)
        torque = torch.linalg.cross(offset.view_as(force), force)
        blade.set_external_force_and_torque(force, torque, is_global=True)
        sim.step(render=False)
        pose = np.linalg.solve(body_pose(pivot) @ task.seat, body_pose(blade) @ task.face)
        travel.append(1000 * pose[2, 3])
    return max(travel)


def trial(ctx, seed, mode):
    from pxr import Gf, UsdGeom

    ctx.new_stage()
    stage = ctx.get_stage()
    task = load_task("recover_screw")
    compose_scene(stage, limits=task.config.scene_limits)
    task.setup(stage, seed=seed)
    # Start on the smooth pilot. The nut remains free in all six axes.
    if mode != "unsecured":
        pivot = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(task.objects["Pivot"])).T
        seat = pivot @ task.seat
        transform = UsdGeom.XformCommonAPI(task.objects["Nut"])
        transform.SetTranslate(Gf.Vec3d(*(seat[:3, 3] + [0., 0., .0024])))
        transform.SetRotate(Gf.Vec3f(0., 0., np.degrees(azimuth(seat))))
    with physics() as sim:
        bodies = sim.scene.rigid_objects
        for name in ("Pivot", "Blade", "Nut"):
            check_mass(bodies["/World/"+name], task.config.assets[name], "default")
        pivot, nut = bodies["/World/Pivot"], bodies["/World/Nut"]
        for _ in range(125):
            sim.step(render=False)
        thread = Engagement()

        def sample():
            rel = np.linalg.solve(body_pose(pivot) @ task.seat, body_pose(nut))
            thread.update(rel)
            return 1000 * rel[2, 3]

        start = sample()
        if mode == "fastened":
            # Apply only torque. Gravity and the actual helical contacts govern the descent.
            # The speed controller is scaled to the inertia of the loose 4.86 g nut.
            gain = .8 * nut.data.default_inertia[0, 8].item() / sim.settings.dt
            torque = torch.zeros((1, 1, 3), device=nut.device)
            for _ in range(1000):
                speed = nut.data.root_ang_vel_w[0, 2].item()
                torque[0, 0, 2] = np.clip(gain * (-5.-speed), -.00025, .00025)
                nut.set_external_force_and_torque(torch.zeros_like(torque), torque, is_global=True)
                sim.step(render=False)
                if sample() <= .005:
                    break
            torque.zero_()
            nut.set_external_force_and_torque(torque, torque, is_global=True)
        for _ in range(100):
            sim.step(render=False)
            height = sample()
        opening = pull(sim, task)
        print(f"Seed {seed} {mode} initial {start:.3f} mm, height {height:.3f} mm, "
              f"turns {thread.turns:.3f}, travel {thread.travel_mm:.3f} mm, opening {opening:.3f} mm",
              flush=True)
        if mode == "unsecured":
            assert opening > 10.
        elif mode == "loose":
            assert height > 1.5 and opening > 1.5
        else:
            limits = task.config.success
            assert start > limits.travel_mm
            assert thread.turns >= limits.turns and thread.travel_mm >= limits.travel_mm
            assert abs(thread.turns - thread.travel_mm) < .1
            assert abs(height) < limits.seat_mm
            # Opposite flanks can take up the running clearance, less than half a pitch.
            assert opening < .5


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--all-layouts", action="store_true")
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        seeds = seeds_for("recover_screw")
        for seed in seeds if args.all_layouts else seeds[:1]:
            for state in ("unsecured", "loose", "fastened"):
                trial(context, seed, state)
