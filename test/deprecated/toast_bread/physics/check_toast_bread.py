"""Raise a real loaded rack from underneath and let gravity return it to the heater."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.core.contact_sensors import Contacts
from tasks.definitions.toast_bread import CASE, RACK
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import physics, ram, scene, slide


def check(ctx):
    from pxr import UsdGeom

    stage = scene(ctx)
    task = load_task("toast_bread")
    task.setup(stage, seed=seeds_for("toast_bread")[0])
    lever = stage.GetPrimAtPath("/World/"+RACK+"/Lever")
    tip = UsdGeom.XformCache().GetLocalToWorldTransform(lever).ExtractTranslation()
    start = np.asarray(tip) - (0., 0., .019)
    finger = ram(stage, "Finger", start, (.018, .016, .01))
    target = slide(stage, finger, None, "Z", start, 7000., 45., 5.)

    with physics() as sim:
        task.settle(sim, 100)
        task.reset(sim)
        case, rack, bread = (sim.scene.rigid_objects["/World/"+k] for k in (CASE, RACK, "Slice"))
        load = Contacts(sim, "/World/Slice", "/World/"+RACK)
        push = Contacts(sim, "/World/"+RACK, "/World/Finger")

        def advance(steps):
            for _ in range(steps):
                task.before_step()
                sim.step(render=False)
            return task.evaluate().metrics

        initial = advance(20)
        assert initial["powered"] and abs(initial["rack_mm"]) < .2, initial
        home = {key: body_pose(link) for key, link in (("housing", case), ("bread", bread))}
        support, force = [], []
        for lift in np.linspace(0., .086, 250):
            target.Set(float(lift))
            raised = advance(1)
            if 25. < raised["rack_mm"] < 65.:
                support.append(float(load.read(.01).support[0, 2]))
                force.append(float(push.read(.01).support[0, 2]))
        # In the constant-speed part of the stroke the rack carries the toast.
        weight = bread.data.default_mass.item()*9.81
        np.testing.assert_allclose(np.median(support), weight, rtol=.15)
        assert np.median(force) > weight+rack.data.default_mass.item()*9.81
        up = advance(40)
        assert 79. < up["rack_mm"] < 84. and not up["powered"], up
        rise = 1000.*(body_pose(bread)[2, 3]-home["bread"][2, 3])
        assert abs(rise-up["rack_mm"]) < .3, rise
        assert advance(150)["browning"] == up["browning"]
        # Retract the pad. It cannot pull the lever down.
        target.Set(0.)
        down = advance(300)
        assert abs(down["rack_mm"]) < .2 and down["powered"], down
        assert down["browning"] > up["browning"]
        for key, link in (("housing", case), ("bread", bread)):
            shift = np.linalg.norm((body_pose(link)-home[key])[:3, 3])*1000.
            assert shift < 1., (key, shift)
        print(f"Loaded travel {rise:.2f} mm, rack support {np.median(support):.3f} N, "
              f"lever force {np.median(force):.3f} N, returned to {down['rack_mm']:.3f} mm", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd
        check(omni.usd.get_context())
