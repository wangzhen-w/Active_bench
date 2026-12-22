"""Assign shell, bezel and optical finishes to existing camera faces, in their CAD frames.

The glass locations and stereo baselines use the archived Xacros and STL/DAE geometry
in each source/ directory. Pigments, aperture artwork and gloss are visual estimates.
No mesh, occluder, physics material or change to the imaging model is required.
"""


import numpy as np
from PIL import Image, ImageDraw
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, Vt

from env.paths import ASSETS


# (Width, height, front recess, window centres in CAD X), all in mm.
PANELS = {
    "d405": (42, 42, .07, (-9, 9)),
    "d435": (90, 25, .805, (-32.5, 17.5, 32.5)),
    "d455": (124, 29, .805, (-47.5, -11.5, 47.5)),
}


def windows(model, folder):
    """Draw the lens barrels visible under the cover glass of the single-piece CAD models."""
    w, h, _, centers = PANELS[model]
    px = 12
    plate = Image.new("RGB", (px*w, px*h), "#202328")
    d = ImageDraw.Draw(plate)

    def circle(x, y, r, colour):
        d.ellipse(((x-r+w/2)*px, (h/2-y-r)*px, (x+r+w/2)*px, (h/2-y+r)*px), colour)

    for x in centers:
        for r, colour in ((6.75, "#141719"), (6.42, "#4c5051"), (6.15, "#15191d"),
                          (5.64, "#242b31"), (5.31, "#101418"), (4.46, "#323940"),
                          (4.25, "#121923"), (3.60, "#223038"), (2.96, "#0c141c"),
                          (2.19, "#070a10")):
            circle(x, 0, r, colour)
        circle(x-1.35, 1.7, .63, "#4c646c")
        circle(x+.98, -.84, .36, "#2a3758")
    if model == "d405":
        for x in (-9, 9):
            circle(x, 11.4, 1.1, "#32363b")
            circle(x, 11.4, .65, "#63645d")
        circle(-15.5, -13.6, .63, "#779783")
    else:
        circle(0, 0, 3.96, "#15191b")
        circle(0, 0, 2.62, "#282433")
        circle(0, 0, 1.65, "#0a101a")
    plate.save(folder / "windows.png")


def coating(stage, name, colour, roughness, metal, *, image=False):
    mat = UsdShade.Material.Define(stage, "/Body/Looks/" + name)
    surface = UsdShade.Shader.Define(stage, mat.GetPath().AppendChild("Surface"))
    types = Sdf.ValueTypeNames
    surface.CreateIdAttr("UsdPreviewSurface")
    surface.CreateInput("roughness", types.Float).Set(roughness)
    surface.CreateInput("metallic", types.Float).Set(metal)
    tint = surface.CreateInput("diffuseColor", types.Color3f)
    tint.Set(Gf.Vec3f(*colour))
    if image:
        uv = UsdShade.Shader.Define(stage, mat.GetPath().AppendChild("UV"))
        uv.CreateIdAttr("UsdPrimvarReader_float2")
        uv.CreateInput("varname", types.Token).Set("st")
        tex = UsdShade.Shader.Define(stage, mat.GetPath().AppendChild("Barrels"))
        tex.CreateIdAttr("UsdUVTexture")
        tex.CreateInput("file", types.Asset).Set(Sdf.AssetPath("./windows.png"))
        tex.CreateInput("st", types.Float2).ConnectToSource(uv.CreateOutput("result", types.Float2))
        tex.CreateInput("sourceColorSpace", types.Token).Set("sRGB")
        tint.ConnectToSource(tex.CreateOutput("rgb", types.Float3))
    mat.CreateSurfaceOutput().ConnectToSource(surface.CreateOutput("surface", types.Token))
    return mat


def partition(mesh, model):
    points = 1000*np.asarray(mesh.GetPointsAttr().Get())
    triangles = points[np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)]
    name = mesh.GetPrim().GetName()
    finish = np.full(len(triangles), "Shell", dtype="U8")
    if model == "gemini_345lg":
        # The Orbbec CAD includes the objective barrels and three separate optics.
        if name in ("LeftIR", "RightIR", "ColorLens"):
            finish[:] = "Bezel"
            finish[triangles[:, :, 0].mean(axis=1) > .1] = "Glass"
        elif name == "Housing":
            x = triangles[:, :, 0].mean(axis=1)
            finish[x > -8] = "Bezel"
            finish[np.all(abs(triangles[:, :, 0]-1.955) < .025, axis=1)] = "Glass"
        else:
            finish[:] = "Bezel"
    elif name in ("Housing", "Part_ID77"):
        w, h, recess, _ = PANELS[model]
        z = triangles[:, :, 2]
        cover = np.all(np.abs(z+recess) < .024, axis=1)
        if not np.any(cover):
            raise ValueError(f"Missing glass face on {mesh.GetPath()}")
        finish[z.mean(axis=1) < (-9.3 if model == "d405" else -22)] = "Bezel"
        finish[cover] = "Glass"
        xy = triangles[:, :, :2].reshape(-1, 2)
        uv = .5 + xy/np.array([w, h], "float32")
        st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                    UsdGeom.Tokens.faceVarying)
        st.Set(Vt.Vec2fArray.FromNumpy(uv))
    else:
        finish[:] = "Bezel"
    return finish


def build(model):
    folder = ASSETS / "camera" / model
    text = folder / f"{model}.usda"
    runtime = text.with_suffix(".usdc")
    include = "    subLayers = [@./finishes.usdc@]\n"
    contents = text.read_text(encoding="utf-8")
    base = Sdf.Layer.CreateAnonymous("housing.usda")
    base.ImportFromString(contents.replace(include, ""))
    layer = Sdf.Layer.CreateAnonymous()
    stage = Usd.Stage.Open(base, layer)
    stage.SetEditTarget(layer)
    layer.documentation = ("Visual face subsets for the original camera housing. "
                           "Estimated colours and coatings. See code_assets_gen/camera_finishes.py.")
    if model in PANELS:
        windows(model, folder)
    materials = {
        "Shell": coating(stage, "Shell", (.45, .49, .51), .31, .69),
        "Glass": coating(stage, "Glass", (.012, .019, .026), .147, .13, image=model in PANELS),
        "Bezel": coating(stage, "Bezel", (.027, .031, .033), .423, .15),
    }
    meshes = [UsdGeom.Mesh(p) for p in stage.Traverse() if p.IsA(UsdGeom.Mesh)]
    for mesh in meshes:
        groups = partition(mesh, model)
        for key in np.unique(groups):
            ids = Vt.IntArray.FromNumpy(np.flatnonzero(groups == key).astype("int32"))
            subset = UsdGeom.Subset.CreateGeomSubset(mesh, str(key), "face", ids,
                                                    "materialBind", "partition")
            UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(materials[key])
    layer.Export(str(folder / "finishes.usdc"))
    if include not in contents:
        head = '    defaultPrim = "Body"\n'
        if contents.count(head) != 1:
            raise ValueError(f"Expected the camera housing at /Body in {text}")
        text.write_text(contents.replace(head, head+include), encoding="utf-8")
    Sdf.Layer.FindOrOpen(str(text)).Export(str(runtime))
    print(f"{model}: applied surface subsets to {len(meshes)} original meshes", flush=True)


if __name__ == "__main__":
    for camera in (*PANELS, "gemini_345lg"):
        build(camera)
