"""Check breakaway and rebound on a selection of installed tabletop materials in Isaac Sim."""

import argparse
from tempfile import TemporaryDirectory

import numpy as np
import torch
import yaml

from env.scene.composition import compose_scene
from env.simulation.runtime import application
from test.layouts.scenes import wide_preset
from test.physics.fixtures import physics


def slide_probes(stage, names):
    """Use fixed 48 × 24 × 8 mm polymer coupons independent of task assets."""
    from pxr import Gf, PhysxSchema, UsdGeom, UsdPhysics, UsdShade

    stock = UsdShade.Material.Define(stage, "/World/SliderMaterial")
    material = UsdPhysics.MaterialAPI.Apply(stock.GetPrim())
    material.CreateStaticFrictionAttr(.43)
    material.CreateDynamicFrictionAttr(.31)
    material.CreateRestitutionAttr(.18)
    for i, name in enumerate(names):
        tile = UsdGeom.Cube.Define(stage, "/World/"+name)
        tile.CreateSizeAttr(1.)
        tile.AddTranslateOp().Set(Gf.Vec3d(-.090, i*.090, .76904))
        tile.AddScaleOp().Set(Gf.Vec3f(.048, .024, .008))
        prim = tile.GetPrim()
        UsdPhysics.RigidBodyAPI.Apply(prim)
        UsdPhysics.MassAPI.Apply(prim).CreateDensityAttr(1190.)
        UsdPhysics.CollisionAPI.Apply(prim)
        PhysxSchema.PhysxCollisionAPI.Apply(prim).CreateContactOffsetAttr(.00004)
        UsdShade.MaterialBindingAPI.Apply(prim).Bind(stock, materialPurpose="physics")
    return material.GetStaticFrictionAttr().Get()


def drop_probe(stage):
    """An 18 mm acetal reference sphere for measuring normal restitution."""
    from pxr import Gf, PhysxSchema, UsdGeom, UsdPhysics, UsdShade

    ball = UsdGeom.Sphere.Define(stage, "/World/Ball")
    ball.CreateRadiusAttr(.009)
    ball.AddTranslateOp().Set(Gf.Vec3d(0., -.150, .76504+.009+.125))
    prim = ball.GetPrim()
    UsdPhysics.RigidBodyAPI.Apply(prim)
    UsdPhysics.MassAPI.Apply(prim).CreateDensityAttr(1420.)
    UsdPhysics.CollisionAPI.Apply(prim)
    PhysxSchema.PhysxCollisionAPI.Apply(prim).CreateContactOffsetAttr(.00004)
    probe = UsdShade.Material.Define(stage, "/World/ProbeMaterial")
    material = UsdPhysics.MaterialAPI.Apply(probe.GetPrim())
    material.CreateRestitutionAttr(.25)
    UsdShade.MaterialBindingAPI.Apply(prim).Bind(probe, materialPurpose="physics")
    return material.GetRestitutionAttr().Get()


def trial(ctx, preset, finish):
    from code_assets_gen.scene_materials import SURFACES

    ctx.new_stage()
    stage = ctx.get_stage()
    compose_scene(stage, scene_config=preset, mode="random", seed=0, room="maker_workshop",
                  table="rectangular_table", finish=finish)
    rebound = drop_probe(stage)
    tile_ids = ("Light", "Probe", "Heavy")
    friction = slide_probes(stage, tile_ids)

    surface = SURFACES[finish]
    mu = (surface.static + friction) / 2
    expected_bounce = (surface.restitution + rebound) / 2
    # A distributed friction patch can slip before the nominal static limit.
    # Bracket that limit and also use an identical force across all finishes.
    loads = (.85 * mu, .55, 1.15 * mu)
    with physics() as sim:
        objects = sim.scene.rigid_objects
        ball = objects["/World/Ball"]
        tiles = [objects["/World/" + name] for name in tile_ids]

        def positions():
            return np.array([item.data.root_link_pose_w[0, 0].item() for item in tiles])

        velocities = []
        start = positions()
        for step in range(100):
            # Settle first. Ramp the tangential load over 120 ms to avoid an impulse.
            if 36 <= step < 66:
                for tile, load in zip(tiles, loads):
                    force = torch.zeros((1, 1, 3), device=tile.device)
                    force[0, 0, 0] = (step - 35) / 30 * load * tile.data.default_mass.item() * 9.81
                    tile.set_external_force_and_torque(force, torch.zeros_like(force))
            sim.step(render=False)
            velocities.append(ball.data.root_lin_vel_w[0, 2].item())

        drift = 1000 * (positions() - start)
        hit = np.argmin(velocities)
        incoming, outgoing = -velocities[hit], velocities[hit + 1]
        ratio = outgoing / incoming
        print(f"{finish}: slide in mm {drift}, restitution {ratio:.4f} (expected {expected_bounce:.4f})")
        # One step of gravitational velocity change bounds the impact sampling uncertainty.
        assert incoming > 1.5 and outgoing > 0
        assert abs(ratio - expected_bounce) < 9.81 * sim.settings.dt / incoming
        assert abs(drift[0]) < .1 and drift[2] > 3., drift
        return drift[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu), TemporaryDirectory() as folder:
        import omni.usd

        preset = wide_preset(folder)
        from env.scene.config import DEFAULT_SCENE_CONFIG
        tabletop = yaml.safe_load(DEFAULT_SCENE_CONFIG.read_text())["tabletop"]["include"]
        finishes = [*tabletop, "mahogany", "black_rubber", "clear_glass", "cork"]
        slides = {name: trial(omni.usd.get_context(), preset, name) for name in finishes}
        assert abs(slides["linen_laminate"] - slides["basalt_laminate"]) < .2, slides
        assert slides["linen_laminate"] > slides["white_oak"] > slides["cork"], slides
        assert abs(slides["black_rubber"]) < .1
        assert slides["clear_glass"] > slides["mahogany"] > slides["cork"] > 3., slides
