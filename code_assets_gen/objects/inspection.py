"""An optical inspection jig and a separate rework marker. Dimensions in millimetres."""

import numpy as np
from PIL import Image
from pxr import Sdf, UsdShade

from .craft import ABS, ESTIMATES, footpads, inlay, metal, rubber, slot_screws, text_solid
from .model import Model, box, plate, union

CENTRES = (74, 0, -74)
SAMPLES = ("SampleA", "SampleB", "SampleC")


def scuff_maps():
    """Several overlapping, tapered abrasion tracks in a 76 mm square, with a 55 µm trough."""
    axis = (np.arange(768) + .5) * (76 / 768) - 38
    u, v = np.meshgrid(axis, axis[::-1])
    x, y = .8*u + .6*v, .8*v - .6*u
    rough = np.full(x.shape, .055)
    height = np.zeros_like(rough)
    for offset, along, length, width, peak in [
        (-4.6, -2., 14., .52, .27), (-2.4, 4., 19., 1.15, .34),
        (.0, 1., 23., 1.35, .36), (2.1, -4., 14., .85, .29), (4.5, -7., 11., .52, .23)
    ]:
        radial = ((x-along)/length)**2 + ((y - offset - .004*x**2)/width)**2
        rough = np.maximum(rough, .055 + .18*(peak - .055) * np.clip(2-2*radial, 0, 1))
        height -= .055 * np.maximum(1-radial, 0.)**2
    dv, du = np.gradient(height, 76/768)
    normal = np.stack([-du, dv, np.ones_like(du)], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return (Image.fromarray(np.rint(255 * rough).astype(np.uint8)),
            Image.fromarray(np.rint(127.5 * (normal + 1)).astype(np.uint8)))


def finish_samples(m):
    """The three tiles have identical pigment. Fine scratches only perturb light reflection."""
    for name in ("Polish", "Wear"):
        m.material(name, (.026, .031, .040), .055, .06, 1190, (.38, .26), .13)
    m.finish(["Polish", "Wear"], tile_mm=76, pattern="moulded", seed=368)
    # Each finish gets its own pair of maps at matching resolution and UV scale.
    m.textures["roughness_moulded.png"] = Image.new("L", (768, 768), 14)
    m.textures["normal_moulded.png"] = Image.new("RGB", (768, 768), (128, 128, 255))
    m.textures["wear_roughness.png"], m.textures["wear_normal.png"] = scuff_maps()
    for name in ("Polish", "Wear"):
        rough = UsdShade.Shader.Get(m.looks, "/Looks/" + name + "/roughness")
        rough.GetInput("scale").Set((1., 1., 1., 1.))
        rough.GetInput("bias").Set((0., 0., 0., 0.))
    for key in ("roughness", "normal"):
        tex = UsdShade.Shader.Get(m.looks, "/Looks/Wear/" + key)
        tex.GetInput("file").Set(Sdf.AssetPath(f"./wear_{key}.png"))


def tray():
    m = Model("inspection_tray", "Tray")
    rubber(m)
    metal(m)
    m.material("Housing", (.53, .51, .44), .46, 0, 1070, (.46, .35))
    m.material("Divider", (.068, .078, .111), .59, .02, 1050, (.44, .31))
    m.material("Print", (.025, .038, .057), .53, 0, 1190)
    m.finish(["Housing", "Divider"], tile_mm=79, pattern="moulded")
    m.finish(["Aluminium"], tile_mm=120, pattern="brushed")
    finish_samples(m)
    footpads(m, 67, 105)
    screw_holes, screws = slot_screws([(x, y, 9) for x in (-76, 76) for y in (-116, 116)], 2.7)
    base = plate(0, 0, 5.5, 168, 246, 7, 9, .8)
    m.part("Deck", base - screw_holes, "Housing")
    m.part("DeckBolts", screws, "Steel")
    m.convex_collider("Deck", base, "Housing")
    plinth = plate(35, 0, 16, 85, 226, 14, 6, 1)
    m.part("Plinth", plinth, "Divider")
    m.convex_collider("Plinth", plinth, "Divider")
    for i, (group, y) in enumerate(zip(SAMPLES, CENTRES)):
        gasket = plate(35, y, 23.75, 78, 68, 1.5, 5, .35)
        m.part("Gasket"+str(i), gasket, "Rubber")
        m.convex_collider("Gasket"+str(i), gasket, "Rubber")
        # Centre the UV patch at (.5,.5) without moving the contact surface.
        tile = plate(38, 38, 2.25, 72, 62, 4.5, 4, .45)
        m.part("Coupon", tile, "Wear" if i == 0 else "Polish", group)
        m.convex_collider("Tile"+str(i), tile.translate((-3, y-38, 24.5)), "Polish")
        m.frame("Well"+str(i), (-46, y, 9))
        lip = plate(-46, y, 12.5, 56, 56, 7, 6, .8) - plate(-46, y, 12.5, 46, 46, 9, 2)
        m.part("Retainer"+str(i), lip, "Aluminium")
        for sign in (-1, 1):
            m.collider(f"End{i}_{sign+1}", (-46 + sign*25.5, y, 12.5), (5, 52, 7), "Aluminium")
            m.collider(f"Side{i}_{sign+1}", (-46, y + sign*25.5, 12.5), (46, 5, 7), "Aluminium")
        number = text_solid(f"0{i+1}", 6.5).rotate((0, 0, -90)).translate((-12.8, y, 9))
        m.part("Station"+str(i), number, "Print")
    variants = {str(i): {part: (-3, CENTRES[(i+j) % 3]-38, 24.5)
                         for j, part in enumerate(SAMPLES)} for i in range(3)}
    m.export(["Bench-top gloss inspection tray. Three retained acrylic coupons with the same mass, "
              "profile, base colour and collision. A localized abrasion changes just the microfacet "
              "roughness and normals of one coupon. Coating and pad properties are estimates.", ESTIMATES],
             [ABS], variants, variant_set="Scuff")


def marker():
    m = Model("rework_marker", "Marker")
    m.material("Vermilion", (.64, .026, .012), .45, 0, 1070, (.51, .35), .095)
    m.material("Print", (.95, .88, .75), .45, 0, 1070)
    m.finish(["Vermilion"], tile_mm=42, pattern="moulded")
    blank = plate(0, 0, 16, 34, 34, 32, 4, 1.4)
    grooves = union(box(0, sign*17.35, z, 23, 1.8, .95)
                    for z in range(7, 27, 3) for sign in (-1, 1))
    cross = union([box(0, 0, 32, 5, 24, .16), box(0, 0, 32, 24, 5, .16)]).rotate((0, 0, 45))
    inlay(m, "Body", blank - grooves, "Vermilion", "ReworkCross", cross, "Print")
    m.convex_collider("Grip", blank, "Vermilion")
    m.export(["ABS quality-control marker. Flush two-colour moulding. The shallow grip lines "
              "are approximated by a flat pad contact.", ESTIMATES], [ABS])


def build():
    tray()
    marker()


if __name__ == "__main__":
    build()
