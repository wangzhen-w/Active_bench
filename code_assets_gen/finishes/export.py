"""Write identical image inputs for RTX OmniPBR and the universal USD Preview Surface."""

from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

from code_assets_gen.scene_materials import SURFACES, author_surface
from env.paths import ASSETS

from .maps import Maps


def export(name: str, maps: Maps, description: str, *, repeat=1., metal=0.):
    folder = ASSETS / "material" / name
    folder.mkdir(parents=True, exist_ok=True)
    maps.save(folder)
    path = folder / "material.usda"
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, "Z")
    stage.GetRootLayer().documentation = description
    material = UsdShade.Material.Define(stage, "/Material")
    stage.SetDefaultPrim(material.GetPrim())
    types = Sdf.ValueTypeNames
    surface = UsdShade.Shader.Define(stage, "/Material/Surface")
    surface.CreateIdAttr("UsdPreviewSurface")
    material.CreateSurfaceOutput().ConnectToSource(surface.CreateOutput("surface", types.Token))
    surface.CreateInput("metallic", types.Float).Set(metal)
    roughness = round(float(maps.roughness.mean()), 5)
    surface.CreateInput("roughness", types.Float).Set(roughness)
    uv = UsdShade.Shader.Define(stage, "/Material/UV")
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname", types.Token).Set("st")
    tiling = UsdShade.Shader.Define(stage, "/Material/Tiling")
    tiling.CreateIdAttr("UsdTransform2d")
    tiling.CreateInput("in", types.Float2).ConnectToSource(uv.CreateOutput("result", types.Float2))
    tiling.CreateInput("scale", types.Float2).Set(Gf.Vec2f(repeat))
    st = tiling.CreateOutput("result", types.Float2)
    for channel, file, dtype in (("diffuseColor", "basecolor", types.Color3f),
                                 ("normal", "normal_gl", types.Normal3f),
                                 ("roughness", "roughness", types.Float)):
        tex = UsdShade.Shader.Define(stage, "/Material/" + channel)
        tex.CreateIdAttr("UsdUVTexture")
        tex.CreateInput("file", types.Asset).Set(Sdf.AssetPath(f"./{file}.png"))
        tex.CreateInput("sourceColorSpace", types.Token).Set("sRGB" if channel == "diffuseColor" else "raw")
        tex.CreateInput("st", types.Float2).ConnectToSource(st)
        for axis in "ST":
            tex.CreateInput("wrap" + axis, types.Token).Set("repeat")
        if channel == "normal":
            tex.CreateInput("scale", types.Float4).Set(Gf.Vec4f(2, 2, 2, 1))
            tex.CreateInput("bias", types.Float4).Set(Gf.Vec4f(-1, -1, -1, 0))
        output = ("r", types.Float) if dtype == types.Float else ("rgb", types.Float3)
        surface.CreateInput(channel, dtype).ConnectToSource(tex.CreateOutput(*output))

    mdl = UsdShade.Shader.Define(stage, "/Material/MDL")
    mdl.SetSourceAsset(Sdf.AssetPath(f"./{name}.mdl"), "mdl")
    mdl.SetSourceAssetSubIdentifier(name, "mdl")
    material.CreateSurfaceOutput("mdl").ConnectToSource(mdl.CreateOutput("out", types.Token))
    (folder / f"{name}.mdl").write_text(f"""mdl 1.4;

import ::OmniPBR::OmniPBR;
import ::tex::*;

export material {name}(*) = ::OmniPBR::OmniPBR(
    diffuse_color_constant: color(1.0),
    diffuse_texture: texture_2d("./basecolor.png", ::tex::gamma_srgb),
    metallic_constant: {float(metal)},
    reflection_roughness_constant: {roughness},
    reflection_roughness_texture_influence: 1.0,
    reflectionroughness_texture: texture_2d("./roughness.png", ::tex::gamma_linear),
    normalmap_texture: texture_2d("./normal_gl.png", ::tex::gamma_linear),
    texture_scale: float2({float(repeat)}, {float(repeat)}),
    flip_tangent_v: false,
    bump_factor: 1.0
);
""", encoding="utf-8")
    stage.GetRootLayer().Save()
    author_surface(path, SURFACES[name])
    print(f"{name}: {maps.roughness.shape[0]} px, roughness {roughness}", flush=True)
