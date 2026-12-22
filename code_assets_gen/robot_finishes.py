"""Bake a render-only layer over the original robot CAD imports.

The source files, material IDs, points and triangle indices are left intact. Finish
choices and local UV scales are visual estimates. The assembly and physics continue
to come from the original USD and robot.usda. Rebuild after surface_details and finishes.
"""

from dataclasses import dataclass

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt
import trimesh

from code_assets_gen.normals import smooth_normals
from env.paths import ASSETS


SOURCES = {"x5": "x5.usdc", "piper": "piper.usdc", "franka_panda": "panda.usdc"}


@dataclass(frozen=True)
class Coat:
    tint: tuple[float, float, float]
    metal: float
    stock: str
    repeat_mm: int
    gloss_offset: float = 0.


# Linear reflectance. Charcoal extrusions, pearl-coated shrouds, and finger
# pads have different highlights even when two parts share a similar value.
PEARL = Coat((.704, .706, .669), .035, "appliance_paint", 245, .044)
PEWTER = Coat((.455, .483, .505), .58, "satin_metal", 160, .03)
CHARCOAL = Coat((.054, .059, .065), .24, "charcoal_powder_coat", 160, .04)
ELASTOMER = Coat((.022, .025, .027), 0, "black_rubber", 120)
PANDA = Coat((.739, .757, .745), .018, "appliance_paint", 305, .052)


def coating(robot, material):
    """Use the original separation between castings, trims, pads, markings and LEDs."""
    key = material.GetPrim().GetName()
    if robot == "x5":
        return PEARL if key == "material_x5_white" else CHARCOAL
    shader = material.ComputeSurfaceSource()[0]
    rgb = np.asarray(shader.GetInput("diffuseColor").Get())
    if robot == "franka_panda":
        if np.ptp(rgb) > .1:
            return None
        finger = "finger/" in str(material.GetPath())
        return PANDA if rgb.mean() > .75 else (ELASTOMER if finger else CHARCOAL)
    # Piper uses individual painted marks and text meshes on two connecting arms.
    if np.ptp(rgb) > .02 or rgb.mean() > .65:
        return None
    if rgb.mean() > .32:
        return PEWTER
    return ELASTOMER if rgb.mean() < .01 else CHARCOAL


def map_uv(mesh, repeat, *, smooth=False):
    """Project at a constant pitch in the local CAD frame. UVs move with the link."""
    points = np.asarray(mesh.GetPointsAttr().Get()).astype("float64")
    counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get())
    if np.any(counts != 3):
        raise ValueError(f"Expected triangulated import at {mesh.GetPath()}")
    faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
    tri = points[faces]
    normal = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    axes = np.array([[1, 2], [0, 2], [0, 1]])[np.abs(normal).argmax(axis=1)]
    uv = np.take_along_axis(tri, axes[:, None, :], axis=2).reshape(-1, 2) * (1000/repeat)
    st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                UsdGeom.Tokens.faceVarying)
    st.Set(Vt.Vec2fArray.FromNumpy(uv.astype("float32")))
    if smooth:
        # The X5 STL import has unshared vertices. Weld only for adjacency in the
        # normal estimator. Every corner still indexes the untouched source mesh.
        shape = trimesh.Trimesh(points*1000, faces, process=False)
        shape.merge_vertices(digits_vertex=5)
        keep = (shape.area_faces > 1e-7) & (shape.face_angles.min(axis=1) > 1e-6)
        shape.update_faces(keep)
        joined = smooth_normals(shape, str(mesh.GetPath()), 27)
        if joined is not None:
            # Use the geometric face direction on very thin triangles in the STL.
            lengths = np.linalg.norm(normal, axis=1)
            normal[lengths == 0] = (0., 0., 1.)
            normals = np.repeat((normal / np.linalg.norm(normal, axis=1, keepdims=True))[:, None, :],
                                3, axis=1).astype("float32")
            normals[keep] = joined.reshape(-1, 3, 3)
            mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals.reshape(-1, 3)))
            mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)


def paint(mat, coat):
    """Bind appearance only, without bringing a library contact material into the articulation."""
    root = mat.GetPrim()
    stage = root.GetStage()
    types = Sdf.ValueTypeNames

    def node(name, kind):
        shader = UsdShade.Shader.Define(stage, mat.GetPath().AppendChild(name))
        shader.CreateIdAttr(kind)
        return shader

    uv = node("FinishUV", "UsdPrimvarReader_float2")
    uv.CreateInput("varname", types.Token).Set("st")
    st = uv.CreateOutput("result", types.Float2)

    def texture(name, gain, bias=0.):
        tex = node("Finish_" + name, "UsdUVTexture")
        tex.CreateInput("st", types.Float2).ConnectToSource(st)
        asset = f"../../material/{coat.stock}/{name}.png"
        tex.CreateInput("file", types.Asset).Set(Sdf.AssetPath(asset))
        tex.CreateInput("sourceColorSpace", types.Token).Set("sRGB" if name == "basecolor" else "raw")
        for axis in "ST":
            tex.CreateInput("wrap" + axis, types.Token).Set("repeat")
        tex.CreateInput("scale", types.Float4).Set(Gf.Vec4f(*gain, 1.))
        tex.CreateInput("bias", types.Float4).Set(Gf.Vec4f(bias, bias, bias, 0.))
        if name == "roughness":
            return tex.CreateOutput("r", types.Float)
        return tex.CreateOutput("rgb", types.Float3)

    surface = node("Coating", "UsdPreviewSurface")
    color = surface.CreateInput("diffuseColor", types.Color3f)
    if coat.stock == "appliance_paint":
        color.ConnectToSource(texture("basecolor", coat.tint))
    else:
        color.Set(Gf.Vec3f(*coat.tint))
    surface.CreateInput("metallic", types.Float).Set(coat.metal)
    rough = texture("roughness", (1., 1., 1.), coat.gloss_offset)
    surface.CreateInput("roughness", types.Float).ConnectToSource(rough)
    surface.CreateInput("normal", types.Normal3f).ConnectToSource(texture("normal_gl", (2., 2., 2.), -1.))
    for attr in root.GetAttributes():
        if attr.GetName().startswith("outputs:mdl:"):
            attr.SetConnections([])
    mat.CreateSurfaceOutput().ConnectToSource(surface.CreateOutput("surface", types.Token))


def build(robot):
    directory = ASSETS / "robot" / robot
    source = SOURCES[robot]
    base = Sdf.Layer.FindOrOpen(str(directory / source))
    layer = Sdf.Layer.CreateAnonymous()
    stage = Usd.Stage.Open(base, layer)
    stage.SetEditTarget(layer)
    layer.defaultPrim = stage.GetDefaultPrim().GetName()
    layer.documentation = "Surface finish estimates for the visual CAD. See code_assets_gen/robot_finishes.py."
    finished = {}
    meshes = [p for p in stage.Traverse() if p.IsA(UsdGeom.Mesh) and "/visuals/" in str(p.GetPath())]
    for prim in meshes:
        assert not prim.HasAPI(UsdPhysics.CollisionAPI)
        mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
        if not mat:
            continue
        coat = finished.get(mat.GetPath()) or coating(robot, mat)
        if coat is None:
            continue
        map_uv(UsdGeom.Mesh(prim), coat.repeat_mm, smooth=robot == "x5")
        if mat.GetPath() not in finished:
            paint(mat, coat)
            finished[mat.GetPath()] = coat
    if not finished:
        raise ValueError(f"No visual materials found on {robot}")
    layer.Export(str(directory / "finishes.usdc"))
    # Edit only the visual reference list. Keep the robot's assembly notes and joint overrides.
    root = directory / "robot.usda"
    text = root.read_text(encoding="utf-8")
    before = f"prepend references = @./{source}@"
    after = f"prepend references = [@./finishes.usdc@, @./{source}@]"
    if after not in text:
        if text.count(before) != 1:
            raise ValueError(f"Check the reference to {source} in {root}")
        text = text.replace(before, after)
        root.write_text(text, encoding="utf-8")
    print(f"{robot}: {len(finished)} finishes", flush=True)


if __name__ == "__main__":
    for robot in SOURCES:
        build(robot)
