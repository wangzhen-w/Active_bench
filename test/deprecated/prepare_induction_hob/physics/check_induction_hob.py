"""Release one souvenir over the same tray twice, changing only the cookware alloy."""

import argparse
from dataclasses import replace
from unittest.mock import patch

import numpy as np

from env.scene.composition import compose_scene
from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.core.contact_sensors import Contacts
from tasks.definitions import prepare_induction_hob as hob
from tasks.registry import load_task
from test.physics.fixtures import check_mass, physics, pose


def fixture(ctx, steel):
    task = load_task("prepare_induction_hob")
    ctx.new_stage()
    stage = ctx.get_stage()
    compose_scene(stage, limits=task.config.scene_limits)
    with patch.object(hob, "layout", return_value=replace(hob.layout(3), variant=steel)):
        task.setup(stage, seed=3)
    return task


def trial(ctx, steel, *, gap_mm=None):
    """Only initialize released bodies before startup. All subsequent movement is free."""
    from pxr import Gf, UsdGeom

    task = fixture(ctx, steel)
    cache = UsdGeom.XformCache()

    def world(name):
        return np.asarray(cache.GetLocalToWorldTransform(task.objects[name])).T

    if gap_mm is None:
        # Lower the same pot onto the coil for each hidden configuration.
        root = UsdGeom.XformCommonAPI(task.objects["Right"])
        zone = world("Hob") @ task._zone
        root.SetTranslate(Gf.Vec3d(*(zone @ pose(z=1.5))[:3, 3]))
        root.SetRotate(Gf.Vec3f(0.))
    else:
        pan = world("Right")
        point = (pan @ pose(x=-36, z=-gap_mm))[:3, 3]
        start = point-task._pole
        UsdGeom.XformCommonAPI(task.objects["Magnet"]).SetTranslate(Gf.Vec3d(*start))

    with physics() as sim:
        task.settle(sim, 0)
        task.reset(sim)
        for name, spec in task.config.objects.items():
            check_mass(task._body[name], spec.asset, "default")
        force = Contacts(sim, "/World/Magnet", "/World/Right", "/World/RightStand")
        samples = []
        for step in range(260):
            task.before_step()
            sim.step(render=False)
            result = task.evaluate()
            if 50 <= step < 95:
                samples.append(force.read(task.config.success.contact_n).support)
        if gap_mm is None:
            print("On glass", steel, result, flush=True)
            assert result.success == result.metrics["detected"] == (steel == "Right")
            if result.success:
                assert result.metrics["tilt_deg"] < .1
            return

        magnet = task._body["Magnet"]
        final = body_pose(magnet)[:3, 3]
        drop = (start[2]-final[2])*1000
        contact, support = np.mean(samples, axis=0)
        load = -contact @ pan[:3, 2]
        print("Release", steel, "gap mm", gap_mm, "drop mm", round(drop, 3),
              "normal force N", round(load, 3), "tray force N", round(support[2], 3), flush=True)
        assert not result.success
        assert magnet.data.root_lin_vel_w[0].norm() < .004
        if steel == "Right" and gap_mm < 1.:
            assert abs(drop) < 2. and load > 1. and support[2] < .01
            assert not result.metrics["magnet_stored"]
        else:
            assert drop > 60 and abs(load) < .01
            assert result.metrics["magnet_stored"]
            np.testing.assert_allclose(support[2], 9.81*magnet.data.default_mass.item(), rtol=.1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        for side in hob.POTS:
            trial(context, side, gap_mm=.4)
            trial(context, side)
        trial(context, "Right", gap_mm=12.)
