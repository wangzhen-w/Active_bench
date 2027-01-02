"""Submerge a tube segment, let it refloat, then press the actual crayon into the rubber."""

import argparse

import numpy as np

from env.scene.composition import compose_scene
from env.simulation.runtime import application
from tasks.core.tube_surface import surface
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import physics, ram, slide


def trial(ctx, seed, *, wrong):
    """Both trials place a real mark. Only the one over the puncture can pass."""
    from pxr import Gf, UsdGeom

    ctx.new_stage()
    stage = ctx.get_stage()
    task = load_task("mark_tube_leak")
    compose_scene(stage, limits=task.config.scene_limits)
    task.setup(stage, seed=seed)
    bath = task.bath
    cache = UsdGeom.XformCache()
    # Isolate the two pressure tests after the carry. The task starts dry
    # with an uninterrupted free surface. The demo tests the actual lift.
    tube = task.objects["Tube"]
    origin = np.array(cache.GetLocalToWorldTransform(tube).ExtractTranslation())
    assert np.linalg.norm(origin[:2]-bath.origin[:2]) > bath.radius+bath.section+.173
    assert abs(origin[2]-bath.origin[2]-bath.section) < .0002
    assert task.skin.ripples.mask.all()
    UsdGeom.XformCommonAPI(tube).SetTranslate(Gf.Vec3d(*(bath.origin + [0., 0., .07756])))
    cache.Clear()
    start = np.array([np.array(cache.GetLocalToWorldTransform(stage.GetPrimAtPath(p))).T for p in bath.paths])
    theta = task.hole[0] + (np.pi if wrong else 0.)

    def crown(angle):
        return surface(start[:, :3, 3], start[:, :3, :3], bath.radius, bath.section, angle, np.pi/2)[0]

    # The two independently guided tools are about 35 mm apart. The crayon starts
    # above the floating surface, and the pad presses just beside the chosen site.
    top = crown(theta+.29)+[0., 0., .037]
    pad = ram(stage, "Press", top, (.016, .016, .012))
    push = slide(stage, pad, None, "Z", top, 4300., 27., 9.)
    chalk = task.objects["Chalk"]
    anchor = crown(theta)+[0., 0., .044]
    UsdGeom.XformCommonAPI(chalk).SetTranslate(Gf.Vec3d(*anchor))
    write = slide(stage, UsdGeom.Xformable(chalk), None, "Z", anchor, 3900., 24., 6.)
    with physics() as sim:
        bath.bind(sim)
        for _ in range(125):
            bath.step()
            sim.step(render=False)
        task.reset(sim)

        def tick():
            task.before_step()
            sim.step(render=False)
            return task.evaluate()

        for _ in range(100):
            assert not tick().success
        assert not task.stream.emitted and not task.marks
        floating = bath.level
        assert .001 < floating-bath.rest < .0015
        for travel in np.r_[np.linspace(0., -.075, 170), np.full(140, -.075)]:
            push.Set(float(travel))
            result = tick()
            assert not result.success
        assert bath.level > floating+.001
        assert result.metrics["bubbles"] == (not wrong)
        assert (task.stream.emitted >= 4) == (not wrong)
        if wrong:
            assert not task.stream.emitted
        for travel in np.r_[np.linspace(-.075, 0., 150), np.zeros(130)]:
            push.Set(float(travel))
            assert not tick().success
        assert not task.stream.air and not task.marks
        assert abs(bath.level-floating) < .00015
        for travel in np.r_[np.linspace(0., -.052, 140), np.full(55, -.052)]:
            write.Set(float(travel))
            assert not tick().success
        assert task.marks
        for travel in np.r_[np.linspace(-.052, 0., 85), np.zeros(110)]:
            write.Set(float(travel))
            result = tick()
        print("Seed", seed, "wrong", wrong, "emissions", task.stream.emitted, result, flush=True)
        assert result.metrics["bubbles_emitted"] == task.stream.emitted
        assert result.metrics["clear_seconds"] >= task.config.success.stable_s
        assert (result.metrics["error_mm"] > task.config.success.mark_mm) == wrong
        assert result.success == (not wrong)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--all-layouts", action="store_true")
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        seeds = seeds_for("mark_tube_leak")
        for seed in seeds if args.all_layouts else seeds[:1]:
            for miss in (False, True):
                trial(context, seed, wrong=miss)
