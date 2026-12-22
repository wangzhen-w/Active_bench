"""Passive mechanism tests in Isaac Sim.

Force-limited fixture pads contact the actual handles, lid and socket. The pads
stand in for fingers in the contact views. No camera, planner or VLA is used.
"""

import argparse
from math import atan2, pi
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from env.simulation.runtime import application
from tasks.registry import load_task
from test.physics.fixtures import check_mass, physics, ram, scene, slide


def initialize(sim, task, pads):
    for _ in range(100):
        sim.step(render=False)
    for name in task.objects:
        key = "default"
        check_mass(sim.scene.rigid_objects["/World/"+name], task.config.objects[name].asset, key)
    paths = ["/World/"+name for name in pads]
    pairs = [(i, i+1) for i in range(0, len(pads), 2)]
    with patch("tasks.core.contact_sensors.robot_links", return_value=(paths, pairs)):
        task.reset(sim)


def armature(stage, name, pivot, z, angle):
    """Rotary finger guided about the same axis as the case hinge."""
    from pxr import Gf, UsdPhysics

    arm = np.array([-.121, 0., z])
    pos = pivot+Rotation.from_euler("y", angle, degrees=True).apply(arm)
    obj = ram(stage, name, pos, (.014, .012, .010), angle)
    joint = UsdPhysics.RevoluteJoint.Define(stage, obj.GetPath().AppendChild("Drive"))
    joint.CreateLocalPos0Attr(Gf.Vec3f(*pivot))
    joint.CreateLocalPos1Attr(Gf.Vec3f(*(-arm)))
    joint.CreateBody1Rel().SetTargets([obj.GetPath()])
    joint.CreateAxisAttr("Y")
    motor = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "angular")
    motor.CreateTypeAttr("force")
    motor.CreateMaxForceAttr(.4)
    motor.CreateStiffnessAttr(4*pi/180)
    motor.CreateDampingAttr(.14*pi/180)
    return motor.CreateTargetPositionAttr(angle)


def socket(ctx, seed, obstruct=False):
    stage = scene(ctx)
    task = load_task("replenish_socket_case")
    task.setup(stage, seed=seed)
    case = np.asarray(task.config.objects["Case"].position)
    pivot = case + [.055, 0, .029]
    lower = armature(stage, "Opener", pivot, .008, 0.)
    upper = armature(stage, "Closer", pivot, .052, 107.)
    origin = np.array(task.objects[task._target].GetAttribute("xformOp:translate").Get()) + [0, 0, .037]
    delta = (case + task._well[:3, 3] - origin)[:2]
    travel = np.linalg.norm(delta)
    bridge = ram(stage, "Bridge", origin)
    carriage = ram(stage, "Lift", origin)
    horiz = slide(stage, bridge, None, "X", origin, 13000., 120., 25., atan2(delta[1], delta[0]))
    lift = slide(stage, carriage, bridge, "Z", (0., 0., 0.), 13000., 120., 25.)
    clamps = []
    for side, name in ((1, "A"), (-1, "B")):
        axis = np.array([side*.024, 0., 0.])
        pad = ram(stage, "Jaw"+name, origin+axis, (.008, .014, .018))
        grip = slide(stage, pad, carriage, "X", axis, 3000., 18., 5.)
        clamps.append((side, grip))
    jaw_stroke = .020 - {10: .0072, 13: .0092, 17: .0115}[task.size] + .0015

    with physics() as sim:
        initialize(sim, task, ["Opener", "Closer", "JawA", "JawB"])
        # The negative control leaves the withdrawn jaws in the closing arc.
        final_lift = .095 if obstruct else .165
        for step in range(3000):
            t = step*sim.control_dt
            lower.Set(float(np.interp(t, [.2, 1.8, 2., 3.6], [0, 103, 103, 0])))
            upper.Set(float(np.interp(t, [8.3, 9.4, 10.4], [107, 36, 107])))
            lift.Set(float(np.interp(t, [2.6, 3.7, 6.4, 7.3, 7.85, 8.8], [0, .095, .095, .013, .013, final_lift])))
            horiz.Set(float(np.interp(t, [3.8, 6.2], [0., travel])))
            close = np.interp(t, [2., 2.45, 7.4, 7.8], [0., 1., 1., 0.])
            for side, grip in clamps:
                grip.Set(-float(side*jaw_stroke*close))
            sim.step(render=False)
            result = task.evaluate()
            assert result.failure is None, result
            if 4. <= t <= 6.:
                assert result.metrics["lid_deg"] > 100.
                assert result.metrics["lifted"] and task._spare_contact.read(.015).pinched
            if result.success:
                break
        print("Socket", seed, "obstructed" if obstruct else "clear", result, flush=True)
        assert result.metrics["seated"] and result.metrics["supported"]
        if obstruct:
            assert not result.success and result.metrics["lid_deg"] > 65.
        else:
            assert result.success and result.metrics["stable_seconds"] >= .5


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        # Three sizes in a matched spare order, then shortest and longest travel.
        for number in (0, 18, 32, 7, 54):
            socket(context, number)
        socket(context, 0, obstruct=True)
