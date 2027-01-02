"""Rotate the rubber wheel with a separate pair of loaded pads and check both end stops."""

import argparse
from unittest.mock import patch

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.core.contact_sensors import Contacts
from tasks.core.sightlines import arm_solids, bounds_in_link
from tasks.definitions.focus_projector import BASE, DEFOCUS, WHEEL, detail
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.check_collision_hulls import cook
from test.physics.fixtures import check_mass, physics, ram, scene, slide


def grip_radius():
    """Intersect rays through the finger contact band with the actual cooked support planes."""
    from pxr import Usd, UsdGeom, UsdUtils

    stage = Usd.Stage.CreateInMemory()
    load_task("focus_projector").setup(stage, seed=seeds_for("focus_projector")[0])
    cache = UsdUtils.StageCache.Get()
    key = cache.Insert(stage)
    samples = []
    try:
        for i in range(4):
            mesh = UsdGeom.Mesh.Get(stage, "/World/"+WHEEL+f"/Collision/Band{i}")
            basis = np.asarray(mesh.GetLocalTransformation())[:3, :3]
            _, planes = cook(key.ToLongInt(), mesh.GetPath())
            normals = np.linalg.solve(basis, planes[:, :3].T)
            angles = np.radians(90*i+np.arange(0., 90.01, .25))
            dots = np.array([np.cos(angles), np.sin(angles)]).T @ normals[:2]
            for z in (-.010, 0., .010):
                clearance = -1000.*(planes[:, 3]+z*normals[2])
                hit = np.full_like(dots, np.inf)
                np.divide(clearance, dots, out=hit, where=dots > 1.e-6)
                samples.extend(hit.min(axis=1))
    finally:
        cache.Erase(key)
    print(f"Cooked grip radius {min(samples):.3f} to {max(samples):.3f} mm", flush=True)
    np.testing.assert_allclose(samples, 22.5, atol=.050)


def fixture(stage):
    """Drive a test clamp about the wheel axis. Only friction turns the wheel."""
    from pxr import Gf, UsdGeom, UsdPhysics

    frame = stage.GetPrimAtPath("/World/"+WHEEL)
    origin = UsdGeom.XformCache().GetLocalToWorldTransform(frame).ExtractTranslation()
    rotor = ram(stage, "Clamp", origin)
    joint = UsdPhysics.RevoluteJoint.Define(stage, "/World/Turn")
    joint.CreateBody1Rel().SetTargets([rotor.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*origin))
    joint.CreateAxisAttr("Z")
    drive = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "angular")
    drive.CreateTypeAttr("force")
    drive.CreateStiffnessAttr(np.radians(2.))
    drive.CreateDampingAttr(np.radians(.04))
    drive.CreateMaxForceAttr(.28)
    fingers = []
    for i, sign in enumerate((-1., 1.)):
        offset = np.array([0., sign*.029, 0.])
        pad = ram(stage, f"Pad{i}", np.array(origin)+offset, (.012, .008, .016))
        fingers.append(slide(stage, pad, rotor, "Y", offset, 4500., 25., 6.))
    return drive.CreateTargetPositionAttr(0.), fingers


def trial(ctx, seed):
    stage = scene(ctx)
    task = load_task("focus_projector")
    task.setup(stage, seed=seed)
    turn, pads = fixture(stage)
    links = ["/World/Pad0", "/World/Pad1"]
    bounds = {p: bounds_in_link(stage.GetPrimAtPath(p)) for p in links}

    def solids(arms):
        yield from arm_solids(arms)
        for path in links:
            yield body_pose(sim.scene.rigid_objects[path]), bounds[path]

    with physics() as sim, patch("tasks.definitions.focus_projector.arm_solids", solids):
        task.settle(sim, 100)
        with patch("tasks.core.contact_sensors.robot_links", return_value=(links, [(0, 1)])):
            task.reset(sim)
        for k, asset in ((BASE, "album_projector/Body"), (WHEEL, "album_projector/Wheel"),
                         ("Screen", "tabletop_screen")):
            check_mass(task._bodies[k], asset, "default")
        reaction = Contacts(sim, "/World/"+WHEEL, *links)
        support = Contacts(sim, "/World/"+BASE, "/World/Table/tabletop")

        def advance(steps):
            for _ in range(steps):
                task.before_step()
                sim.step(render=False)
                result = task.evaluate()
                assert not result.failure, result
            return result

        def pinch(gap_mm):
            for offset in np.linspace(pads[0].Get(), (50.-gap_mm)*.0005, 70):
                pads[0].Set(float(offset))
                pads[1].Set(float(-offset))
                advance(1)
            return advance(35)

        def sweep(target):
            n = round(abs(target-turn.Get())/.13)
            for angle in np.linspace(turn.Get(), target, n):
                turn.Set(float(angle))
                advance(1)
            return advance(50)

        initial = advance(5)
        assert not initial.success and initial.metrics["screen_down"] and initial.metrics["projector_down"], initial
        initial_detail = detail(task._picture.pixels)
        held = pinch(43.)
        forces = np.linalg.norm(reaction.read(.01).support, axis=1)
        assert np.all((forces > 2.) & (forces < 6.)), forces
        weight = 9.81*sum(task._bodies[k].data.default_mass.item() for k in (BASE, WHEEL))
        load = support.read(.01).support[0, 2]
        np.testing.assert_allclose(load, weight, rtol=.05)
        assert not held.metrics["released"], held

        # The fixture deliberately knows the nominal focus angle. The task
        # demonstration only sees how the projected edges change.
        goal = -task._side*DEFOCUS/task._gain
        wrong = sweep(-.4*goal)
        assert abs(wrong.metrics["wheel_deg"]+.4*goal) < 1., wrong
        assert not wrong.metrics["sharp"] and detail(task._picture.pixels) < initial_detail
        focused = sweep(goal)
        assert focused.metrics["sharp"] and detail(task._picture.pixels) > 3.*initial_detail, focused
        pressed = advance(200)
        assert not pressed.success and not pressed.metrics["released"], pressed
        pinch(54.)
        settled = advance(180)
        assert settled.success and settled.metrics["released"], settled
        assert abs(settled.metrics["wheel_deg"]-goal) < 1., settled
        assert not pinch(43.).success, "regrasped wheel"
        stops = []
        for target in (82., -92.):
            out = sweep(target)
            stops.append(out.metrics["wheel_deg"])
            assert abs(stops[-1]-np.sign(target)*72.) < .6, out
            assert not out.success and not out.metrics["sharp"], out
        pinch(54.)
        assert not advance(200).success, "passing through focus is insufficient"
        shift = np.linalg.norm(body_pose(task._bodies[BASE])[:3, 3]-task._start[BASE][:3, 3])*1000.
        assert shift < 1., shift
        print(f"PASS {seed} grip {forces.round(2)} N support {load:.2f} N "
              f"focus {settled.metrics['wheel_deg']:.2f} deg stops {np.round(stops, 2)} deg "
              f"base shift {shift:.3f} mm", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        grip_radius()
        for number in seeds_for("focus_projector")[:2]:
            trial(omni.usd.get_context(), number)
