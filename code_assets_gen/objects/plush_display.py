"""Small shelf prizes. A display has one mesh per textile and no collision body."""

from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

from .craft import rgb
from .plush_fabric import dye


COATS = {
    "cream": "f9ead0",
    "pink": "f9afb8",
    "toffee": "c48858",
    "mint": "98d4be",
    "honey": "f9cf79",
    "blue": "93b6de",
}


def display(path):
    stage = Usd.Stage.CreateNew(str(path / "display.usda"))
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    root = UsdGeom.Xform.Define(stage, "/Plush").GetPrim()
    stage.SetDefaultPrim(root)
    root.GetReferences().AddReference("./display_geometry.usdc")
    looks = UsdGeom.Scope.Define(stage, "/Plush/Looks")
    looks.GetPrim().GetReferences().AddReference("./material/material.usda")
    coats(stage)
    stage.GetRootLayer().Save()


def coats(stage):
    root = stage.GetDefaultPrim()
    variants = root.GetVariantSets().AddVariantSet("coat")
    variants.AddVariant("original")
    for key, colour in COATS.items():
        variants.AddVariant(key)
        variants.SetVariantSelection(key)
        with variants.GetVariantEditContext():
            # Reuse the weave, roughness and normals for each dye lot.
            tex = UsdShade.Shader.Get(stage, "/Plush/Looks/Pile/diffuseColor")
            tex.CreateInput("scale", Sdf.ValueTypeNames.Float4).Set(dye(colour))
            surface = UsdShade.Shader.Get(stage, "/Plush/Looks/Pile/Surface")
            surface.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb(colour)))
    variants.SetVariantSelection("original")
