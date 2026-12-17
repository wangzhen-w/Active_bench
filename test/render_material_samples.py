"""Inspect the installed material networks on curved and flat samples under clean benchmark lighting."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from env.environment import Environment
from env.paths import ASSETS
from env.simulation.runtime import application
from test.render_scene_views import look_at
from test.render_task_views import save


def sample_model(folder):
    from manifold3d import Manifold
    from pxr import UsdGeom, Vt

    from code_assets_gen.objects.craft import lathe
    from code_assets_gen.objects.model import box, plate, union
    from code_assets_gen.scene_models import StaticModel

    # One reusable studio fixture. Measurements in mm. A turned collar supports
    # a 92 mm sphere next to the flat coupon. A 50 mm ruler gives the image scale.
    model = StaticModel(folder, "coupons", "Coupons",
                        dict(Surface="white_oak", Stand="satin_steel", Dark="charcoal_powder_coat",
                             Print="ivory_paint", Backing="gray_rubber"),
                        "Flat and curved appearance samples for inspection. No interaction or scoring.")
    model.part("Board", plate(20, 0, 3.5, 236, 322, 7, 13, 2), "Dark")
    # A flush black/white reference under the plate makes transparency visible.
    inset = plate(20, 0, 7.75, 224, 310, 1.5, 10, .35)
    window = box(5, -56, 8, 80, 80, 1)
    model.part("Inset", inset - box(5, -56, 8.5, 80, 80, 2), "Backing")
    stripes = union(box(5, -88+i*16, 8, 80, 7, 1) for i in range(5))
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


def render(folder, names, fixture):
    import omni.usd
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade

    from code_assets_gen.scene_materials import SURFACES

    if not names:
        names = list(SURFACES)
    unknown = set(names) - SURFACES.keys()
    if unknown:
        raise ValueError(f"Unknown materials: {sorted(unknown)}")
    ctx = omni.usd.get_context()
    ctx.new_stage()
    env = Environment()
    stage = env.compose(ctx.get_stage())
    board = UsdGeom.Xform.Define(stage, "/World/Coupons")
    board.GetPrim().GetReferences().AddReference(str(fixture))
    board.AddTranslateOp().Set(Gf.Vec3d(0., 0., .765))
    bindings = [UsdShade.MaterialBindingAPI(board.GetPrim().GetChild(part)) for part in ("Coupon", "Sphere")]
    pose = look_at((-.118, .0, .902), (0., .0, .795))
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
        folder.mkdir(exist_ok=True, parents=True)
        samples = {}
        for i, name in enumerate(names):
            asset = ASSETS / "material" / name / "material.usda"
            surface = UsdShade.Material.Define(stage, "/World/Coupons/Looks/" + name)
            surface.GetPrim().GetReferences().AddReference(Sdf.Reference(str(asset)))
            for binding in bindings:
                binding.Bind(surface)
            if not surface.ComputeSurfaceSource("mdl")[0]:
                raise ValueError(f"Missing MDL for {asset}")
            material = surface.GetPrim()
            physics = UsdPhysics.MaterialAPI(material)
            textures = {Path(attr.Get().resolvedPath).name for p in Usd.PrimRange(material)
                        for attr in p.GetAuthoredAttributes() if attr.GetTypeName() == Sdf.ValueTypeNames.Asset
                        and attr.Get().path.lower().endswith((".jpg", ".png", ".tiff", ".exr", ".jpeg"))}
            samples[name] = dict(static=round(physics.GetStaticFrictionAttr().Get(), 4),
                                 dynamic=round(physics.GetDynamicFrictionAttr().Get(), 4),
                                 restitution=round(physics.GetRestitutionAttr().Get(), 4),
                                 density=physics.GetDensityAttr().Get(), maps=sorted(textures))
            for _ in range(50 if i == 0 else 24):
                sim.render()
            save(folder, name, sensor.get_rgb())
            print(f"Rendered material {i+1}/{len(names)} {name}", flush=True)
        record = dict(scene=stage.GetDefaultPrim().GetCustomDataByKey("activeBench:environment"),
                      world_from_lens_usd=pose.tolist(), intrinsics=sensor.get_intrinsics_matrix().tolist(),
                      samples=samples)
        (folder / "samples.json").write_text(json.dumps(record, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    finally:
        sim.stop()
        env.cameras.close_sensors([sensor])
        ctx.close_stage()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu), TemporaryDirectory() as scratch:
        render(args.folder, args.names, sample_model(scratch))
