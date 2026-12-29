"""Sequentially push the two passive mixer caps using force-limited contact pads."""

import argparse
from unittest.mock import patch

import numpy as np

from env.simulation.runtime import application
from tasks.registry import load_task
from tasks.definitions.set_audio_mix import CHANNELS
from test.physics.check_instrument_physics import check_mass
from test.physics.fixtures import physics, ram, scene, slide


def test_stand(stage, mixer, targets):
    from pxr import UsdGeom

    drives, paths = [], []
    cache = UsdGeom.XformCache()
    for i, (name, level) in enumerate(zip(CHANNELS, targets)):
        # A pad starts 1.5 mm clear of the 16 mm wide cap. Both controls start
        # at mark 5 with 6 mm between neighbouring ticks.
        offset = (level-5)*.006
        direction = np.sign(offset)
        cap = cache.GetLocalToWorldTransform(mixer.GetChild(name)).ExtractTranslation()
        anchor = np.array(cap) + (-.0125*direction, 0., .0065)
        pad = ram(stage, name+"Tip", anchor, (.006, .012, .008))
        paths.append(str(pad.GetPath()))
        motor = slide(stage, pad, None, "X", anchor, 6000., 35., 4.)
        stroke = offset + .0016*direction
        ticks = 340*i + np.array([0, 250, 280, 330])
        drives.append((motor, np.interp(np.arange(850), ticks, (0., stroke, stroke, 0.))))
    return drives, paths


def trial(ctx, seed, swapped=False):
    stage = scene(ctx)
    task = load_task("set_audio_mix")
    task.setup(stage, seed=seed)
    targets = task.targets[::-1] if swapped else task.targets
    drives, paths = test_stand(stage, task.device, targets)
    with physics() as sim:
        for _ in range(100):
            sim.step(render=False)
        check_mass(sim, task)
        with patch("tasks.core.contact_sensors.robot_links", return_value=(paths, [(0, 1)])):
            task.reset(sim)
        initial = task.evaluate()
        assert not initial.success and not initial.failure
        np.testing.assert_allclose([initial.metrics[k+"_level"] for k in ("mic", "music")], 5., atol=.01)
        for step in range(len(drives[0][1])):
            for target, profile in drives:
                target.Set(float(profile[step]))
            sim.step(render=False)
            result = task.evaluate()
            assert not result.failure, result
            if step == 339:
                assert result.metrics["mic_touched"] and not result.metrics["music_touched"], result
            if step < 600 or swapped or not result.metrics["released"]:
                assert not result.success, result
        print("Mixer", seed, "requested", task.targets, "fixture", targets, result, flush=True)
        assert result.metrics["operated"] and result.metrics["released"], result
        np.testing.assert_allclose([result.metrics[k+"_level"] for k in ("mic", "music")], targets, atol=.25)
        assert result.success == (not swapped), result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", nargs="+", type=int, default=[0, 2, 4, 7])
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        for seed in args.seeds:
            trial(omni.usd.get_context(), seed)
        trial(omni.usd.get_context(), 0, swapped=True)
