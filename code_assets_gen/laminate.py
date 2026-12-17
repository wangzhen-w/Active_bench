"""Rebuild two tileable high-pressure-laminate finishes, with matching MDL and Preview networks."""

import numpy as np
from PIL import Image
from pxr import Sdf, Usd, UsdGeom, UsdShade
from scipy.ndimage import gaussian_filter

from env.paths import ASSETS
from code_assets_gen.scene_materials import SURFACES, author_surface


def textures(folder, seed, pigment):
    """One tile covers roughly one metre. Speckle and emboss are separate physical effects."""
    rng = np.random.default_rng(seed)
    n = 1536

    def grain(sigma):
        field = gaussian_filter(rng.standard_normal((n, n), dtype=np.float32), sigma, mode="wrap")
        return field / field.std()

    fine, fibres, drifts = grain(.55), grain(1.65), grain(15.)
    # Minor dark inclusions, scattered lighter flakes and a shallow embossed surface.
    chips = (np.maximum(0., fibres-1.9) * .15 - np.maximum(0., -fibres-1.67) * .22)
    tint = 1. + .016*fine + .015*fibres + .009*drifts + chips
    base = tint[:, :, None] * np.asarray(pigment, dtype=np.float32)
    Image.fromarray(np.rint(np.clip(base, 0, 255)).astype(np.uint8)).save(folder/"basecolor.png")
    rough = .52 + .047*fine + .017*drifts + .07*chips
    Image.fromarray(np.rint(np.clip(rough, .28, .76)*255).astype(np.uint8)).save(folder/"roughness.png")
    height = .034*grain(.68) + .011*fibres
    du = (np.roll(height, -1, 1) - np.roll(height, 1, 1))*.5
    dv = (np.roll(height, 1, 0) - np.roll(height, -1, 0))*.5
    normals = np.stack((-du, -dv, np.ones_like(du)), axis=2)
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    Image.fromarray(np.rint((normals+1)*127.5).astype(np.uint8)).save(folder/"normal_gl.png")


def laminate(name, colour, seed):
    folder = ASSETS / "material" / name
    folder.mkdir(exist_ok=True)
    textures(folder, seed, colour)
    (folder / (name + ".mdl")).write_text(f"""mdl 1.4;

import ::OmniPBR::OmniPBR;
import ::tex::*;

export material {name}(*) = ::OmniPBR::OmniPBR(
    diffuse_color_constant: color(1.0),
    diffuse_texture: texture_2d("./basecolor.png", ::tex::gamma_srgb),
    metallic_constant: 0,
    reflection_roughness_constant: 0.52,
    reflection_roughness_texture_influence: 1,
    reflectionroughness_texture: texture_2d("./roughness.png", ::tex::gamma_linear),
    normalmap_texture: texture_2d("./normal_gl.png", ::tex::gamma_linear),
    flip_tangent_v: false,
    bump_factor: 1
);
""")
    # Reuse the standard PBR node topology, with wholly local texture paths and scalar responses.
    template = ASSETS / "material" / "white_oak" / "material.usda"
    path = folder / "material.usda"
    stage = Usd.Stage.CreateNew(str(path))
    source = Sdf.Layer.FindOrOpen(str(template))
    Sdf.CopySpec(source, "/Material", stage.GetRootLayer(), "/Material")
    root = stage.GetPrimAtPath("/Material")
    stage.SetDefaultPrim(root)
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, "Z")
    stage.GetRootLayer().documentation = (
        "Matte decorative laminate. Procedural paper flakes under a light embossed finish. "
        "See code_assets_gen/laminate.py for the height field and an independent pigmentation model."
    )
    mdl = UsdShade.Shader(root.GetChild("MDL"))
    mdl.SetSourceAsset(Sdf.AssetPath(f"./{name}.mdl"), "mdl")
    mdl.SetSourceAssetSubIdentifier(name, "mdl")
    rough = UsdShade.Shader(root.GetChild("roughness"))
    rough.GetInput("bias").Set((0., 0., 0., 0.))
    rough.GetInput("scale").Set((1., 1., 1., 1.))
    UsdShade.Shader(root.GetChild("Surface")).GetInput("roughness").Set(.52)
    stage.GetRootLayer().Save()
    author_surface(path, SURFACES[name])


if __name__ == "__main__":
    laminate("linen_laminate", (194, 189, 177), 180)
    laminate("basalt_laminate", (117, 119, 122), 912)
