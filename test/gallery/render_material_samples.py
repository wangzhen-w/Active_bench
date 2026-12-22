"""Inspect the installed material networks on curved and flat samples under clean benchmark lighting."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from env.environment import Environment
from env.paths import ASSETS
from env.simulation.runtime import application
from test.gallery.render_scene_views import look_at
from test.gallery.render_task_views import save


def sample_model(folder):
    from manifold3d import Manifold
    from pxr import UsdGeom, UsdShade, Vt

    from code_assets_gen.objects.craft import lathe
    from code_assets_gen.objects.model import box, plate, union
    from code_assets_gen.scene_models import StaticModel

    # One reusable studio fixture. Measurements in mm. A turned collar supports
    # a 92 mm sphere next to the flat coupon. A 50 mm ruler gives the image scale.
    model = StaticModel(folder, "coupons", "Coupons",
                        dict(Stand="satin_steel", Dark="charcoal_powder_coat",
                             Print="ivory_paint", Backing="gray_rubber"),
                        "Flat and curved appearance samples for inspection. No interaction or scoring.")
    # The reusable fixture must not introduce shader inputs from a default finish.
    model.materials["Surface"] = UsdShade.Material.Define(model.geom, "/Coupons/Looks/Surface")
    # The rim supports the coupon. Leave 4.5 mm of air above the stripe target
    # so the exit face of a glass sample never coincides with the printed surface.
    pocket = box(5, -56, 9, 120, 120, 11)
    model.part("Board", plate(20, 0, 3.5, 236, 322, 7, 13, 2) - pocket, "Dark")
    inset = plate(20, 0, 7.75, 224, 310, 1.5, 10, .35)
    model.part("Inset", inset - pocket, "Backing")
    window = box(5, -56, 3.75, 120, 120, .5)
    stripes = union(box(5, -88+i*16, 3.75, 80, 7, .5) for i in range(5))
    model.part("Black", window - stripes, "Dark")
    model.part("White", stripes, "Print")
    model.part("Coupon", plate(5, -56, 17.5, 144, 136, 18, 12, 3), "Surface", tile_mm=400)
    centre = np.array((4., 74., 19.5 + np.sqrt(46**2 - 22**2)))
    ring = lathe([(19, 8.5), (33, 8.5), (35, 10.5), (35, 14), (28, 14),
                  (26, 19.5), (22, 19.5), (19, 17)], 96).translate((4, 74, 0))
    model.part("Ring", ring, "Stand")
    model.part("Sphere", Manifold.sphere(46, circular_segments=128).translate(centre), "Surface")
    sphere = UsdGeom.Mesh.Get(model.geom, "/Coupons/Sphere")
    directions = np.array(sphere.GetPointsAttr().Get()) * 1000 - centre
    directions /= np.linalg.norm(directions, axis=1, keepdims=True)
    sphere.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(directions.astype("f")))
    sphere.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
    # Project geodesic distance to a chart centred on the visible part of the sphere.
    # This keeps the front continuous and puts the seam under the far side.
    axis = np.array([-.8, 0., .6])
    theta = np.arccos(np.clip(directions @ axis, -1., 1.))
    coords = directions @ np.array([[.6, 0.], [0., 1.], [.8, 0.]])
    st = .5 + .115 * coords * (theta / np.maximum(np.sin(theta), 1e-8))[:, None]
    corners = st[np.array(sphere.GetFaceVertexIndicesAttr().Get())]
    UsdGeom.PrimvarsAPI(sphere).GetPrimvar("st").Set(Vt.Vec2fArray.FromNumpy(corners.astype("f")))
    marks = [box(-79, 47+i*5, 8.6, 8 if i % 2 == 0 else 4, .9, .2) for i in range(11)]
    model.part("Scale", union(marks), "Print")
    model.save()
    return model.path


def material_record(material):
    """Read the composed physics values and image inputs used in the gallery."""
    from pxr import Sdf, Usd, UsdPhysics

    physics = UsdPhysics.MaterialAPI(material)
    textures = set()
    for prim in Usd.PrimRange(material):
        for attr in prim.GetAuthoredAttributes():
            if attr.GetTypeName() != Sdf.ValueTypeNames.Asset:
                continue
            source = attr.Get()
            if not source or not source.resolvedPath:
                raise ValueError(f"Unresolved material input {attr.GetPath()}")
            path = Path(source.resolvedPath)
            if path.suffix.lower() in (".jpg", ".png", ".tiff", ".exr", ".jpeg", ".hdr"):
                textures.add(path.name)
    return dict(static=round(physics.GetStaticFrictionAttr().Get(), 4),
                dynamic=round(physics.GetDynamicFrictionAttr().Get(), 4),
                restitution=round(physics.GetRestitutionAttr().Get(), 4),
                density=physics.GetDensityAttr().Get(), maps=sorted(textures))


def install_sample(stage, name, fixture):
    """Resolve both surfaces before the renderer sees the fixture."""
    from pxr import Gf, Sdf, UsdGeom, UsdShade

    asset = ASSETS / "material" / name / "material.usda"
    board = UsdGeom.Xform.Define(stage, "/World/Coupons/" + name)
    root = board.GetPrim()
    root.GetReferences().AddReference(str(fixture))
    board.AddTranslateOp().Set(Gf.Vec3d(0., 0., .765))
    if name in ("clear_glass", "thin_window_glass"):
        # As on the room windows, let direct illumination reach the surface behind the pane.
        coupon = root.GetChild("Coupon")
        coupon.CreateAttribute("primvars:doNotCastShadows", Sdf.ValueTypeNames.Bool, custom=False).Set(True)
    surface = UsdShade.Material(root.GetChild("Looks").GetChild("Surface"))
    material = surface.GetPrim()
    material.GetReferences().AddReference(str(asset))
    for context in ("mdl", ""):
        shader = surface.ComputeSurfaceSource(context)[0]
        if not shader or {s.layer.realPath for s in shader.GetPrim().GetPrimStack()} != {str(asset)}:
            raise ValueError(f"Unexpected shader source for {surface.GetPath()} in {asset}")
    for part in ("Coupon", "Sphere"):
        binding = UsdShade.MaterialBindingAPI(root.GetChild(part))
        if binding.ComputeBoundMaterial()[0].GetPath() != surface.GetPath():
            raise ValueError(f"Incorrect sample binding on {root.GetPath()}/{part}")
    return board, material_record(material)


def photograph(folder, name, fixture, pose):
    """Use a fresh scene so RTX never accumulates lighting from the previous surface."""
    import omni.usd
    from pxr import Gf, Usd, UsdGeom

    ctx = omni.usd.get_context()
    ctx.new_stage()
    env = Environment()
    stage = env.compose(ctx.get_stage())
    _, parameters = install_sample(stage, name, fixture)
    lens = env.cameras.get_camera(stage, "cam_head")
    camera = UsdGeom.Xformable(lens.GetPrim())
    env.configure_runtime()
    sim = env.create_simulation()
    sim.initialize()
    sensor = env.create_sensor("cam_head")
    try:
        sensor.initialize()
        sensor.pause()
        with Usd.EditContext(stage, stage.GetSessionLayer()):
            camera.MakeMatrixXform().Set(Gf.Matrix4d(pose.T.tolist()))
            camera.SetResetXformStack(True)
        np.testing.assert_allclose(np.asarray(camera.ComputeLocalToWorldTransform(0)).T, pose, atol=1e-6)
        for _ in range(60):
            sim.render()
        save(folder, name, sensor.get_rgb())
        view = dict(scene=stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment"),
                    world_from_lens_usd=pose.tolist(), intrinsics=sensor.get_intrinsics_matrix().tolist())
        return view, parameters
    finally:
        sim.stop()
        env.cameras.close_sensors([sensor])
        ctx.close_stage()


def render(folder, names, fixture):
    from code_assets_gen.scene_materials import SURFACES

    names = names or list(SURFACES)
    unknown = set(names) - SURFACES.keys()
    if unknown:
        raise ValueError(f"Unknown materials: {sorted(unknown)}")
    if len(set(names)) != len(names):
        raise ValueError("Specify each material only once")
    pose = look_at((-.118, .0, .902), (0., .0, .795))
    folder.mkdir(exist_ok=True, parents=True)
    reference, samples = None, {}
    for i, name in enumerate(names, start=1):
        view, samples[name] = photograph(folder, name, fixture, pose)
        if reference is None:
            reference = view
        if view != reference:
            raise ValueError(f"Sampling conditions changed while capturing {name}")
        print(f"Rendered material {i}/{len(names)} {name}", flush=True)
    record = dict(reference, samples=samples)
    (folder / "samples.json").write_text(json.dumps(record, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu), TemporaryDirectory() as scratch:
        render(args.folder, args.names, sample_model(scratch))
