"""Check gravity loads, die pressure, sliding rack clearance in Isaac."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import tilt_deg
from tasks.registry import load_task
from test.physics.fixtures import add, check_mass, physics, scene


def support_tests(ctx):
    """Release each item above the correct physical support. No robot inputs or task-specific controllers."""
    from pxr import Gf, UsdGeom, UsdPhysics

    stage = scene(ctx)
    models, cases = {}, {}

    def sample(name, asset, x, y, z=0., yaw=0., variant=None):
        root = add(stage, name, asset, x, y, z, yaw)
        if variant:
            select_variant(root, *variant)
        models[name] = (asset, variant[1] if variant else "default")

    # The index points along +Y toward OPEN on the left wall. Test pressure on the lid.
    sample("Carton", "shipping_carton", -320, 274, variant=("MarkedFace", "left"))
    sample("Stamp", "arrow_stamp", -320, 274, 61., 0., ("Angle", 90))
    mass = UsdGeom.Cube.Define(stage, "/World/Load")
    mass.CreateSizeAttr(.022)
    mass.AddTranslateOp().Set(Gf.Vec3d(-.320, .274, .76504 + .061 + .0558 + .0111))
    UsdPhysics.RigidBodyAPI.Apply(mass.GetPrim())
    UsdPhysics.MassAPI.Apply(mass.GetPrim()).CreateMassAttr(.100)
    UsdPhysics.CollisionAPI.Apply(mass.GetPrim())
    cases["Stamp"] = ("Carton", (0, 0, 60))
    sample("Pad", "ink_pad", -127, 281)
    sample("Idle", "arrow_stamp", -127, 281, 11, variant=("Angle", 0))
    cases["Idle"] = ("Pad", (0, 0, 10))

    for i, z in enumerate((80, 127, 174)):
        sample(f"Rack{i}", "tray_rack", -320, 162*i-282, variant=("Vacancy", i))
        sample(f"Tray{i}", "handled_tray", -323, 162*i-282, z+5)
        cases[f"Tray{i}"] = (f"Rack{i}", (-3, 0, z))

    with physics() as sim:
        bodies = sim.scene.rigid_objects
        for key, (asset, value) in models.items():
            check_mass(bodies["/World/"+key], asset, value)
        contacts = {name: Contacts(sim, "/World/"+name, "/World/"+support)
                    for name, (support, _) in cases.items()}
        forces = []
        for step in range(250):
            sim.step(render=False)
            # Sample after settling and before PhysX puts the supported bodies to sleep.
            if 40 <= step < 85:
                forces.append([contact.read(.01).support[0, 2] for contact in contacts.values()])

        carton = body_pose(bodies["/World/Carton"])
        # The box bottom is Z=0 in product coordinates. Check the corners,
        # since a convex hull approximation can sink just one edge.
        corners = np.array([[x, y, 0., 1.] for x in (-.050, .050) for y in (-.085, .085)])
        heights = (corners @ carton[2]) * 1000
        print("loaded carton base heights (mm)", np.round(heights, 4), flush=True)
        np.testing.assert_allclose(heights, 765., atol=.03)
        assert tilt_deg(carton) < .02

        for i, (name, (station, expected)) in enumerate(cases.items()):
            item = bodies["/World/"+name]
            pose = np.linalg.solve(body_pose(bodies["/World/"+station]), body_pose(item))
            downward = item.data.default_mass.item() + (.100 if name == "Stamp" else 0.)
            upward = float(np.mean(np.asarray(forces)[:, i]))
            print(name, "settled (mm)", np.round(pose[:3, 3]*1000, 3),
                  "upward and weight (N)", round(upward, 4), round(9.81*downward, 4), flush=True)
            np.testing.assert_allclose(pose[:3, 3]*1000, expected, atol=.45)
            assert tilt_deg(pose) < 1
            assert float(item.data.root_lin_vel_w[0].norm()) < .002
            assert float(item.data.root_ang_vel_w[0].norm()) < .08
            np.testing.assert_allclose(upward, downward*9.81, rtol=.04)
            if name == "Stamp":
                success = load_task("stamp_carton").config.success
                above = np.asarray(forces)[:, i] >= success.press_n
                assert np.all(above) and len(above) * sim.control_dt >= success.press_s


def shelf_gauge(ctx):
    """Move a level tray in a linear gauge. Loaded shelves must physically block it."""
    from pxr import Gf, UsdPhysics

    stage = scene(ctx)
    targets = []
    for i, vacancy in enumerate((1, 2)):
        y = 240*i-120
        rack = add(stage, f"Rack{i}", "tray_rack", -120, y)
        select_variant(rack, "Vacancy", vacancy)
        clamp = UsdPhysics.FixedJoint.Define(stage, f"/World/Clamp{i}")
        clamp.CreateBody1Rel().SetTargets([rack.GetPath()])
        clamp.CreateLocalPos0Attr(Gf.Vec3f(-.120, .001*y, .76504))
        tray = add(stage, f"Tray{i}", "handled_tray", 5, y, 130.)
        guide = UsdPhysics.PrismaticJoint.Define(stage, f"/World/Guide{i}")
        guide.CreateBody1Rel().SetTargets([tray.GetPath()])
        guide.CreateAxisAttr("X")
        guide.CreateLocalPos0Attr(Gf.Vec3f(.005, .001*y, .89504))
        motor = UsdPhysics.DriveAPI.Apply(guide.GetPrim(), "linear")
        motor.CreateTypeAttr("force")
        motor.CreateMaxForceAttr(4.)
        motor.CreateStiffnessAttr(6000.)
        motor.CreateDampingAttr(40.)
        targets.append(motor.CreateTargetPositionAttr(0.))
    with physics() as sim:
        for distance in np.r_[np.linspace(0., -.128, 320), np.full(25, -.128)]:
            for target in targets:
                target.Set(float(distance))
            sim.step(render=False)
        x = [body_pose(sim.scene.rigid_objects[f"/World/Tray{i}"])[0, 3] * 1000 + 120 for i in range(2)]
        print("Vacant and occupied shelf tray centres (mm)", x, flush=True)
        # Occupied volume ends at rack x=18 mm. The unloaded tray extends 40 mm behind its centre.
        np.testing.assert_allclose(x, [-3, 58], atol=.45)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        support_tests(context)
        shelf_gauge(context)
