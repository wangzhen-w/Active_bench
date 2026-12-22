"""Bench inspection lamp, sample tray and rework marker. Dimensions in millimetres."""

import numpy as np
from PIL import Image
from pxr import Gf, Sdf, UsdLux, UsdShade

from code_assets_gen.lighting import radiance
from .craft import (
    ABS, ALUMINIUM, ESTIMATES, STEEL, disk, footpads, inlay, metal, rubber, slot_screws, smooth_turns, text_solid,
)
from .model import Model, box, plate, union
from .trim import data_plate, place, ring, screws, sticker, surround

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
    screw_holes, heads = slot_screws([(x, y, 9) for x in (-76, 76) for y in (-116, 116)], 2.7)
    base = plate(0, 0, 5.5, 168, 246, 7, 9, .8)
    m.part("Deck", base - screw_holes, "Housing")
    m.part("DeckBolts", heads, "Steel")
    m.convex_collider("Deck", base, "Housing")
    plinth = plate(35, 0, 16, 85, 226, 14, 6, 1)
    m.part("Plinth", plinth, "Divider")
    m.convex_collider("Plinth", plinth, "Divider")
    m.detail("DeckSplit", surround(168.12, 246.12, 9.06, .38, .54).translate((0, 0, 4.76)), "Divider")
    sticker(m, "Model", (77.5, 0, 16), 29, 9.5, data_plate("QF 3", "GLOSS FIXTURE", dark=True), side="x")
    # Each station uses the same rim and pair of captive screws. Nothing on
    # the tray varies with the position of the abraded coupon.
    screws(m, "RimScrews", [(-46+dx, y+dy, 16) for y in CENTRES for dx, dy in ((24, 24), (-24, -24))],
           "Steel", "Rubber", radius=1.46)
    m.detail("Seats", union(surround(43, 43, 3, .58).translate((-46, y, 9)) for y in CENTRES), "Divider")
    m.detail("PlinthSeam", surround(85.14, 226.14, 6.07, .43, .9).translate((35, 0, 12.7)), "Rubber")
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
    smooth_turns(m, "Deck", "DeckBolts", "Plinth", *[f"Retainer{i}" for i in range(3)])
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
    m.coating("Skirt", (.23, .014, .006), .56)
    m.detail("LidJoint", surround(34.09, 34.09, 4.045, .29, .52).translate((0, 0, 28.3)), "Skirt")
    m.detail("FootBand", surround(34.15, 34.15, 4.075, .25, 1.53).translate((0, 0, 2.1)), "Skirt")
    smooth_turns(m, "Body")
    # Keep the planar footprint inside the rounded lower edge and flush with the moulding.
    m.convex_collider("Grip", blank ^ box(0, 0, 16.2, 36, 36, 31.6), "Vermilion")
    m.collider("Foot", (0, 0, .2), (29, 29, .4), "Vermilion", contact_offset_mm=.16)
    m.export(["ABS quality-control marker. Flush two-colour moulding. The shallow grip lines "
              "are approximated by a flat pad contact.", ESTIMATES], [ABS])


def lamp():
    """Cordless inspection lamp with a locked tilt joint. All dimensions in mm."""
    m = Model("inspection_lamp", "Lamp")
    rubber(m)
    metal(m)
    m.material("Ivory", (.77, .76, .69), .42, .02, 1050, (.46, .34))
    m.material("Graphite", (.027, .045, .065), .54, .04, 1100, (.44, .31))
    m.material("Diffuser", (.88, .91, .94), .37, 0, 1190)
    m.material("Turquoise", (.01, .49, .43), .41, 0, 1100)
    m.finish(["Ivory", "Graphite"], tile_mm=80, pattern="moulded")
    m.finish(["Aluminium"], tile_mm=126, pattern="brushed")

    footpads(m, 44, 54)
    ballast = plate(0, 0, 5, 122, 142, 6, 23, 1)
    cover = plate(0, 0, 13, 122, 142, 10, 23, 2)
    m.part("Ballast", ballast, "Steel")
    m.part("Base", cover, "Ivory")
    m.detail("BaseJoint", surround(122, 142, 23, 2.5, 1.41).translate((0, 0, 7.31)), "Graphite")
    sticker(m, "Rating", (61, 0, 13), 17.7, 5.9, data_plate("L–20", "TASK LIGHT"), side="x")
    m.convex_collider("Ballast", ballast, "Steel")
    m.convex_collider("Base", cover, "Ivory")
    button = disk(-26, 0, 18.8, 14, 1.6)
    circle = disk(-26, 0, 19.6, 9, .4) - disk(-26, 0, 19.6, 7, .8)
    glyph = circle - box(-18, 0, 19.6, 8, 5, 1) + box(-19, 0, 19.6, 9, 2, .4)
    inlay(m, "Switch", button, "Graphite", "Power", glyph, "Turquoise")
    m.detail("KeyBed", ring(16.7, 2.73, .45).translate((-26, 0, 18)), "Rubber")
    m.detail("SwitchTrim", ring(16.34, 1.28, .51).translate((-26, 0, 18.45)), "Aluminium")
    m.detail("SocketSeat", surround(39.5, 49.5, 9.75, 2.8, .65).translate((31, 0, 18)), "Rubber")
    m.convex_collider("Switch", button, "Graphite")
    socket = plate(31, 0, 24, 36, 46, 12, 8, 2)
    m.part("Socket", socket, "Graphite")
    m.convex_collider("Socket", socket, "Graphite")

    # The optical plane lies 2 mm in front of the diffuser. The emitter, head
    # and stand share one rigid body, including when the lamp is bumped.
    centre, pitch = (-83, 0, 286), 60

    def tilted(shape):
        return shape.rotate((0, pitch, 0)).translate(centre)

    head = plate(0, 0, 14, 45, 198, 16, 11, 3)
    rim = plate(0, 0, 4, 43, 196, 4, 9, 1)
    lens = plate(0, 0, 4, 29, 170, 4, 3, .5)
    m.part("Shade", tilted(head), "Ivory")
    m.part("Bezel", tilted(rim - lens), "Graphite")
    m.part("Diffuser", tilted(lens), "Diffuser")
    m.detail("RearVents", tilted(union(plate(0, s*y, 22.08, 25, 2.38, .16, 1.12)
                                       for s in (-1, 1) for y in range(25, 83, 6))), "Rubber")
    m.detail("ShadeBand", tilted(surround(44.65, 197.65, 10.83, 2., 1.75).translate((0, 0, 5.73))),
             "Aluminium")
    m.convex_collider("Head", tilted(head + rim), "Ivory")
    light = UsdLux.RectLight.Define(m.geometry, "/Lamp/Strip")
    light.AddTranslateOp().Set(Gf.Vec3d(*centre) * .001)
    light.AddRotateYOp().Set(pitch)
    light.CreateWidthAttr(.024)
    light.CreateHeightAttr(.166)
    radiance(light, 17000, 5200)

    # Hollow aluminium upright and a horizontal boom ending at the hinge pin.
    hinge = disk(0, 0, 0, 12, 32).rotate((90, 0, 0)).translate((0, 0, 36))
    neck = plate(0, 0, 29, 20, 22, 14, 4) - hinge
    m.part("Neck", tilted(neck), "Graphite")
    m.part("Pivot", tilted(hinge), "Graphite")
    m.convex_collider("Pivot", tilted(neck + hinge), "Graphite")
    x = centre[0] + 36*np.sin(np.deg2rad(pitch))
    z = centre[2] + 36*np.cos(np.deg2rad(pitch))
    for side, sy in (("-y", -16), ("y", 16)):
        suffix = "A" if sy < 0 else "B"
        m.detail("Bearing"+suffix, place(ring(9.4, 1.95, .4), (x, sy, z), side), "Aluminium")
        screws(m, "AxleEnd"+suffix, [(x, sy, z)], "Steel", "Rubber", side=side, radius=4.)
    m.detail("Collar", surround(18.71, 26.71, 6.36, 1.5, 3.).translate((31, 0, 30)), "Graphite")
    m.detail("Detent", surround(16.31, 24.31, 5.16, .63, 1.12).translate((31, 0, z-13)), "Graphite")
    boom = plate((x+39)/2, 0, z, 39-x, 24, 16, 5, 2) - tilted(hinge)
    post = plate(31, 0, (z+22)/2, 16, 24, z-38, 5)
    m.part("Boom", boom, "Aluminium")
    m.part("Upright", post - plate(31, 0, (z+22)/2, 12, 20, z-36, 3), "Aluminium")
    m.convex_collider("Boom", boom, "Aluminium")
    m.convex_collider("Upright", post, "Aluminium")
    smooth_turns(m, "Shade", "Bezel", "Pivot", "Base", "Socket", "Boom", "Upright", "Switch")
    m.export(["Weighted bench lamp, locked at the inspection angle. The cover represents "
              "the battery and controls at bulk density. The light is a uniform area emitter "
              "on the face of the strip. Its intensity is a rendering estimate.", ESTIMATES],
             [ABS, ALUMINIUM, STEEL])


def build():
    tray()
    marker()
    lamp()


if __name__ == "__main__":
    build()
