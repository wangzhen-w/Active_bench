"""Physical gauge tests for the length stop, without robot control.

Replace the robot fingers with driven contact probes and two jaw pads.
Use the real task contact filters, force thresholds and success conditions.
"""

import argparse
from unittest.mock import patch

import numpy as np

from env.scene.composition import compose_scene
from env.simulation.config import SimulationSettings
from env.simulation.runtime import SimulationRuntime, application
from tasks.core.base_task import body_pose
from tasks.registry import load_task
from test.physics.check_instrument_physics import check_mass, probe
from test.layouts.bank import seeds_for


def stock_jaws(task, stop_mm):
    """Two independently driven test fingers physically lift the tube onto the bed."""
    from pxr import Gf, PhysxSchema, UsdGeom, UsdPhysics

    stage = task.device.GetStage()
    frame = UsdGeom.Xformable(task.device).ComputeLocalToWorldTransform(0)
    q = Gf.Quatf(frame.ExtractRotationQuat())
    x, y, z = 1000*np.array(task.device.GetChild("Stock").GetAttribute("xformOp:translate").Get())
    target = stop_mm-32-x
    steps = (0, 530, 610, 760, 950, 1230, 1400, 1490, 1570, 1690, 2200)
    motion = [0, 0, 0, 0, target-2, target-2, target-2, target+.45, target+.45, target+.45, target+.45]
    lateral = [0, 0, 0, 0, 0, 59-y, 59-y, 59-y, 59-y, 59-y, 59-y]
    # The stock starts on the near side. Clear the raised stop and the probe before crossing the rule.
    height = [0, 0, 0, 60, 116, 116, 12.28, 12.28, 12.28, 40, 40]
    closure = np.array([0, 0, 3.18, 3.18, 3.18, 3.18, 3.18, 3.18, 0, 0, 0])
    drives = []
    for name, side in (("JawA", -1), ("JawB", 1)):
        pivot = frame.Transform(Gf.Vec3d(x, y+side*18, z)*.001)
        path = "/World/" + name
        tool = UsdGeom.Xform.Define(stage, path)
        tool.AddTranslateOp().Set(pivot)
        tool.AddOrientOp().Set(q)
        UsdPhysics.RigidBodyAPI.Apply(tool.GetPrim())
        UsdPhysics.MassAPI.Apply(tool.GetPrim()).CreateMassAttr(.03)
        block = UsdGeom.Cube.Define(stage, path+"/Pad")
        block.CreateSizeAttr(1.)
        block.AddScaleOp().Set(Gf.Vec3f(.014, .006, .012))
        UsdPhysics.CollisionAPI.Apply(block.GetPrim())
        PhysxSchema.PhysxCollisionAPI.Apply(block.GetPrim()).CreateContactOffsetAttr(.00004)
        joint = UsdPhysics.Joint.Define(stage, path+"Motion")
        joint.CreateBody1Rel().SetTargets([tool.GetPath()])
        joint.CreateLocalPos0Attr(Gf.Vec3f(pivot))
        joint.CreateLocalRot0Attr(q)
        for axis, values in zip("XYZ", (motion, lateral-side*closure, height)):
            rotation = UsdPhysics.LimitAPI.Apply(joint.GetPrim(), "rot"+axis)
            rotation.CreateLowAttr(1.)
            rotation.CreateHighAttr(-1.)
            motor = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "trans"+axis)
            motor.CreateTypeAttr("force")
            motor.CreateStiffnessAttr(20000.)
            motor.CreateDampingAttr(45.)
            motor.CreateMaxForceAttr(10.)
            drives.append((motor.CreateTargetPositionAttr(0.), .001*np.interp(np.arange(2200), steps, values)))
    return drives


def fixture_links(scene):
    return ["/World/GaugeProbe", "/World/JawA", "/World/JawB"], [(0, 1), (1, 2)]


def trial(ctx, seed):
    import carb

    ctx.new_stage()
    stage = ctx.get_stage()
    compose_scene(stage)
    gauge = load_task("set_length_stop")
    gauge.setup(stage, seed=seed)
    x = 100 - gauge.datum_mm
    start = 1000*gauge.device.GetChild("Stop").GetAttribute("xformOp:translate").Get()[0]
    side = np.sign(x-start)
    shift = x-start+1.2*side
    stop = probe(gauge, (start-17*side, 4, 82), (8, 10, 12), "X", shift, shift-8*side)
    drives = [stop, *stock_jaws(gauge, x)]
    sim = SimulationRuntime.create(SimulationSettings())
    try:
        sim.initialize()
        carb.settings.get_settings().set_bool("/physics/disableContactProcessing", False)
        for _ in range(100):
            sim.step(render=False)
        check_mass(sim, gauge)
        with patch("tasks.core.contact_sensors.robot_links", fixture_links):
            gauge.reset(sim)
        initial = gauge.evaluate()
        assert not initial.success and not initial.failure
        for step in range(len(stop[1])):
            for target, profile in drives:
                target.Set(float(profile[step]))
            sim.step(render=False)
            result = gauge.evaluate()
            assert not result.success or result.metrics["released"]
            if step in (760, 1570):
                stock = gauge.bodies["Stock"]
                contact = gauge._contacts["Stock"].read(gauge.config.success.contact_n)
                if step == 760:
                    position = np.linalg.solve(body_pose(gauge.bodies["Frame"]), body_pose(stock))
                    assert contact.pinched and position[2, 3] > .050 and not result.success
                else:
                    assert contact.released
                    np.testing.assert_allclose(contact.support[0, 2], 9.81 * stock.data.default_mass.item(), rtol=.04)
        assert result.success and result.metrics["operated"] and result.metrics["released"], result
    finally:
        sim.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        for number in seeds_for("set_length_stop"):
            trial(omni.usd.get_context(), number)
