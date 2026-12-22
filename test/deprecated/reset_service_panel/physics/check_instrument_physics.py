"""Physical gauge tests for the three bench instruments, without robot control.

Replace the robot fingers with driven contact probes.
Use the real task contact filters, force thresholds and success conditions.
"""

import argparse
from math import radians
from unittest.mock import patch

import numpy as np

from env.scene.composition import compose_scene
from env.simulation.runtime import SimulationRuntime, application
from env.simulation.config import SimulationSettings
from tasks.registry import load_task
from test.layouts.bank import seeds_for

DEVICES = {
    "balance_scale": (-.23, .25),
    "set_timer_dial": (-.23, -.25), "reset_service_panel": (.19, -.25),
}


def fixture_links(scene):
    # Distant probes cannot act as the two fingers of the same gripper.
    names = ("ScaleProbe", "TimerProbe", "ConsoleProbe")
    return ["/World/"+name for name in names], [(0, 1), (1, 2)]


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


def probe(task, anchor, dimensions, axis, end, retract, *, roller=None, start=0.):
    """Anchor a linear probe or rotary finger to the bench, independent of the device."""
    from pxr import Gf, PhysxSchema, UsdGeom, UsdPhysics

    stage = task.device.GetStage()
    # Anchor the rotary probe on the tilted spindle frame. Linear probes
    # remain aligned to their respective cases on the bench.
    reference = task.device.GetChild("Frame") if roller else task.device
    frame = UsdGeom.Xformable(reference).ComputeLocalToWorldTransform(0)
    pivot = frame.Transform(Gf.Vec3d(*anchor)*.001)
    orientation = frame.ExtractRotationQuat()
    path = str(task.device.GetPath()) + "Probe"
    tool = UsdGeom.Xform.Define(stage, path)
    pose = UsdGeom.XformCommonAPI(tool)
    pose.SetTranslate(pivot)
    rotation = orientation * Gf.Rotation(Gf.Vec3d.YAxis(), start).GetQuat()
    tool.AddOrientOp().Set(Gf.Quatf(rotation))
    UsdPhysics.RigidBodyAPI.Apply(tool.GetPrim())
    UsdPhysics.MassAPI.Apply(tool.GetPrim()).CreateMassAttr(.03)
    block = UsdGeom.Cube.Define(stage, path + "/Tip")
    block.CreateSizeAttr(1.)
    if roller:
        block.AddTranslateOp().Set(Gf.Vec3d(*roller)*.001)
    block.AddScaleOp().Set(Gf.Vec3f(*dimensions)*.001)
    UsdPhysics.CollisionAPI.Apply(block.GetPrim())
    contact = PhysxSchema.PhysxCollisionAPI.Apply(block.GetPrim())
    contact.CreateContactOffsetAttr(.00004)
    contact.CreateRestOffsetAttr(0.)
    if roller:
        cls, kind, scale = UsdPhysics.RevoluteJoint, "angular", 1.
        # The rotary test stand is counterbalanced about its axis.
        PhysxSchema.PhysxRigidBodyAPI.Apply(tool.GetPrim()).CreateDisableGravityAttr(True)
        kp, kd, maximum = radians(16.), radians(.048), .15
    else:
        cls, kind, scale = UsdPhysics.PrismaticJoint, "linear", .001
        kp, kd, maximum = 10000., 35., 12.
    rail = cls.Define(stage, path + "Motion")
    rail.CreateBody1Rel().SetTargets([tool.GetPath()])
    rail.CreateAxisAttr(axis)
    rail.CreateLocalPos0Attr(Gf.Vec3f(pivot))
    rail.CreateLocalRot0Attr(Gf.Quatf(orientation))
    motor = UsdPhysics.DriveAPI.Apply(rail.GetPrim(), kind)
    motor.CreateTypeAttr("force")
    motor.CreateStiffnessAttr(kp)
    motor.CreateDampingAttr(kd)
    motor.CreateMaxForceAttr(maximum)
    target = motor.CreateTargetPositionAttr(start*scale)
    profile = np.r_[np.linspace(start, end, 340), np.full(160, end),
                    np.linspace(end, retract, 40), np.full(1660, retract)]
    return target, profile*scale


def gauges(tasks, wrong):
    from pxr import UsdPhysics

    timer, console = tasks["set_timer_dial"], tasks["reset_service_panel"]
    scale = tasks["balance_scale"]
    arm = UsdPhysics.MassAPI(scale.device.GetChild("Beam"))
    poise = UsdPhysics.MassAPI(scale.device.GetChild("Poise"))
    # Static torque balance determines the fixture target, not the scorer.
    balance = (scale.charge_g*.092 - arm.GetMassAttr().Get()*1000*arm.GetCenterOfMassAttr().Get()[0])
    x = balance/poise.GetMassAttr().Get()
    start = 1000*scale.device.GetChild("Poise").GetAttribute("xformOp:translate").Get()[0]
    side = np.sign(x-start)
    shift = x-start+1.3*side
    slider = probe(scale, (start-14.7*side, 0, 117), (5, 9, 5), "X", shift, shift-6*side)

    angle = 216*(20/timer.range_min-.5)
    start = timer.device.GetChild("Knob").GetAttribute("xformOp:rotateXYZ").Get()[1]
    side = np.sign(angle-start)
    dial = probe(timer, (0, 0, 0), (5, 11, 5), "Y", angle+.25*side, angle-9*side,
                 roller=(-12.9*side, -32, 9), start=start-9*side)

    key = (console.channel % 3)+1 if wrong else console.channel
    press = probe(console, (56*(key-2), 13, 87), (12, 12, 8), "Z", -6.2, 0)
    return [slider, dial, press]


def trial(ctx, index, wrong):
    import carb

    ctx.new_stage()
    stage = ctx.get_stage()
    compose_scene(stage)
    tasks = {}
    for name, (x, y) in DEVICES.items():
        task = tasks[name] = load_task(name)
        seed = seeds_for(name)[index]
        # The three independent fixtures share a stage in this test. Move
        # each stand with its device and give it a distinct prim path.
        objects = task.config.objects
        dx, dy, _ = objects[task.config.device].position
        if task.config.on_riser:
            objects[task.config.device + "Riser"] = objects.pop("Riser")
        for spec in objects.values():
            px, py, pz = spec.position
            spec.position = (px + x - dx, py + y - dy, pz)
        task.setup(stage, seed=seed)
    drives = gauges(tasks, wrong)
    sim = SimulationRuntime.create(SimulationSettings())
    try:
        sim.initialize()
        carb.settings.get_settings().set_bool("/physics/disableContactProcessing", False)
        for _ in range(100):
            sim.step(render=False)
        for name, task in tasks.items():
            check_mass(sim, task)
            with patch("tasks.core.contact_sensors.robot_links", fixture_links):
                task.reset(sim)
            initial = task.evaluate()
            assert not initial.success and not initial.failure
            if name == "balance_scale":
                # The unknown charge tips the beam all the way to a stop.
                np.testing.assert_allclose(abs(initial.metrics["beam_deg"]), 3.5, atol=.02)
            if name == "set_timer_dial":
                start = task.device.GetChild("Knob").GetAttribute("xformOp:rotateXYZ").Get()[1]
                np.testing.assert_allclose(initial.metrics["angle_deg"], start, atol=.02)
        for step in range(len(drives[0][1])):
            for target, profile in drives:
                target.Set(float(profile[step]))
            sim.step(render=False)
            for name, task in tasks.items():
                result = task.evaluate()
                assert not result.success or result.metrics["released"]
                if name == "reset_service_panel" and step == 499:
                    depth = result.metrics["other_depth_mm" if wrong else "depth_mm"]
                    assert 2.6 < depth <= 4.32 and not result.success
        for name, task in tasks.items():
            result = task.evaluate()
            print("END", index, name, result, flush=True)
            if wrong and name == "reset_service_panel":
                assert not result.success and result.failure == "wrong_channel"
            else:
                assert result.success and result.metrics["operated"] and result.metrics["released"], result
    finally:
        sim.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--cases", nargs="+", type=int, default=list(range(6)))
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        for index in args.cases:
            trial(omni.usd.get_context(), index, False)
        trial(omni.usd.get_context(), 0, True)
