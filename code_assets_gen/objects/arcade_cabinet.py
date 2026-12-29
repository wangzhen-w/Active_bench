"""Floor-standing prize crane. All panel drawings and lettering are original."""

from itertools import product
import os

from PIL import Image, ImageDraw
from pxr import Gf, Sdf, UsdShade

from code_assets_gen.curves import tube
from code_assets_gen.printing import font
from env.paths import ASSETS
from .craft import ESTIMATES, disk, rgb, text_solid
from .instrument_parts import MATERIALS, STOCK, prism
from .model import Model, box, face, plate, shaft, union
from .trim import data_plate, place, ring, screws, sticker, surround

FOLDER = "claw_machine"
REFS = [
    "https://andamirousa.com/wp-content/uploads/2025/07/Crazy-Toy_31-n-JR_comparison-guide_05-2025_operator.pdf",
    "https://www.betson.com/wp-content/uploads/2023/07/824MAN001-rB-Funzone-II-User-Manual.pdf",
    "https://eparku.com/products/coin-operated-compact-claw-machine",
    "https://www.bmigaming.com/Games/Manuals/ice/winner-every-time-crane-redemption-game-service-manual-ice.pdf",
    *STOCK,
]
NOTES = [
    "Original compact commercial crane, 720 W x 766 D x 1810 H mm including console and feet.",
    "References guide overall proportions, control heights, claw construction and cabinet layout.",
    "Mass includes sheet stock, glazing and load-bearing structure. Trim and locks share the panel beneath.",
    ESTIMATES,
]


def glow(m, name, colour, level):
    surface = UsdShade.Shader.Get(m.looks, "/Looks/"+name+"/Surface")
    surface.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*colour)*level)


def glazing(m, name, colour, alpha, density):
    m.material(name, colour, .013, .0, density, (.45, .32))
    surface = UsdShade.Shader.Get(m.looks, "/Looks/"+name+"/Surface")
    surface.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(alpha)
    surface.CreateInput("ior", Sdf.ValueTypeNames.Float).Set(1.5)
    # The panes retain their thickness for mass and collisions. Their MDL
    # surface uses the same clear glass as the arcade's display cabinets.
    material = UsdShade.Material(surface.GetPrim().GetParent())
    shader = UsdShade.Shader.Define(m.looks, material.GetPath().AppendChild("Optics"))
    mdl = ASSETS / "material" / "thin_window_glass" / "thin_window_glass.mdl"
    shader.SetSourceAsset(Sdf.AssetPath(os.path.relpath(mdl, m.path/"material")), "mdl")
    shader.SetSourceAssetSubIdentifier("thin_window_glass", "mdl")
    material.CreateSurfaceOutput("mdl").ConnectToSource(
        shader.CreateOutput("out", Sdf.ValueTypeNames.Token))


def marquee_print():
    """Reverse-printed illuminated sign in a rounded aluminium frame."""
    art = Image.new("RGB", (1800, 340), "#c2b7f5")
    d = ImageDraw.Draw(art)
    for x, y, radius in [(80, 330, 160), (246, 320, 100), (1567, 352, 115), (1724, 314, 165)]:
        d.ellipse((x-radius, y-radius, x+radius, y+radius), fill="#fff6ed")
    for x, y, r in [(161, 106, 41), (1658, 89, 32), (1395, 268, 24), (414, 269, 24)]:
        d.polygon([(x, y-1.35*r), (x+.34*r, y-.33*r), (x+r, y), (x+.34*r, y+.28*r),
                   (x, y+1.35*r), (x-.34*r, y+.28*r), (x-r, y), (x-.3*r, y-.3*r)], "#fff6cb")
    for x, title, ink in [(570, "PLUSH", "#f77b87"), (1210, "CLUB", "#467889")]:
        for y, fill, outline, stroke in [(175, "#624b88", "#624b88", 20), (161, ink, "#fffaf1", 16)]:
            d.text((x, y), title, fill=fill, font=font(175, True), anchor="mm",
                   stroke_width=stroke, stroke_fill=outline)
    d.text((900, 293), "•    P R I Z E    A R C A D E    •", font=font(28, True), anchor="mm", fill="#4f4668")
    return art


def backdrop():
    """A single removable sky print behind the display shelf."""
    art = Image.new("RGB", (1200, 1360))
    d = ImageDraw.Draw(art)
    for y in range(1360):
        colour = tuple(round(a+(b-a)*y/1360) for a, b in zip((159, 188, 231), (255, 225, 221)))
        d.line((0, y, 1200, y), fill=colour)
    for x, y, size in [(96, 198, 1.2), (826, 325, .75), (1194, 79, .8),
                       (10, 640, 1.), (1057, 684, 1.1), (393, 860, .74), (443, 125, .46)]:
        for cx, cy, rad in [(-90, 20, 58), (0, 0, 78), (75, 23, 55)]:
            d.ellipse((x+(cx-rad)*size, y+(cy-rad)*size,
                       x+(cx+rad)*size, y+(cy+rad)*size), "#fff6ed")
        d.rounded_rectangle((x-135*size, y+10*size, x+105*size, y+77*size), radius=28*size, fill="#fff6ed")
    for x, y in [(238, 470), (460, 328), (1045, 261), (705, 158), (365, 672), (646, 508), (832, 840)]:
        d.polygon([(x, y-27), (x+6, y-5), (x+23, y), (x+6, y+6),
                   (x, y+27), (x-6, y+6), (x-23, y), (x-6, y-5)], "#fff4cc")
    return art


def side_print():
    """A single die-cut vinyl; the same series of animals also appears in the bay."""
    sheet = Image.new("RGB", (1024, 1152), "#c0b8e8")
    d = ImageDraw.Draw(sheet)
    d.rounded_rectangle((16, 16, 1008, 1136), radius=90, outline="#fff9ef", width=7)
    for x, y, r in [(154, 390, 30), (835, 330, 41), (428, 457, 20), (196, 891, 32),
                    (913, 694, 22), (633, 338, 17), (726, 899, 25)]:
        d.polygon([(x, y-1.42*r), (x+.3*r, y-.3*r), (x+r, y), (x+.3*r, y+.3*r),
                   (x, y+1.42*r), (x-.3*r, y+.3*r), (x-r, y), (x-.3*r, y-.3*r)], "#fff4bc")
    for y, colour, edge in [(184, "#735677", "#735677"), (169, "#487388", "#fffdf7")]:
        d.text((512, y), "PLUSH CLUB", colour, font(111, True), anchor="mm", stroke_width=12, stroke_fill=edge)
    # Two plushies peeking over a cream cloud.
    for x, y, colour, shade in [(669, 632, "#f3a6ae", "#fff6e8"), (336, 680, "#689dc8", "#ffedae")]:
        for direction in (-1, 1):
            if x > 500:
                e = x+direction*92
                d.ellipse((e-57, y-329, e+57, y-42), colour, "#76567a", width=10)
                d.ellipse((e-26, y-278, e+26, y-63), shade)
        d.ellipse((x-199, y-169, x+199, y+217), colour, "#76567a", width=10)
        for direction in (-1, 1):
            e = x+direction*66
            if x < 500:
                d.ellipse((e-68, y-74, e+68, y+104), "#f8f5e7")
            d.ellipse((e-12, y-11, e+12, y+23), "#513647")
            d.ellipse((e-9, y-8, e-2, y-1), "#fff2e6")
            e = x+direction*116
            d.ellipse((e-20, y+35, e+20, y+55), "#f49a96")
        d.ellipse((x-24, y+21, x+24, y+45), "#ee8975" if x > 500 else shade, "#76567a", width=5)
    d.rounded_rectangle((85, 849, 939, 981), radius=65, fill="#fff8ef")
    for x, y, r in ((227, 870, 91), (456, 875, 146), (651, 885, 87), (810, 888, 107)):
        d.ellipse((x-r, y-r, x+r, y+r), "#fff8ef")
    d.text((512, 899), "PRIZE   ARCADE", "#715d88", font(50, True), anchor="mm")
    return sheet


def mains(m):
    # Static service details are behind the cabinet and clear of the play area.
    m.detail("Socket", face(573, 114, 207, 8, 86, 57, 7), "Charcoal")
    m.detail("Switch", face(579, 92, 207, 9, 20, 29, 3), "Red")
    m.detail("Plug", face(591, 128, 207, 28, 29, 24, 6), "Rubber")
    m.detail("StrainRelief", shaft(615, 128, 207, 7, 24), "Rubber")
    m.detail("FloorSocket", plate(761, 182, 3, 133, 105, 6, 10, 1.), "Steel")
    m.detail("FloorPlug", plate(761, 182, 21, 46, 34, 30, 9, 3.), "Charcoal")
    m.detail("Feed", tube([(625, 128, 207), (645, 128, 201), (658, 128, 170), (651, 134, 79),
                           (665, 146, 37), (691, 159, 22), (718, 175, 22), (741, 182, 22)], 4.5),
             "Rubber", angle=45)
    screws(m, "Outlet", [(x, y, 6) for x in (707, 815) for y in (145, 219)], "Steel", "Charcoal")


def finish():
    m = Model(FOLDER+"/Case", "Case")
    for key in ("Alloy", "Steel", "Iron", "Charcoal", "Rubber", "Ink", "Ivory", "Red", "Amber"):
        m.material(key, *MATERIALS[key])
    for name, tint in (("Enamel", "dfddd9"), ("Lilac", "a398cc"), ("Berry", "6d618f")):
        m.material(name, rgb(tint), .34, .08, 7850, (.48, .35))
    m.material("Laminate", rgb("d7d2e3"), .49, 0, 685, (.6, .46))
    m.material("Liner", rgb("dcc8dd"), .86, 0, 275, (.81, .55), .035)
    m.material("Polymer", rgb("eae7e2"), .32, .025, 1060, (.55, .37))
    m.material("Mat", rgb("9088a6"), *MATERIALS["Rubber"][1:])
    m.material("Opal", rgb("f2f3ff"), .28, 0., 1180, (.5, .39))
    m.material("Violet", rgb("fac6ff"), .24, 0, 1100, (.5, .39))
    m.coating("Digit", rgb("280e13"), .3)
    m.coating("ExtraSegments", rgb("280e13"), .3)
    m.coating("Pearl", rgb("fff8f1"), .33)
    glazing(m, "SafetyGlass", (.87, .97, .98), .036, 2500.)
    glazing(m, "Acrylic", (.84, .92, .94), .105, 1180.)
    glow(m, "Opal", (.91, .935, 1.), 2.4)
    glow(m, "Violet", (.91, .175, 1.), 4.4)
    glow(m, "Digit", (1., .035, .018), 2.5)
    glow(m, "ExtraSegments", (1., .035, .018), 0.)
    m.finish(["Enamel", "Lilac", "Berry", "Iron"], tile_mm=95, pattern="powder")
    m.finish(["Alloy", "Steel", "Charcoal"], tile_mm=105, pattern="brushed")
    m.finish(["Liner"], tile_mm=100, pattern="felt")
    m.finish(["Polymer", "Laminate", "Rubber", "Mat"], tile_mm=67)
    return m


def casework(m):
    for i, (x, y) in enumerate(product((56, 514), (-303, 303))):
        foot = disk(x, y, 6, 23, 12)
        m.part(f"Foot{i}", foot, "Rubber")
        m.convex_collider(f"Foot{i}", foot, "Rubber")
        m.part(f"Leg{i}", disk(x, y, 38, 10, 52), "Steel")
        m.collider(f"Leg{i}", (x, y, 38), (18, 18, 52), "Steel")
        m.detail(f"Nut{i}", disk(x, y, 56, 18, 10, 6), "Iron")
        m.detail(f"FootCap{i}", disk(x, y, 14, 20, 4), "Steel")
        # Twin swivels for moving the cabinet. In play the wind-down feet carry the load.
        cx = x + (63 if x < 285 else -63)
        m.detail(f"Castor{i}", plate(cx, y, 61, 48, 46, 6, 6, 1), "Steel")
        m.detail(f"Pivot{i}", disk(cx, y, 53, 15, 10), "Alloy")
        m.detail(f"Fork{i}", union(face(0, 0, 0, 3.4, 28, 36, 7)
                                    .rotate((0, -17, 90)).translate((cx+6, y+d, 33))
                                    for d in (-11, 11)), "Steel")
        wheel = disk(0, 0, 0, 20, 18).rotate((90, 0, 0)).translate((cx+10, y, 24))
        m.detail(f"Tyre{i}", wheel, "Rubber")
        axle = disk(0, 0, 0, 6, 29, 6).rotate((90, 0, 0)).translate((cx+10, y, 24))
        m.detail(f"Axle{i}", axle, "Alloy")
    prism(m, "Base", (285, 0, 73), (570, 720, 18), "Laminate", 11, 1.)
    # A folded skirt joins the plinth to the sheet-metal sides. Leave the interior hollow.
    kick = plate(285, 0, 95, 570, 720, 26, 10, 1) - plate(285, 0, 95, 564, 714, 28, 7)
    m.part("Kick", kick, "Charcoal")
    m.collider("Kick", (285, 0, 95), (570, 720, 26), "Charcoal")
    # Folded steel cowling. The front has a real break for the entire prize hatch.
    for i, sign in enumerate((-1, 1)):
        prism(m, f"Side{i}", (285, 359*sign, 431), (570, 2, 646), "Enamel")
        vents = [place(plate(0, 0, 0, 92, 4, .5, 1.9), (463, 360.2*sign, z), "y")
                 for z in range(185, 335, 13)]
        m.detail(f"Vent{i}", union(vents), "Charcoal")
        sticker(m, f"SideArt{i}", (240, sign*360.2, 467), 390, 439, side_print(),
                side="y" if sign > 0 else "-y", radius=37, rough=.36, pigment="SideArt")
        m.detail(f"SideBorder{i}", box(285, 360.15*sign, 146, 568, .3, 15), "Lilac")
        for j, x in enumerate((13, 557)):
            m.detail(f"Seam{i}{j}", box(x, 360.1*sign, 423, 2, .2, 592), "Charcoal")
    prism(m, "Back", (569, 0, 431), (2, 716, 646), "Enamel")
    for i, (y, z, w, h) in enumerate([(-126, 431, 464, 646), (342, 431, 32, 646),
                                      (216, 216, 220, 216), (216, 661, 220, 186)]):
        prism(m, f"Front{i}", (1, y, z), (2, w, h), "Enamel")
    # The 220 x 244 mm hatch swings inwards. Allow a prize to slide behind
    # its lower edge during opening. Keep the narrower throat above the bin.
    prism(m, "ReturnBase", (149, 216, 313), (294, 220, 14), "Laminate")
    prism(m, "ReturnPad", (149, 216, 322), (294, 220, 4), "Mat")
    # A folded chute liner guides a prize back to the front of the bin.
    # The bottom of the swinging flap clears this ramp by over 100 mm.
    centre, size = (222.9, 216, 379.48), (181, 220, 2.5)
    m.part("ReturnRamp", box(0, 0, 0, *size).rotate((0, -37, 0)).translate(centre), "Polymer")
    m.collider("ReturnRamp", centre, size, "Polymer", angles=(0, -37, 0))
    for i, y in enumerate((103, 329)):
        prism(m, f"ReturnWall{i}", (149, y, 450), (294, 6, 288), "Laminate")
        prism(m, f"Duct{i}", (113, y, 674), (222, 6, 160), "Laminate")
    prism(m, "Backstop", (299, 216, 450), (6, 232, 288), "Laminate")
    prism(m, "Cover", (263, 216, 597), (78, 232, 6), "Laminate")
    m.detail("BinLED", plate(263, 216, 593.5, 14, 192, 1.2, 4), "Opal")
    m.detail("HatchLight", plate(10, 216, 632, 16, 192, 8, 4), "Opal")
    prism(m, "Baffle", (227, 216, 677), (6, 232, 154), "Laminate")
    prism(m, "Lip", (7, 216, 336), (10, 220, 24), "Polymer")
    m.detail("HatchTrim", place(surround(248, 270, 22, 12, 6), (0, 216, 446), "-x"), "Berry")
    m.detail("ReturnBevel", place(surround(258, 280, 25, 5, 2), (0, 216, 446), "-x"), "Lilac")
    m.detail("PrizeText", place(text_solid("PRIZE  OUT", 19, .35), (-.1, 216, 603), "-x"), "Berry")
    m.detail("Maintenance", place(surround(355, 460, 14, 3., 1.), (0, -127, 416), "-x"), "Iron")
    m.detail("ServicePlate", place(face(0, 0, 0, 2, 344, 449, 12), (-1, -127, 416)), "Enamel")
    # Coin acceptor, return and keyed cash box recessed in the front service door.
    for i, (x, y, z, dx, w, h, radius, stock) in enumerate([
        (-5, -126, 508, 6, 117, 198, 8, "Charcoal"), (-10, -126, 508, 4, 101, 184, 5, "Steel"),
        (-16, -121, 550, 8, 65, 80, 7, "Iron"), (-22, -108, 551, 5, 18, 61, 7, "Alloy"),
        (-25, -108, 551, 2, 5, 47, 2, "Ink"), (-23, -143, 552, 9, 21, 28, 4, "Red"),
        (-16, -125, 456, 9, 70, 50, 5, "Charcoal"), (-21, -125, 456, 3, 61, 39, 4, "Ink"),
        (-26, -125, 432, 16, 75, 7, 2, "Steel"),
        (-6, -126, 302, 8, 266, 120, 8, "Berry"), (-10, -126, 302, 2, 256, 110, 6, "Lilac"),
    ]):
        m.detail(f"Slot{i}", face(x, y, z, dx, w, h, radius, .42), stock)
    m.collider("CoinBox", (-11, -126, 508), (22, 117, 198), "Charcoal")
    for i, (x, y, z) in enumerate([(-15, -126, 306), (-6, 16, 499), (-6, 303, 694)]):
        m.detail(f"Lock{i}", shaft(x, y, z, 11, 9), "Steel")
        m.detail(f"Key{i}", box(x-5, y, z, .8, 11, 2.2), "Ink")
    screws(m, "CoinScrews", [(-12, y, z) for y in (-166, -86) for z in (428, 588)],
           "Steel", "Ink", side="-x", radius=3.)
    sticker(m, "Plate", (570, -184, 212), 149, 51, data_plate("PC 72", "PRIZE CRANE"), side="x", radius=2)
    # The console interrupts the upper LED channel. Keep the diffuser flush with its fascia.
    for name, w, h, r, line, depth, x, mat in [
        ("Toe", 704, 612, 31, 13, 2, -1, "Lilac"),
        ("EdgeLight", 698, 606, 28, 7, 3.6, -2, "Violet"),
    ]:
        rim = place(surround(w, h, r, line, depth), (x, 0, 430), "-x")
        m.detail(name, rim-box(-2, -83, 735, 14, 334, 44), mat)


def glasshouse(m):
    # Keep the chute throat completely open. No invisible floor spans the hole.
    for i, (x, y, d, w) in enumerate([(285, -114, 570, 492), (397, 246, 346, 228),
                                     (112, 343, 224, 34), (11, 229, 22, 194)]):
        prism(m, f"Deck{i}", (x, y, 760), (d, w, 12), "Laminate")
        prism(m, f"Felt{i}", (x, y, 768), (d, w, 4), "Liner")
    # A clear retaining lip holds the loose stock on the upholstered step.
    prism(m, "RearStep", (486, 0, 797), (142, 644, 54), "Liner", 4, 1)
    prism(m, "StockGuard", (419, 0, 899), (6, 637, 150), "Acrylic", 1)
    m.detail("StockGuardCap", box(419, 0, 974, 6.4, 637, 2), "Alloy")
    for name, centre, size in [("Gate", (123, 129, 805), (202, 6, 70)),
                               ("Rail", (227, 229, 805), (6, 194, 70)),
                               ("End", (129, 329, 805), (190, 6, 70))]:
        prism(m, "Chute"+name, centre, size, "Acrylic")
        m.detail(name+"Top", box(centre[0], centre[1], 840, size[0], size[1], 2.), "Alloy")
    m.detail("ChuteRim", box(123, 129, 778, 206, 6.8, 13), "Lilac")
    for i, (x, y) in enumerate(product((17, 553), (-343, 343))):
        extrusion = plate(x, y, 1185, 34, 34, 830, 6) - box(x, y, 1185, 29, 29, 832)
        m.part(f"Stile{i}", extrusion, "Alloy")
        m.collider(f"Stile{i}", (x, y, 1185), (34, 34, 830), "Alloy")
        m.detail(f"Coat{i}", plate(x, y, 1185, 34.55, 34.55, 830, 6), "Polymer")
        if x == 17:
            m.detail(f"Channel{i}", face(-.8, y, 1185, 2, 22, 818, 5), "Lilac")
            m.detail(f"Glow{i}", face(-2, y, 1185, 2, 11, 810, 4), "Violet")
            m.detail(f"InteriorLED{i}", box(33.9, y, 1175, .7, 17, 789), "Opal")
    for i, sign in enumerate((-1, 1)):
        prism(m, f"SideGlass{i}", (285, sign*350, 1185), (502, 5, 830), "SafetyGlass")
        prism(m, f"Runner{i}", (285, sign*318, 1540), (500, 17, 23), "Alloy", 1)
        m.detail(f"Belt{i}", box(285, sign*309.2, 1538, 503, .9, 6), "Charcoal")
        for j, x in enumerate((52, 517)):
            m.detail(f"EndStop{i}{j}", plate(x, sign*318, 1558, 13, 24, 14, 3), "Rubber")
            m.detail(f"RunnerMount{i}{j}", box(x, sign*331, 1564, 19, 20, 71), "Steel")
        m.detail(f"SideGasket{i}", union(box(x, sign*351, 1185, 5, 9, 821)
                                         for x in (36, 534)), "Iron")
        for end, z in enumerate((787, 1581)):
            m.detail(f"Seal{i}{end}", box(285, sign*351, z, 505, 12, 30), "Enamel")
    prism(m, "Window", (12, 0, 1185), (5, 652, 830), "SafetyGlass")
    prism(m, "Backdrop", (561, 0, 1185), (4, 652, 830), "Laminate")
    sticker(m, "Sky", (558.9, 0, 1185), 650, 826, backdrop(), side="-x", radius=2.)
    prism(m, "Shelf", (492, 0, 1085), (134, 649, 10), "Laminate", 3.)
    m.detail("ShelfDiffuser", plate(437, 0, 1078.5, 16, 581, 3, 4, .6), "Opal")
    prism(m, "ShelfLip", (427, 0, 1101), (4, 649, 22), "Acrylic")
    m.detail("ShelfTrim", box(424.8, 0, 1085, .45, 651, 10), "Lilac")
    prism(m, "Riser", (496, -14, 1234), (126, 408, 8), "Acrylic", 4.)
    for i, y in enumerate((-209, 181)):
        prism(m, f"RiserBracket{i}", (539, y, 1210), (40, 7, 40), "Acrylic", 2)
        m.detail(f"ShelfPin{i}", shaft(526, y, 1216, 3, 15), "Alloy")
    for j, y in enumerate((-310, 310)):
        prism(m, f"Bracket{j}", (506, y, 1071), (106, 12, 18), "Alloy", 2.)
        for k, z in enumerate((794, 1428)):
            m.detail(f"Clamp{j}{k}", face(6., y, z, 8, 26, 46, 3.5), "Alloy")
            screws(m, f"DoorScrew{j}{k}", [(2, y, z-12), (2, y, z+12)], "Steel", "Charcoal", side="-x")
    for j, z in enumerate((779, 1592)):
        m.detail(f"WindowSeal{j}", box(7, 0, z, 7, 655, 15), "Berry")
    m.detail("Handle", face(5., -303, 954, 12, 28, 107, 7), "Steel")
    m.detail("HandleInsert", face(-2., -303, 954, 4, 16, 91, 6), "Iron")
    prism(m, "Roof", (285, 0, 1607), (570, 720, 14), "Laminate", 9)
    prism(m, "Crown", (285, 0, 1804), (570, 720, 12), "Laminate", 9)
    cowl = plate(285, 0, 1706, 570, 720, 184, 14) - plate(285, 0, 1706, 562, 712, 190, 10)
    m.part("Canopy", cowl, "Polymer")
    m.collider("Canopy", (285, 0, 1706), (570, 720, 184), "Polymer")
    m.detail("LightBox", face(-4, 0, 1706, 9, 705, 166, 28, 1), "Lilac")
    m.detail("Neon", place(surround(685, 155, 24, 7, 4), (-8.5, 0, 1706), "-x"), "Violet")
    sticker(m, "Marquee", (-9, 0, 1706), 660, 129, marquee_print(), side="-x", radius=16, rough=.23)
    for i, x in enumerate((69, 508)):
        prism(m, f"Light{i}", (x, 0, 1594), (38, 600, 12), "Opal", 3)
    m.detail("Cornice", place(surround(725, 190, 23, 9, 1.6), (-1, 0, 1706), "-x"), "Berry")


def console(m):
    # Joystick and pushbutton have separate clearances all the way through the plate.
    prism(m, "ConsoleBase", (-98, -83, 693), (196, 334, 12), "Polymer", 26, 1.)
    for z, h, name, mat in [(747, 96, "LilacBox", "Lilac"), (806, 22, "Band", "Polymer")]:
        wall = plate(-98, -83, z, 196, 334, h, 26) - plate(-98, -83, z, 190, 328, h+4, 23)
        m.part(name, wall, mat)
    for i, (x, y, w, d) in enumerate([(-193, -83, 6, 292), (-3, -83, 6, 292),
                                      (-98, -247, 159, 6), (-98, 81, 159, 6)]):
        m.collider(f"Fascia{i}", (x, y, 758), (w, d, 118), "Lilac")
    m.detail("BandLight", surround(196.8, 335, 26, 1.2, 7).translate((-98, -83, 798)), "Violet")
    panel = plate(-98, -83, 821, 196, 334, 8, 26, 1.3)
    panel -= disk(-115, -11, 821, 19, 14) + disk(-115, -152, 821, 29, 14)
    m.part("Panel", panel, "Polymer")
    for i, (x, w) in enumerate([(-169.5, 51), (-43, 86)]):
        m.collider(f"PanelSide{i}", (x, -83, 821), (w, 298, 8), "Polymer")
    for i, (y, d) in enumerate([(-207, 52), (-81, 84), (44, 52)]):
        m.collider(f"PanelMid{i}", (-115, y, 821), (58, d, 8), "Polymer")
    for i, (y, r, paint) in enumerate([(-11, 19, "Charcoal"), (-152, 29, "Alloy")]):
        m.detail(f"Bezel{i}", ring(r+8, 8, 4).translate((-115, y, 825)), paint)
        m.detail(f"Ring{i}", ring(r+13, 2.4).translate((-115, y, 825)), "Berry")
    for i, (y, label) in enumerate([(-11, "MOVE"), (-152, "DROP")]):
        m.detail(f"Legend{i}", text_solid(label, 9.2).rotate((0, 0, -90)).translate((-172, y, 825)), "Berry")
    m.detail("Meter", plate(-41, -84, 826, 41, 116, 2, 7), "Charcoal")
    m.detail("Counter", plate(-41, -98, 827.3, 30, 50, .6, 3), "Ink")
    m.detail("Credit", text_solid("PLAY", 8).rotate((0, 0, -90)).translate((-41, -52, 827.2)), "Pearl")
    # The black lens covers a six-segment display. After a play the four
    # unlit segments light up to form a zero. The LED geometry stays put.
    for i, y in enumerate((-105, -93)):
        m.detail(f"Play{i}", union(plate(x, y, 827.76, 9, 2.2, .26, 1.)
                                   for x in (-46, -36)), "Digit" if i == 0 else "ExtraSegments")
    m.detail("PlayEnds", union(plate(x, -99, 827.76, 2.2, 11, .26, 1.)
                               for x in (-51, -31)), "ExtraSegments")
    screws(m, "ConsoleScrews", [(x, y, 825) for x in (-177, -19) for y in (-229, 63)],
           "Steel", "Charcoal", radius=3.4)
    m.detail("Logo", place(text_solid("PLUSH CLUB", 15, .16), (-196, -83, 758), "-x"), "Ivory")


def cabinet():
    m = finish()
    casework(m)
    mains(m)
    glasshouse(m)
    console(m)
    m.export(NOTES+["Floor-loaded cabinet. Five-millimetre safety glass, a padded deck with a separate chute,",
                    "rear prize shelf, and low push-in collection hatch. Glazing uses approximate transmission."], REFS)
