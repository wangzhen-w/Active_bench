"""Mechanical fixtures. No camera motion, perception algorithms or task policies."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, local_frame, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import add, physics, scene


def measure(ctx):
    # A moving steel pad drives the plunger by contact, then retracts.
    from pxr import Gf, UsdGeom, UsdPhysics

    from tasks.core.instrument_task import set_slide_start
    from tasks.definitions.set_dosing_volume import capacity_ml

    stage = scene(ctx)
    gauges = []
    for i, (zero, ml) in enumerate(((0, 40), (13, 50), (26, 60))):
        y = (i-1)*210.
        device = add(stage, f"Dispenser{i}", "dosing_gauge", 0, y)
        select_variant(device.GetChild("Frame"), "Zero", zero)
        set_slide_start(device.GetChild("Plunger"), 38)
        origin = (.021, y*.001, .851)
        nose = UsdGeom.Cube.Define(stage, f"/World/Ram{i}")
        nose.CreateSizeAttr(.01)
        nose.AddTranslateOp().Set(Gf.Vec3d(*origin))
        UsdPhysics.RigidBodyAPI.Apply(nose.GetPrim())
        UsdPhysics.MassAPI.Apply(nose.GetPrim()).CreateMassAttr(.08)
        UsdPhysics.CollisionAPI.Apply(nose.GetPrim())
        rail = UsdPhysics.PrismaticJoint.Define(stage, f"/World/Guide{i}")
        rail.CreateBody1Rel().SetTargets([nose.GetPath()])
        rail.CreateAxisAttr("X")
        rail.CreateLocalPos0Attr(Gf.Vec3f(*origin))
        motor = UsdPhysics.DriveAPI.Apply(rail.GetPrim(), "linear")
        motor.CreateTypeAttr("force")
        motor.CreateMaxForceAttr(4.)
        motor.CreateStiffnessAttr(8000.)
        motor.CreateDampingAttr(45.)
        stroke = ml*1000/(np.pi*17**2) + zero - 38 + 1
        gauges.append((zero, ml, motor.CreateTargetPositionAttr(0.), stroke))
    with physics() as sim:
        bodies = sim.scene.rigid_objects
        for f in np.r_[np.zeros(75), np.linspace(0, 1, 250), np.ones(80), np.linspace(1, .45, 70), np.full(220, .45)]:
            for _, _, target, mm in gauges:
                target.Set(float(f*mm*.001))
            sim.step(render=False)
        for i, (zero, ml, _, _) in enumerate(gauges):
            base, plunger = (bodies[f"/World/Dispenser{i}/{k}"] for k in ("Frame", "Plunger"))
            x = 1000*np.linalg.solve(body_pose(base), body_pose(plunger))[0, 3]
            vol = capacity_ml(x, zero-113)
            print("Dispenser", zero, "index mm", x, "nominal mL", vol, flush=True)
            assert abs(vol-ml) < 1.5
            assert float(plunger.data.root_lin_vel_w[0].norm()) < .002


def pins(ctx):
    """Apply the same axial test load. A 9 mm offset must block the tip against the lug."""
    from pxr import UsdPhysics

    from tasks.core.instrument_task import set_slide_start

    stage = scene(ctx)
    cases = [(-9, 9), (0, 0), (9, -9), (9, 0)]
    for i, (dx, start) in enumerate(cases):
        root = add(stage, f"Clevis{i}", "clevis_fixture", 340*(i//2)-170, 380*(i%2)-165)
        select_variant(root, "Bore", dx+9)
        set_slide_start(root.GetChild("Lug"), start)
        drive = UsdPhysics.DriveAPI(root.GetChild("Travel"), "linear")
        drive.GetTargetPositionAttr().Set(.0505)
        drive.GetMaxForceAttr().Set(3.)
        drive.GetStiffnessAttr().Set(4000.)
        drive.GetDampingAttr().Set(55.)
    with physics() as sim:
        bodies = sim.scene.rigid_objects
        for _ in range(460):
            sim.step(render=False)
        for i, (dx, start) in enumerate(cases):
            frame, pin = (body_pose(bodies[f"/World/Clevis{i}/{name}"]) for name in ("Frame", "Pin"))
            projection = np.linalg.solve(frame, pin)[1, 3]*1000-30
            print("Clevis", dx, start, "pin projection (mm)", projection, flush=True)
            if dx+start == 0:
                assert 4.5 < projection < 6.1
            else:
                assert -42 < projection < -41


def serving(ctx):
    """Pull and close one full and one partly served drawer. Its contents ride by friction."""
    from pxr import UsdPhysics

    from tasks.definitions.serve_tea_tin import in_bay, on_saucer

    stage = scene(ctx)
    bays, drives = {}, []
    for i, x in enumerate((-195, 195)):
        chest = add(stage, f"Chest{i}", "tea_chest", x, 12)
        drive = UsdPhysics.DriveAPI(chest.GetChild("Glides"), "linear")
        drive.GetMaxForceAttr().Set(3.)
        drive.GetDampingAttr().Set(65.)
        drive.GetStiffnessAttr().Set(3200.)
        drives.append(drive.GetTargetPositionAttr())
        for j in range(3):
            if i == j == 1:
                continue
            name = f"Tin{i}_{j}"
            add(stage, name, "tea_tin", x+88*(j-1), 12, 24.04)
            bays[name] = (i, local_frame(chest.GetChild("Drawer"), f"Bay{j}"))
    dish = add(stage, "Saucer", "tea_saucer", 140, -294)
    centre = local_frame(dish, "Centre")
    add(stage, "Mint", "tea_tin", 140, -294, 10.)
    limits = load_task("serve_tea_tin").config.success
    with physics() as sim:
        bodies = sim.scene.rigid_objects
        support = Contacts(sim, "/World/Mint", "/World/Saucer")
        force = []
        for tick, travel in enumerate(np.r_[np.zeros(100), np.linspace(0., -.12, 460), np.full(90, -.12),
                                          np.linspace(-.12, 0., 460), np.zeros(220)]):
            for target in drives:
                target.Set(float(travel))
            sim.step(render=False)
            if 40 <= tick < 80:
                force.append(support.read(.01).support[0, 2])
            if tick in (640, 1329):
                for name, (i, bay) in bays.items():
                    tray = body_pose(bodies[f"/World/Chest{i}/Drawer"])
                    frame = body_pose(bodies[f"/World/Chest{i}/Frame"])
                    opening = -np.linalg.solve(frame, tray)[1, 3]*1000
                    rel = np.linalg.solve(tray @ bay, body_pose(bodies["/World/"+name]))
                    print("Tea", name, "open mm", opening, "in bay", rel[:3, 3]*1000, flush=True)
                    assert in_bay(rel, limits)
                    assert opening >= limits.opened_mm if tick == 640 else abs(opening) <= limits.closed_mm
        served = np.linalg.solve(body_pose(bodies["/World/Saucer"]) @ centre, body_pose(bodies["/World/Mint"]))
        assert on_saucer(served, limits)
        assert np.mean(force) >= limits.support_n



def spray(ctx, *, all_layouts=False):
    """With the rack home, the same initial angular velocity tests three real loads."""
    from pxr import Gf, UsdGeom, UsdPhysics

    from env.scene.composition import compose_scene
    from tasks.definitions.clear_spray_arm import RACK, SPRAY, TOOLS, layout

    task = load_task("clear_spray_arm")
    seeds = seeds_for("clear_spray_arm") if all_layouts else (0, 1, 2, 3)
    for seed in seeds:
        side, _, blocked, _, opening = layout(seed)
        for moved in (None, "Short", blocked):
            ctx.new_stage()
            stage = ctx.get_stage()
            compose_scene(stage, limits=task.config.scene_limits)
            task.setup(stage, seed=seed)
            # Seat everything before the trial. Only the chosen blade changes slots.
            lifted = task._rack_home @ task._free
            for name in (*TOOLS, "BowlA", "BowlB", "Washer/Rack", "Washer/Spray"):
                body = stage.GetPrimAtPath("/World/"+name)
                xf = UsdGeom.XformCommonAPI(body)
                start = xf.GetXformVectors(0.)[0]
                point = (Gf.Vec3d(*lifted[:2, 3], start[2]) if name == moved
                         else start+Gf.Vec3d(.001*opening, 0., 0.))
                xf.SetTranslate(point)
            rotor = stage.GetPrimAtPath(SPRAY)
            UsdPhysics.RigidBodyAPI(rotor).CreateAngularVelocityAttr(Gf.Vec3f(0., 0., -side*92.))
            with physics() as sim:
                bodies = sim.scene.rigid_objects
                detector = Contacts(sim, SPRAY, *("/World/"+key for key in TOOLS))
                peak = np.zeros(len(TOOLS))
                angles = []
                for _ in range(round(6/sim.settings.dt)):
                    sim.step(render=False)
                    vane = body_pose(bodies[SPRAY])
                    angles.append(np.arctan2(vane[1, 0], vane[0, 0]))
                    force = detector.read(.01).support
                    peak = np.maximum(peak, np.linalg.norm(force, axis=1))
                turn = np.degrees(np.ptp(np.unwrap(angles)))
                hits = [key for key, value in zip(TOOLS, peak) if value > .01]
                print("Spray", seed, "moved", moved, "struck", hits, "turn", turn,
                      "peak N", peak, flush=True)
                assert abs(body_pose(bodies[RACK])[0, 3] - task._rack_home[0, 3]) < .003
                if moved == blocked:
                    assert not hits and turn >= 360.
                else:
                    assert hits == [blocked] and turn < 180.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--all-spray-layouts", action="store_true",
                        help="Test blocked, wrong and cleared loads in every registered dishwasher layout")
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        for test in (pins, serving, measure):
            test(context)
            print("Fixture passed", test.__name__, flush=True)
        spray(context, all_layouts=args.all_spray_layouts)
        print("Fixture passed", spray.__name__, flush=True)
