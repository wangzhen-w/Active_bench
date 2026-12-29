"""A small pourable charge of water. Isaac Sim PBD needs GPU dynamics.

The robot still uses the benchmark's usual CPU tensor interface. Only enable
particle and renderer settings for the lifetime of a scene containing water.
"""

from contextlib import contextmanager
import math

import numpy as np


@contextmanager
def particle_simulation():
    import carb
    from isaacsim.core.simulation_manager import SimulationManager

    settings = carb.settings.get_settings()
    options = {
        "/physics/cudaDevice": 0,
        "/physics/updateParticlesToUsd": True,
        "/physics/updateToUsd": True,
        "/physics/updateVelocitiesToUsd": True,
        # Accurate occlusion of the refracting free surface by the cup and clay.
        "/rtx/rendermode": "PathTracing",
        "/rtx/pathtracing/spp": 4,
        "/rtx/pathtracing/totalSpp": 64,
        "/rtx/pathtracing/maxBounces": 12,
        "/rtx/pathtracing/maxSpecularAndTransmissionBounces": 12,
        "/rtx/pathtracing/optixDenoiser/enabled": True,
    }
    previous = {key: settings.get(key) for key in options}
    try:
        # These attributes belong to this disposable USD scene. Kit settings below are process-wide.
        SimulationManager.set_broadphase_type("GPU", physics_scene="/World/PhysicsScene")
        SimulationManager.enable_gpu_dynamics(flag=True, physics_scene="/World/PhysicsScene")
        for key, value in options.items():
            settings.set(key, value)
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                settings.destroy_item(key)
            else:
                settings.set(key, value)


def water_grid(pitch):
    """Millimetres. Keep the same cup, fill height and density when refining the sampling."""
    radius = 24.0 - 0.7 * pitch
    half_width = math.floor(radius / pitch)
    coords = np.arange(-half_width, half_width + 1) * pitch
    levels = np.arange(round(28.0 / pitch)) * pitch
    return [(x, y, 7.5 + z) for x in coords for y in coords if x * x + y * y < radius**2 for z in levels]


def fill_cup(st, origin_m, pitch=3.5):
    from pxr import Gf, Sdf, UsdShade
    from omni.physx.scripts import particleUtils, physicsUtils

    rest = pitch * 0.0005
    system = "/World/WaterSim"
    material_path = "/World/Looks/FreshWater"
    particles = particleUtils.add_physx_particle_system(
        st,
        system,
        simulation_owner=Sdf.Path("/World/PhysicsScene"),
        rest_offset=rest,
        solid_rest_offset=rest / 0.6 * 0.99,
        fluid_rest_offset=rest,
        particle_contact_offset=rest / 0.6,
        contact_offset=rest * 1.55,
        enable_ccd=True,
        solver_position_iterations=7,
        max_velocity=1.96,
        max_depenetration_velocity=0.48,
    )
    particleUtils.add_pbd_particle_material(
        st,
        material_path,
        cohesion=0.01,
        friction=0.07,
        surface_tension=0.0002,
        viscosity=0.002,
        damping=0.015,
        vorticity_confinement=0.0,
    )
    physicsUtils.add_physics_material_to_prim(st, particles.GetPrim(), material_path)
    initial = [Gf.Vec3f(*(np.asarray(origin_m) + np.asarray(p) * 0.001)) for p in water_grid(pitch)]
    fluid = particleUtils.add_physx_particleset_points(
        st,
        "/World/Water",
        initial,
        [Gf.Vec3f(0.0)] * len(initial),
        [pitch * 0.001] * len(initial),
        system,
        self_collision=True,
        fluid=True,
        particle_group=0,
        particle_mass=0.0,
        density=998.0,
    )
    particleUtils.add_physx_particle_isosurface(
        st,
        system,
        enabled=True,
        grid_spacing=rest * 0.85,
        surface_distance=rest * 1.5,
        num_mesh_smoothing_passes=3,
        num_mesh_normal_smoothing_passes=3,
    )
    m = UsdShade.Material.Get(st, "/World/Looks/FreshWater")
    q = UsdShade.Shader.Define(st, m.GetPath().AppendChild("Water"))
    q.CreateImplementationSourceAttr(UsdShade.Tokens.sourceAsset)
    q.SetSourceAsset(Sdf.AssetPath("OmniSurfacePresets.mdl"), "mdl")
    q.SetSourceAssetSubIdentifier("OmniSurface_ClearWater", "mdl")
    out = q.CreateOutput("out", Sdf.ValueTypeNames.Token)
    m.CreateSurfaceOutput("mdl").ConnectToSource(out)
    m.CreateVolumeOutput("mdl").ConnectToSource(out)
    for prim in (particles.GetPrim(), fluid.GetPrim()):
        UsdShade.MaterialBindingAPI.Apply(prim).Bind(m)
    # Draw only the generated isosurface, never the underlying sample spheres.
    fluid.CreateVisibilityAttr("invisible")
    return fluid


def particle_positions(geom):
    from pxr import PhysxSchema

    points = PhysxSchema.PhysxParticleSetAPI(geom.GetPrim()).GetSimulationPointsAttr().Get()
    if points is None or not len(points):
        points = geom.GetPointsAttr().Get()
    return np.asarray(points, float)
