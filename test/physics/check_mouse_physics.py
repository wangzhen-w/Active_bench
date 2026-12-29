"""Pull the mouse and withdraw one plug with two motor-driven contact fixtures."""

import argparse
from unittest.mock import patch

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import check_mass, physics, ram, scene, slide


def jaws(stage, name, centre, yaw, direction, gap, dimensions, force):
    """Two sliding pads on a rail. There are no constraints to any task body."""
    from pxr import UsdGeom

    rail = ram(stage, name, centre)
    travel = slide(stage, rail, None, "X", centre, 3500., 27., 18., direction)
    axis = np.array([-np.sin(yaw), np.cos(yaw), 0.])
    controls = []
    for side, sign in enumerate((-1, 1)):
        delta = sign * (gap+dimensions[1])/2 * axis
        finger = ram(stage, name+str(side), centre+delta, dimensions)
        pad = UsdGeom.Xformable(finger.GetPrim().GetChild("Pad"))
        scale, = pad.GetOrderedXformOps()
        turn = pad.AddRotateZOp()
        turn.Set(float(np.degrees(yaw)))
        pad.SetXformOpOrder([turn, scale])
        controls.append(slide(stage, finger, rail, "Y", delta, 5500., 17., force, yaw))

    def close(width):
        for sign, target in zip((1., -1.), controls):
            target.Set(float(sign*(gap-width)/2))

    return close, travel


def trial(ctx, seed, *, wrong):
    from pxr import PhysxSchema, UsdGeom, UsdPhysics

    stage = scene(ctx)
    task = load_task("unplug_mouse")
    task.setup(stage, seed=seed)
    cache = UsdGeom.XformCache()

    def fixture(name, local):
        matrix = np.asarray(cache.GetLocalToWorldTransform(task.objects["Desk"].GetChild(name))).T
        return (matrix @ np.r_[local, 1.])[:3], np.arctan2(matrix[1, 0], matrix[0, 0])

    pull = np.array([-.023, -.066, 0.])
    mouse, yaw = fixture("Mouse", (0., 0., .017))
    grip, drag = jaws(stage, "Slide", mouse, yaw, np.arctan2(pull[1], pull[0]),
                      .069, (.018, .006, .013), 2.5)
    bay = (task.mouse+int(wrong)) % 3
    plug, angle = fixture(f"Plug{bay}", (-.0118, 0., 0.))
    pinch, extract = jaws(stage, "Pull", plug, angle, angle, .020, (.014, .004, .009), 9.5)
    # Bench pull test. A low stop, 1 mm clear of the case, takes the reaction
    # if the feet slide. No joint or drive connects the fixture to a product.
    edge, angle = fixture("PC", (.076, 0., .034))
    stop = UsdGeom.Cube.Define(stage, "/World/Stop")
    stop.CreateSizeAttr(1.)
    stop.AddTranslateOp().Set(tuple(edge))
    stop.AddRotateZOp().Set(float(np.degrees(angle)))
    stop.AddScaleOp().Set((.010, .080, .060))
    UsdPhysics.CollisionAPI.Apply(stop.GetPrim())
    PhysxSchema.PhysxCollisionAPI.Apply(stop.GetPrim()).CreateContactOffsetAttr(.0003)
    with physics() as sim:
        for _ in range(160):
            sim.step(render=False)
        links = (["/World/Pull0", "/World/Pull1"], [(0, 1)])
        with patch("tasks.core.contact_sensors.robot_links", return_value=links):
            task.reset(sim)
        bodies = sim.scene.rigid_objects
        check_mass(bodies["/World/Desk/Mouse"], "wired_desktop/Mouse", "default")
        check_mass(bodies["/World/Desk/Webcam"], "wired_desktop/Webcam", "default")
        check_mass(bodies["/World/Desk/Plug0"], "wired_desktop/Plug", "default")
        # Sub-gram parts retain more precision in USD than in the product sheet.
        for name in ("Lead0_03", "Gland"):
            mass = UsdPhysics.MassAPI(task.objects["Desk"].GetChild(name)).GetMassAttr().Get()
            np.testing.assert_allclose(bodies["/World/Desk/"+name].data.default_mass.item(), mass)

        def position(name):
            return body_pose(bodies["/World/Desk/"+name])[:3, 3]*1000.

        def wires():
            return np.array([[position(f"Lead{i}_{j:02}") for j in range(15, 20)]
                             for i in range(3)])

        def tick():
            sim.step(render=False)
            return task.evaluate()

        initial, leads = position("Mouse"), wires()
        for width in np.linspace(.069, .057, 80):
            grip(width)
            assert not tick().success
        for start in (0., .5):
            for fraction in np.linspace(start, start+.5, 180):
                drag.Set(float(fraction*np.linalg.norm(pull)))
                state = tick()
                assert state.failure is None and not state.success
            signal = np.linalg.norm(wires()-leads, axis=2).mean(axis=1)
            if signal.max() >= 20.:
                break
        motion = np.linalg.norm(position("Mouse")-initial)
        print("Seed", seed, "probe mm", round(motion, 1), "leads", signal.round(1),
              "mouse", task.mouse, "pull", bay, flush=True)
        assert motion > 30. and signal[task.mouse] > 8.
        assert signal.argmax() == task.mouse
        for width in np.linspace(.020, .011, 80):
            pinch(width)
            assert not tick().success
        for distance in np.r_[np.linspace(0., .044, 120), np.full(120, .044)]:
            extract.Set(float(distance))
            result = tick()
            if result.failure:
                break
        print(result, flush=True)
        if wrong:
            assert result.failure == "wrong_plug" and not result.success
        else:
            assert result.success and result.metrics["pinched"]
            assert result.metrics["other_depth_mm"] >= task.config.success.depth_mm[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--all-layouts", action="store_true")
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        seeds = seeds_for("unplug_mouse")
        for seed in seeds if args.all_layouts else seeds[:1]:
            for wrong in (False, True):
                trial(context, seed, wrong=wrong)
