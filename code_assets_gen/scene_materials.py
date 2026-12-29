"""Author the installed scene library's dry-contact estimates, preserving the rendering networks.

Run from the repository root with bash scripts/usd_python.sh -m code_assets_gen.scene_materials.
The simulator reads the authored USD material bindings directly.
"""

from dataclasses import dataclass

from env.paths import ASSETS


@dataclass(frozen=True)
class Surface:
    density: float  # kg/m³, nominal solid or bulk density, ignored on static shapes
    static: float
    dynamic: float
    restitution: float


# Dry indoor surfaces. Pair coefficients use PhysX's default arithmetic mean unless
# the other body specifies a higher-priority combine mode. These are engineering
# priors, not measurements of the pictured products. See docs/materials.md.
WOOD = Surface(690, .48, .34, .12)
PAINT = Surface(1250, .48, .34, .07)
PLASTIC = Surface(1050, .42, .30, .14)
POWDER = Surface(7850, .46, .33, .10)
ENAMEL = Surface(7850, .39, .28, .12)
RUBBER = Surface(1120, .92, .72, .16)
GLASS = Surface(2500, .38, .26, .22)
DIFFUSER = Surface(1190, .40, .29, .13)
PLASTER = Surface(1250, .62, .47, .05)
STEEL = Surface(7900, .38, .27, .15)
LAMINATE = Surface(1400, .44, .32, .09)
SURFACES = {
    "appliance_paint": ENAMEL,
    "ash": Surface(680, .49, .34, .12),
    "basalt_laminate": LAMINATE,
    "beige_enamel": ENAMEL,
    "black_rubber": RUBBER,
    "bronze_gray_metal": POWDER,
    "bread_crust": Surface(245, .61, .45, .07),
    "brown_webbing": Surface(760, .62, .49, .03),
    "charcoal_metal": POWDER,
    "charcoal_powder_coat": POWDER,
    "charcoal_rubber": RUBBER,
    "clear_glass": GLASS,
    "concrete": Surface(2350, .72, .55, .08),
    "corrugated_card": Surface(145, .53, .37, .05),
    "cotton_twill": Surface(425, .62, .49, .03),
    "cool_paint": PAINT,
    "cork": Surface(250, .61, .47, .12),
    "cream_enamel": ENAMEL,
    "dark_steel": STEEL,
    "dark_timber": WOOD,
    "deep_sage_paint": PAINT,
    "dim_white_plastic": PLASTIC,
    "floor_paint": Surface(1330, .56, .43, .08),
    "fruit_skin": Surface(930, .48, .35, .14),
    "glazed_stoneware": Surface(2240, .39, .29, .1),
    "granite_paving": Surface(2700, .68, .52, .10),
    "graphite_plastic": PLASTIC,
    "gray_green_metal": POWDER,
    "gray_rubber": RUBBER,
    "ivory_diffuser": DIFFUSER,
    "ivory_paint": PAINT,
    "lacquered_oak": Surface(690, .48, .34, .10),
    "amber_oak": Surface(690, .48, .34, .10),
    "rose_plaster": PAINT,
    "peach_plaster": PAINT,
    "kilim": Surface(495, .67, .54, .03),
    "linen_laminate": LAMINATE,
    "mahogany": Surface(620, .46, .32, .10),
    "marble": Surface(2700, .38, .26, .17),
    "neutral_white_plastic": PLASTIC,
    "pale_sage_paint": PAINT,
    "pale_wood_panel": WOOD,
    "paper": Surface(780, .55, .40, .03),
    "planter_box": Surface(1900, .58, .43, .07),
    "plaster": PLASTER,
    "potted_plant": Surface(420, .54, .42, .02),
    "sage_paint": PAINT,
    "satin_metal": Surface(2700, .42, .29, .12),
    "satin_steel": STEEL,
    "shrub_foliage": Surface(370, .54, .42, .02),
    "shop_enamel": POWDER,
    "slate": Surface(2750, .58, .44, .09),
    "terrazzo": Surface(2350, .50, .37, .12),
    "terry_cotton": Surface(250, .69, .55, .03),
    "thin_window_glass": GLASS,
    "walnut": Surface(640, .47, .33, .11),
    "warm_diffuser": DIFFUSER,
    "warm_gray_metal": POWDER,
    "warm_plaster": PLASTER,
    "warm_white_plastic": PLASTIC,
    "white_oak": Surface(755, .50, .36, .12),
    "white_plastic": PLASTIC,
    "wood_strip_flooring": Surface(680, .49, .35, .09),
    "wood_tiles_fineline": Surface(700, .48, .34, .09),
    "wood_wall": WOOD,
    "zinc_sheet": STEEL,
}


def author_surface(path, surface):
    from pxr import Usd, UsdPhysics, UsdShade

    stage = Usd.Stage.Open(str(path))
    root = stage.GetDefaultPrim()
    if not root.IsA(UsdShade.Material):
        raise ValueError(f"Expected a default Material in {path}")
    api = UsdPhysics.MaterialAPI.Apply(root)
    api.CreateDensityAttr().Set(surface.density)
    api.CreateStaticFrictionAttr().Set(surface.static)
    api.CreateDynamicFrictionAttr().Set(surface.dynamic)
    api.CreateRestitutionAttr().Set(surface.restitution)
    stage.GetRootLayer().Save()


def build():
    for name, surface in SURFACES.items():
        author_surface(ASSETS / "material" / name / "material.usda", surface)
    print(f"Authored {len(SURFACES)} scene material contact profiles.")


if __name__ == "__main__":
    build()
