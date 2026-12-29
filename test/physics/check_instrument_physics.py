"""Move the poise with an independent contact probe set by the actual static torques."""

import argparse
from unittest.mock import patch

import numpy as np

from env.simulation.runtime import application
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import physics, ram, scene, slide


def check_mass(sim, task):
    from pxr import UsdPhysics
    from scipy.spatial.transform import Rotation

    for prim in task.device.GetChildren():
        if not prim.HasAPI(UsdPhysics.RigidBodyAPI):
            continue
        body = sim.scene.rigid_objects[str(prim.GetPath())]
        api = UsdPhysics.MassAPI(prim)
        np.testing.assert_allclose(body.data.default_mass.item(), api.GetMassAttr().Get(), rtol=1e-6)
        com = body.root_physx_view.get_coms()[0, :3].cpu().numpy()
        np.testing.assert_allclose(com, api.GetCenterOfMassAttr().Get(), atol=1e-8)
        q = api.GetPrincipalAxesAttr().Get()
        axes = Rotation.from_quat([*q.GetImaginary(), q.GetReal()]).as_matrix()
        tensor = axes @ np.diag(api.GetDiagonalInertiaAttr().Get()) @ axes.T
        actual = body.data.default_inertia.cpu().numpy().reshape(3, 3)
        np.testing.assert_allclose(actual, tensor, atol=tensor.max()*3e-6)


def gauge(task, wrong):
    from pxr import Gf, UsdGeom, UsdPhysics

    stand = task.device
    arm, tin, poise = [stand.GetChild(name) for name in ("Beam", "Tin", "Poise")]

    def moment(link):
        api = UsdPhysics.MassAPI(link)
        x = link.GetAttribute("xformOp:translate").Get()[0] + api.GetCenterOfMassAttr().Get()[0]
        return api.GetMassAttr().Get() * x

    start = 1000*poise.GetAttribute("xformOp:translate").Get()[0]
    travel = -1000 * sum(map(moment, (arm, tin, poise))) / UsdPhysics.MassAPI(poise).GetMassAttr().Get()
    side = np.sign(travel)
    # Release before reaching equilibrium in the negative control.
    stroke = (travel*.35 if wrong else travel) + 1.3*side
    frame = UsdGeom.Xformable(stand).ComputeLocalToWorldTransform(0)
    origin = frame.Transform(Gf.Vec3d(start-14.7*side, 0, 117)*.001)
    stage = stand.GetStage()
    # Local +X points towards world -Y.
    probe = ram(stage, "Probe", origin, (.009, .005, .005))
    target = slide(stage, probe, None, "Y", origin, 10000., 35., 12.)
    profile = np.r_[np.linspace(0., stroke, 340), np.full(160, stroke),
                    np.linspace(stroke, stroke-6*side, 60), np.full(580, stroke-6*side)]
    return target, -.001*profile


def trial(ctx, seed, wrong=False):
    stage = scene(ctx)
    task = load_task("balance_scale")
    task.setup(stage, seed=seed)
    target, profile = gauge(task, wrong)
    with physics() as sim:
        for _ in range(150):
            sim.step(render=False)
        check_mass(sim, task)
        with patch("tasks.core.contact_sensors.robot_links", return_value=(["/World/Probe"], [(0, 0)])):
            task.reset(sim)
        initial = task.evaluate()
        assert not initial.success and not initial.failure
        assert task.config.success.level_deg < abs(initial.metrics["beam_deg"]) <= 3.53, initial
        assert abs(initial.metrics["tin_gap_mm"]) < .05, initial
        for value in profile:
            target.Set(float(value))
            sim.step(render=False)
            result = task.evaluate()
            assert not result.success or result.metrics["released"]
        print("END", seed, "short stroke" if wrong else "balance", result, flush=True)
        assert result.metrics["tin_supported"] and result.failure is None, result
        assert result.metrics["operated"] and result.metrics["released"], result
        assert result.success == (not wrong), result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--cases", nargs="+", type=int, default=None)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        seeds = seeds_for("balance_scale")
        for index in args.cases or range(len(seeds)):
            trial(omni.usd.get_context(), seeds[index])
        trial(omni.usd.get_context(), seeds[0], wrong=True)
