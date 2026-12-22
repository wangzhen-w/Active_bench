"""Fixed, in-world print and instrument displays. No episode inputs."""

from pathlib import Path

from pxr import Gf, Sdf, UsdShade


def bind(material, image, luminous):
    """Bind only the artwork. The supporting panel supplies its own thickness and contact."""
    prim = material.GetPrim()
    stage = prim.GetStage()
    folder = Path(stage.GetRootLayer().realPath).parent / "print"
    folder.mkdir(exist_ok=True)
    filename = f"{prim.GetName()}.png"
    image.save(folder / filename)
    prim.GetAttribute("outputs:mdl:surface").SetConnections([])
    shader = material.ComputeSurfaceSource()[0]
    types = Sdf.ValueTypeNames
    uv = UsdShade.Shader.Define(stage, prim.GetPath().AppendChild("PrintUV"))
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname", types.Token).Set("st")
    tex = UsdShade.Shader.Define(stage, prim.GetPath().AppendChild("Artwork"))
    tex.CreateIdAttr("UsdUVTexture")
    tex.CreateInput("st", types.Float2).ConnectToSource(uv.CreateOutput("result", types.Float2))
    tex.CreateInput("file", types.Asset).Set(Sdf.AssetPath("./print/" + filename))
    tex.CreateInput("sourceColorSpace", types.Token).Set("sRGB")
    for axis in "ST":
        tex.CreateInput("wrap" + axis, types.Token).Set("clamp")
    if luminous:
        shader.GetInput("diffuseColor").Set(Gf.Vec3f(.012, .016, .022))
        shader.GetInput("roughness").DisconnectSource()
        shader.GetInput("roughness").Set(.23)
        shader.GetInput("normal").DisconnectSource()
        tex.CreateInput("scale", types.Float4).Set(Gf.Vec4f(.28, .28, .28, 1))
    channel = "emissiveColor" if luminous else "diffuseColor"
    shader.CreateInput(channel, types.Color3f).ConnectToSource(tex.CreateOutput("rgb", types.Float3))
