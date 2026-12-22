"""Physical gauge tests for the free-standing balance and timer, without robot control.

Replace the robot fingers with driven contact probes.
Use the real task contact filters, force thresholds and success conditions.
"""

import argparse
from math import radians
from unittest.mock import patch

import numpy as np

from env.scene.composition import compose_scene
from env.simulation.config import SimulationSettings
from env.simulation.runtime import SimulationRuntime, application
from tasks.registry import load_task
from test.layouts.bank import seeds_for

DEVICES = {
    "balance_scale": (-.04, .175),
    "set_timer_dial": (-.04, -.24),
}


def fixture_links(scene):
    # Distant probes cannot act as the two fingers of the same gripper.
    names = ("ScaleProbe", "TimerProbe")
    return ["/World/"+name for name in names], [(0, 1)]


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

    timer = tasks["set_timer_dial"]
    scale = tasks["balance_scale"]
    arm = UsdPhysics.MassAPI(scale.device.GetChild("Beam"))
    poise = UsdPhysics.MassAPI(scale.device.GetChild("Poise"))
    # Use the actual static torques to set the independent fixture target.
    balance = -arm.GetMassAttr().Get()*1000*arm.GetCenterOfMassAttr().Get()[0]
    for name in ("Weight", "RearWeight"):
        load = scale.device.GetChild(name)
        x = load.GetAttribute("xformOp:translate").Get()[0]
        balance -= UsdPhysics.MassAPI(load).GetMassAttr().Get()*1000*x
    x = balance/poise.GetMassAttr().Get()
    start = 1000*scale.device.GetChild("Poise").GetAttribute("xformOp:translate").Get()[0]
    side = np.sign(x-start)
    shift = x-start+1.3*side
    slider = probe(scale, (start-14.7*side, 0, 117), (5, 9, 5), "X", shift, shift-6*side)

    angle = 216*(timer.target_min/timer.range_min-.5)
    if wrong:
        angle = -angle
    start = timer.device.GetChild("Knob").GetAttribute("xformOp:rotateXYZ").Get()[1]
    side = np.sign(angle-start)
    dial = probe(timer, (0, 0, 0), (5, 11, 5), "Y", angle+.25*side, angle-9*side,
                 roller=(-12.9*side, -32, 9), start=start-9*side)

    return [slider, dial]


def trial(ctx, index, wrong):
    import carb

    ctx.new_stage()
    stage = ctx.get_stage()
    compose_scene(stage)
    tasks = {}
    for name, (x, y) in DEVICES.items():
        task = tasks[name] = load_task(name)
        seed = seeds_for(name)[index]
        # The two independent fixtures share a stage in this test. Move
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
                # The near-balance starts leave the needle between its stops.
                assert task.config.success.level_deg < abs(initial.metrics["beam_deg"]) <= 3.53, initial
                assert abs(initial.metrics["weight_gap_mm"]) < .05, initial
                assert abs(initial.metrics["rear_weight_gap_mm"]) < .05, initial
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
        for name, task in tasks.items():
            result = task.evaluate()
            print("END", index, name, result, flush=True)
            if name == "balance_scale":
                assert result.metrics["weight_supported"], result
                assert result.metrics["rear_weight_supported"], result
            if wrong and name == "set_timer_dial":
                assert not result.success and result.metrics["operated"] and result.metrics["released"], result
                assert abs(result.metrics["error_deg"]) > 30., result
            else:
                assert result.success and result.metrics["operated"] and result.metrics["released"], result
    finally:
        sim.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    # Cases 39 and 42 exercise the longest strokes with two 5 g and two 50 g weights.
    parser.add_argument("--cases", nargs="+", type=int, default=[*range(6), 39, 42])
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        for index in args.cases:
            trial(omni.usd.get_context(), index, False)
        trial(omni.usd.get_context(), 0, True)
