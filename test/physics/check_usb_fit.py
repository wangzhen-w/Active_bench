"""Axial fixture tests for the exported connector geometry in Isaac Sim."""

import argparse

import numpy as np
import yaml

from env.paths import ASSETS
from env.scene.composition import compose_scene
from env.simulation.config import SimulationSettings
from env.simulation.runtime import SimulationRuntime, application
from tasks.registry import load_task
from tasks.core.base_task import ObjectConfig, body_pose, place_object


def tabletop(ctx):
    """Check passive settling and sliding on the benchmark table."""
    import torch

    ctx.new_stage()
    stage = ctx.get_stage()
    compose_scene(stage)
    config = load_task("insert_usb").config
    for name, spec in config.objects.items():
        # Release each object 10 mm over its configured tabletop pose.
        start = (*spec.position[:2], spec.position[2] + .01)
        place_object(stage, name, spec.model_copy(update={"position": start}))
    sim = SimulationRuntime.create(SimulationSettings())
    try:
        sim.initialize()
        objects = [sim.scene.rigid_objects[p] for p in ("/World/MiniPC", "/World/USBDrive")]
        for obj, folder, variant in zip(objects, ("mini_pc", "usb_drive"), ("ports_123", "default")):
            spec = yaml.safe_load((ASSETS / "object" / folder / "properties.yaml").read_text())
            body = spec["bodies"][variant]
            mass = obj.data.default_mass.item() * 1000
            com = obj.root_physx_view.get_coms()[0, :3].cpu().numpy() * 1000
            inertia = obj.data.default_inertia.cpu().numpy().reshape(3, 3)
            print(folder, "PhysX mass (g)", mass, "COM (mm)", com, flush=True)
            np.testing.assert_allclose(mass, body["mass_g"], rtol=1e-6)
            np.testing.assert_allclose(com, body["com_mm"], atol=1e-5)
            np.testing.assert_allclose(inertia, body["inertia_at_com_kg_m2"], atol=inertia.max()*2e-6)
        for _ in range(125):
            sim.step(render=False)
        before = np.stack([obj.data.root_link_pose_w[0, :3].cpu().numpy() for obj in objects])
        np.testing.assert_allclose(before[:, 2], [.765, .7698], atol=.0001)
        for obj in objects:
            assert obj.data.root_lin_vel_w[0].norm() < .002
            obj.write_root_velocity_to_sim(torch.tensor([[.3, 0., 0., 0., 0., 0.]], device=obj.device))
        for _ in range(125):
            sim.step(render=False)
        after = np.stack([obj.data.root_link_pose_w[0, :3].cpu().numpy() for obj in objects])
        slide = (after - before)[:, 0] * 1000
        print("slide at 0.3 m/s (mm), PC and USB", slide, flush=True)
        assert 2 < slide[0] < slide[1] < 15, slide
        # A free case may slide but all four feet must stay on the table.
        feet = np.array([[x, y, 0., 1.] for x in (-.052, .052) for y in (-.043, .043)])
        np.testing.assert_allclose((feet @ body_pose(objects[0])[2])*1000, 765., atol=.03)
        for obj in objects:
            assert obj.data.root_lin_vel_w[0].norm() < .002
            assert obj.data.root_ang_vel_w[0].norm() < .02
    finally:
        sim.stop()


def gauge(stage, port, lateral=0., inverted=False):
    from pxr import Gf, UsdGeom, UsdPhysics

    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/World").GetPrim())
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, "Z")
    case = place_object(stage, "MiniPC", ObjectConfig(asset="mini_pc", position=(0., 0., 0.)))
    UsdPhysics.FixedJoint.Define(stage, "/World/Fixture").CreateBody1Rel().SetTargets([case.GetPath()])
    # The physical rail follows the socket axis. The drive tip is 36 mm
    # beyond its origin, so leave a 1 mm air gap and 95 µm vertical clearance.
    mouth = UsdGeom.Xformable(case.GetChild(f"Port{port}")).GetLocalTransformation()
    origin = mouth.Transform(Gf.Vec3d(.037, lateral, -.000095))
    axis = mouth.TransformDir(Gf.Vec3d.XAxis())
    orientation = mouth.ExtractRotationQuat()
    if inverted:
        orientation *= Gf.Quatd(0, 1, 0, 0)
    drive = place_object(stage, "USBDrive", ObjectConfig(asset="usb_drive", position=tuple(origin)))
    UsdGeom.Xformable(drive).AddOrientOp().Set(Gf.Quatf(orientation))
    rail = UsdPhysics.PrismaticJoint.Define(stage, "/World/Gauge")
    rail.CreateBody1Rel().SetTargets([drive.GetPath()])
    rail.CreateAxisAttr("X")
    rail.CreateLocalPos0Attr(Gf.Vec3f(*origin))
    rail.CreateLocalRot0Attr(Gf.Quatf(orientation))
    motor = UsdPhysics.DriveAPI.Apply(rail.GetPrim(), "linear")
    motor.CreateTypeAttr("force")
    motor.CreateMaxForceAttr(18.)
    motor.CreateStiffnessAttr(7000.)
    motor.CreateDampingAttr(14.)
    return motor.CreateTargetPositionAttr(0.), np.asarray(origin), np.asarray(axis)


def stroke(ctx, speed, *, port=2, lateral=0., inverted=False):
    ctx.new_stage()
    position, origin, axis = gauge(ctx.get_stage(), port, lateral, inverted)
    sim = SimulationRuntime.create(SimulationSettings(gravity=(0., 0., 0.)))
    try:
        sim.initialize()
        body = sim.scene.rigid_objects["/World/USBDrive"]
        n = round(12.7 / (speed * sim.settings.dt))
        travel = np.r_[np.zeros(10), np.linspace(0, 12.7, n), np.full(16, 12.7), np.linspace(12.7, -.3, n+1)]
        data = []
        for mm in travel:
            position.Set(-float(mm)*.001)
            # Service Kit during the long, low-speed stroke without rendering every frame.
            sim.step(render=(sim.physics_steps + 1) % 1000 == 0)
            point = body.data.root_link_pose_w[0, :3].cpu().numpy()
            depth = 1000 * (axis @ (origin - point)) - 1
            force = np.clip(7*(mm - 1 - depth), -18., 18.)
            data.append((depth, force))
        depth, force = np.asarray(data).T
        # Ignore the backstop reaction in the estimate of the mating force.
        loading = (np.arange(len(depth)) < n+10) & (depth < 9.9)
        return depth.max(), force[loading].max(), -force[n+26:].min(), depth[-1]
    finally:
        sim.stop()


def verify(speed):
    import omni.usd

    ctx = omni.usd.get_context()
    tabletop(ctx)
    for reason, options, limit in (("inverted", {"inverted": True}, 2.5),
                                    ("misaligned", {"lateral": .001}, .8),
                                    ("between ports", {"lateral": .013}, .6)):
        depth, *_ = stroke(ctx, 8., **options)
        print(reason, "max depth (mm)", depth, flush=True)
        assert depth < limit, (reason, depth)
    for port in (1, 2, 3):
        depth, push, pull, end = stroke(ctx, speed, port=port)
        print(f"USB {port} at {speed} mm/s, depth {depth:.3f} mm, peak push {push:.3f} N, "
              f"pull {pull:.3f} N", flush=True)
        assert 10.2 < depth < 10.5 and end < 0
        assert 1 < push < 10 and 8 < pull < 18 and push < pull


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--speed", type=float, default=.2, help="Reference speed in mm/s")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        verify(args.speed)
