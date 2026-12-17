"""Fine-scale relief for uniform pigments. Run with scripts/usd_python.sh -m code_assets_gen.surface_details."""

from dataclasses import dataclass
from zlib import crc32

import numpy as np
from PIL import Image
from pxr import Gf, Sdf, Usd, UsdShade
from scipy.ndimage import gaussian_filter

from env.paths import ASSETS


@dataclass(frozen=True)
class Finish:
    pattern: str
    repeat_mm: int  # At the furniture convention of 1 UV unit per metre.
    rms_um: float   # Nominal surface variation. This never displaces collision meshes.
    variation: float  # Standard deviation of roughness around the authored finish.


# The reference height and spatial frequency are appearance estimates, independent
# of density and contact friction. Pigment stays a parameter so the room can tint it.
BRUSH = Finish("satin", 160, 4, .021)
PAINT = Finish("roller", 320, 16, .026)
COAT = Finish("powder", 160, 12, .032)
RUBBER = Finish("mould", 120, 10, .027)
PLASTIC = Finish("mould", 120, 5, .019)
ENAMEL = Finish("enamel", 200, 7, .022)
FINISHES = {
    "brown_webbing": Finish("woven", 160, 96, .042),
    "satin_steel": BRUSH, "satin_metal": BRUSH, "bronze_gray_metal": BRUSH, "dark_steel": BRUSH,
    "charcoal_powder_coat": COAT, "charcoal_metal": COAT, "gray_green_metal": COAT, "warm_gray_metal": COAT,
    "black_rubber": RUBBER, "charcoal_rubber": RUBBER, "gray_rubber": RUBBER,
    "graphite_plastic": PLASTIC, "warm_white_plastic": PLASTIC,
    "beige_enamel": ENAMEL, "cream_enamel": ENAMEL,
    "deep_sage_paint": PAINT, "ivory_paint": PAINT, "pale_sage_paint": PAINT, "sage_paint": PAINT,
}


def normalized(a):
    return (a - np.mean(a)) / np.std(a)


def maps(name, spec, roughness):
    size = 512
    rng = np.random.default_rng(crc32(name.encode()))

    def noise(sigma):
        return normalized(gaussian_filter(rng.standard_normal((size, size)), sigma, mode="wrap"))

    fine = noise(.78)
    if spec.pattern == "satin":
        # Long broken machining strokes with a few broader polishing passes.
        relief = .85 * noise((.64, 22)) + .30 * noise((2.5, 46)) + .08 * fine
    elif spec.pattern == "woven":
        # Warp and weft have alternating take-up at each crossing.
        y, x = (np.mgrid[:size, :size] + .5) / size
        warp = np.cos(64 * np.pi * x)
        weft = np.cos(48 * np.pi * y)
        lift = warp * weft
        relief = np.maximum(warp**2 + .68 * lift, weft**2 - .68 * lift)
        relief += .08 * fine + .07 * noise((5, .7))
    elif spec.pattern == "roller":
        relief = .40 * fine + .64 * noise(2.3) + .3 * noise(10.)
    elif spec.pattern == "powder":
        relief = .65 * fine + .72 * noise(1.9) + .16 * noise(5.)
    elif spec.pattern == "mould":
        relief = .87 * fine + .21 * noise(5.) + .11 * noise(18.)
    elif spec.pattern == "enamel":
        relief = .07 * fine + .76 * noise(3.) + .40 * noise(8.)
    else:
        raise ValueError(spec.pattern)

    height = normalized(relief) * spec.rms_um
    pitch_um = spec.repeat_mm * 1000 / size
    # Central differences in the UV frame. Image rows go down, V increases up.
    du = np.roll(height, 1, 1) - np.roll(height, -1, 1)
    dv = np.roll(height, -1, 0) - np.roll(height, 1, 0)
    normal = np.stack((du, dv, np.full_like(du, 2*pitch_um)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    gloss = roughness + spec.variation * normalized(.88*relief + .22*noise(9.) + .12*fine)
    images = {"normal_gl": normal * .5 + .5, "roughness": gloss}
    if spec.pattern == "woven":
        # Attenuate light only between the threads, independent of the room lighting.
        images["occlusion"] = np.clip(.96 + .15*height/spec.rms_um, .48, 1.)
    return images


def preview(stage, surface, tile, woven):
    types = Sdf.ValueTypeNames
    uv = UsdShade.Shader.Define(stage, "/Material/UV")
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname", types.Token).Set("st")
    scale = UsdShade.Shader.Define(stage, "/Material/Tiling")
    scale.CreateIdAttr("UsdTransform2d")
    scale.CreateInput("in", types.Float2).ConnectToSource(uv.CreateOutput("result", types.Float2))
    scale.CreateInput("scale", types.Float2).Set(Gf.Vec2f(tile))
    st = scale.CreateOutput("result", types.Float2)
    channels = [
        ("normal", "normal_gl", types.Normal3f, "rgb", types.Float3),
        ("roughness", "roughness", types.Float, "r", types.Float),
    ]
    if woven:
        channels.append(("occlusion", "occlusion", types.Float, "r", types.Float))
    for channel, basename, attr, output, dtype in channels:
        tex = UsdShade.Shader.Define(stage, "/Material/" + channel)
        tex.CreateIdAttr("UsdUVTexture")
        tex.CreateInput("file", types.Asset).Set(Sdf.AssetPath(f"./{basename}.png"))
        tex.CreateInput("sourceColorSpace", types.Token).Set("raw")
        tex.CreateInput("st", types.Float2).ConnectToSource(st)
        for axis in ("S", "T"):
            tex.CreateInput("wrap" + axis, types.Token).Set("repeat")
        if channel == "normal":
            tex.CreateInput("bias", types.Float4).Set(Gf.Vec4f(-1, -1, -1, 0))
            tex.CreateInput("scale", types.Float4).Set(Gf.Vec4f(2, 2, 2, 1))
        surface.CreateInput(channel, attr).ConnectToSource(tex.CreateOutput(output, dtype))


def build(name, spec):
    folder = ASSETS / "material" / name
    stage = Usd.Stage.Open(str(folder / "material.usda"))
    root = UsdShade.Material(stage.GetDefaultPrim())
    surface = root.ComputeSurfaceSource()[0]
    mdl = root.ComputeSurfaceSource("mdl")[0]
    if mdl.GetSourceAsset("mdl").path != f"./{name}.mdl" or surface.GetInput("diffuseColor").HasConnectedSource():
        raise ValueError(f"Expected a constant pigment with a local MDL in {folder}")
    rgb = ", ".join(f"{v:.6g}" for v in surface.GetInput("diffuseColor").Get())
    rough = round(surface.GetInput("roughness").Get(), 6)
    metal = round(surface.GetInput("metallic").Get(), 6)
    tile = 1000. / spec.repeat_mm
    for key, values in maps(name, spec, rough).items():
        pixels = np.rint(np.clip(values, 0., 1.) * 255).astype(np.uint8)
        Image.fromarray(pixels).save(folder / (key + ".png"))
    woven = spec.pattern == "woven"
    preview(stage, surface, tile, woven)
    occlusion = ('    ao_texture: texture_2d("./occlusion.png", ::tex::gamma_linear),\n'
                 '    ao_to_diffuse: 0.9,\n') if woven else ""
    (folder / f"{name}.mdl").write_text(f"""mdl 1.4;

import ::OmniPBR::OmniPBR;
import ::tex::*;

export material {name}(*) = ::OmniPBR::OmniPBR(
    diffuse_color_constant: color({rgb}),
    metallic_constant: {metal},
    reflection_roughness_constant: {rough},
    reflection_roughness_texture_influence: 1.0,
    reflectionroughness_texture: texture_2d("./roughness.png", ::tex::gamma_linear),
{occlusion}    normalmap_texture: texture_2d("./normal_gl.png", ::tex::gamma_linear),
    texture_scale: float2({tile}, {tile}),
    flip_tangent_v: false,
    bump_factor: 1.0
);
""", encoding="utf-8")
    stage.GetRootLayer().documentation = (
        f"{spec.pattern.capitalize()} finish. Constant pigment with raw tangent normals and roughness. "
        f"Nominal {spec.repeat_mm} mm repeat at one UV unit per metre. See code_assets_gen/surface_details.py."
    )
    stage.GetRootLayer().Save()


if __name__ == "__main__":
    for name, spec in FINISHES.items():
        build(name, spec)
    print(f"Updated the appearance of {len(FINISHES)} shared materials.")
