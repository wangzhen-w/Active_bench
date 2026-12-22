"""A floor-standing exhibition wall, a print and two independent load-bearing hooks."""

from math import atan2, degrees, hypot, pi, sin

from manifold3d import CrossSection, FillRule
from pxr import Gf, UsdPhysics

from .craft import ESTIMATES, STEEL, smooth_turns
from .instrument_parts import Assembly, MATERIALS, STOCK, disk, link, prism
from .model import Model, box, face, plate, shaft, union
from .printmaking import overprint, polygon, stroke
from .trim import place, screws, surround


FOLDER = "gallery_partition"


def bevelled_rail(m, name, center, size, material, radius, bevel):
    """The bottom rail passes over the retaining strip during the lift."""
    body = plate(*center, *size, radius, bevel)
    m.part(name, body, material)
    m.convex_collider(name, body, material)


def partition():
    m = link(FOLDER, "Frame", ("Iron", "Steel", "Rubber"), brushed=True)
    m.material("Ash", (.58, .364, .192), .44, 0, 670, (.59, .43))
    m.material("Linen", (.61, .572, .467), .91, 0, 580, (.58, .42))
    m.finish(["Ash"], tile_mm=235, pattern="wood")
    m.finish(["Linen"], tile_mm=106, pattern="linen")

    for i, y in enumerate((-302, 302)):
        for j, x in enumerate((-175, 219)):
            pad = disk(x, y, 5, 23, 10)
            m.part(f"Pad{i}{j}", pad, "Rubber")
            m.convex_collider(f"Pad{i}{j}", pad, "Rubber")
        prism(m, f"Runner{i}", (22, y, 19), (478, 58, 18), "Steel", 15, 3)
        prism(m, f"Socket{i}", (22, y, 54), (60, 86, 52), "Iron", 6, 1)
        screws(m, f"Anchors{i}", [(x, y, 28) for x in (-176, -31, 75, 219)], "Steel", "Iron", radius=5.)
    # A hollow, fabric-faced panel. The rear skin closes the rail cavity.
    panel = box(22, 0, 775, 44, 748, 1354)
    m.part("Panel", panel - box(22, 0, 775, 32, 748, 1354), "Linen")
    m.collider("Panel", (22, 0, 775), (44, 748, 1354), "Linen")
    for i, s in enumerate((-1, 1)):
        prism(m, f"Stile{i}", (22, s*383, 775), (46, 18, 1354), "Ash", 3)
        prism(m, f"End{i}", (22, 0, 775+s*686), (46, 784, 18), "Ash", 3, 1)
        prism(m, f"Backer{i}", (22, 0, 958+s*172), (32, 748, 65), "Ash")
        m.detail(f"Rebate{i}", box(-1.07, 378.4*s, 775, .16, 1.55, 1352), "Iron")
        screws(m, f"PanelPins{i}", [(-1., 383*s, z) for z in (120, 765, 1430)],
               "Steel", "Iron", side="-x", radius=2.7)
    # The shelf has a shallow groove for displaying an upright print.
    prism(m, "Ledge", (-81, 0, 786), (162, 622, 18), "Ash", 5, 1.4)
    for i, x in enumerate((-144, -104)):
        bevelled_rail(m, f"Strip{i}", (x, 0, 801), (7, 622, 12), "Ash", 2, .7)
    for i, y in enumerate((-252, 252)):
        prism(m, f"Support{i}", (-55, y, 774), (110, 27, 6), "Iron", 3, .8)
        prism(m, f"Bracket{i}", (-3, y, 729), (6, 27, 84), "Iron", 1.4)
        screws(m, f"AnchorBolts{i}", [(-6., y, z) for z in (702, 752)], "Steel", "Rubber", side="-x", radius=3.4)
    m.detail("Ply", union(box(-162.11, 0, z, .22, 607, 1.25) for z in (781, 791)), "Iron")
    screws(m, "StripBolts", [(x, y, 807) for x in (-144, -104) for y in (-281, 281)],
           "Steel", "Iron", radius=1.85)
    smooth_turns(m, "Runner0", "Runner1", "Socket0", "Socket1", "Stile0", "Stile1", "Ledge")
    m.export(["Freestanding linen-faced partition. Hollow between 6 mm skins with timber fixing rails.",
              "Assumed ash density 670 kg/m³, fibreboard with linen facing 580 kg/m³.",
              "The panel contact hull includes the inaccessible core.", ESTIMATES], STOCK)


def hook():
    m = link(FOLDER, "Hook", ("Brass", "Steel"))
    m.finish(["Brass", "Steel"], tile_mm=32, pattern="brushed")
    plate = face(-1.5, 0, 0, 3, 18, 48, 7, .45)
    seats, screws = [], []
    for z in (-16, 16):
        seat = shaft(-1.95, 0, z, 3.7, 2.1)
        seats.append(seat)
        screws.append(seat - box(-3, 0, z, 1.35, 7.6, 1))
    m.part("Plate", plate - union(seats), "Brass")
    m.part("Fixings", union(screws), "Steel")
    m.coating("Recess", (.049, .041, .034), .56, .46)
    m.detail("SlotBeds", union(box(-2.347, 0, z, .044, 6.82, .93) for z in (-16, 16)), "Recess")
    m.collider("Plate", (-1.5, 0, 0), (3, 18, 48), "Brass")
    # Keep three distinct contact surfaces. A convex hull would close the throat.
    prism(m, "Seat", (-12.25, 0, -2), (18.5, 12, 4), "Brass", 1, .3)
    prism(m, "Lip", (-20, 0, 3.5), (3, 12, 7), "Brass", 1, .4)
    m.frame("Saddle", (-11.5, 0, 0))
    smooth_turns(m, "Plate", "Fixings")
    m.export(["Double-screw brass picture hook with a 15.5 mm open throat.", ESTIMATES], STOCK)


def wall():
    partition()
    hook()
    a = Assembly(FOLDER, "GalleryPartition")
    stand = a.body("Frame")
    for side, y in (("Left", 111), ("Right", -111)):
        bracket = a.body(side+"Hook", (0, y, 1130), source="Hook")
        screw = UsdPhysics.FixedJoint.Define(a.stage, a.root.GetPath().AppendChild(side+"Screw"))
        screw.CreateBody0Rel().SetTargets([stand.GetPath()])
        screw.CreateBody1Rel().SetTargets([bracket.GetPath()])
        screw.CreateLocalPos0Attr(Gf.Vec3f(0, y*.001, 1.13))
    a.save(["Both hooks are screwed to the movable wall. The print remains a separate free body."], [])


def citrus(m):
    """Block print in a cream mount. Clip each flat colour to its exposed region."""
    def square(x, y, w, h):
        return CrossSection.square((w, h), True).translate((x, y))

    def oval(x, y, a, b):
        return CrossSection.circle(1., circular_segments=72).scale((a, b)).translate((x, y))

    def shape(*v):
        return CrossSection([list(v)], FillRule.EvenOdd)

    def stem(x, y, u, v, thickness):
        angle = degrees(atan2(v-y, u-x))
        return square(0, 0, hypot(v-y, u-x)+1, thickness).rotate(angle).translate(((x+u)/2, (y+v)/2))

    inks = dict(Ivory=(.91, .836, .68), Rose=(.72, .351, .223), Honey=(.97, .612, .183),
                Night=(.022, .053, .093), Lagoon=(.03, .209, .249), Ochre=(.9, .196, .015),
                Moss=(.139, .284, .118), Spruce=(.014, .109, .057), Clay=(.42, .108, .05))
    for name, colour in inks.items():
        m.material(name, colour, .93, 0, 720)
    m.finish(inks, tile_mm=125., pattern="linocut")
    region = square(0, 0, 308, 186)
    strokes = [
        ("Ivory", region), ("Rose", oval(-74, 14, 65, 65) + square(-74, -28, 130, 84)),
        ("Honey", oval(-101, 39, 19, 19)),
        ("Clay", square(0, -75, 310, 55)), ("Night", oval(24, -72, 77, 9)),
    ]
    limbs = [[(-22, -39), (-29, 13), (-74, 31), (-92, 25)],
             [(-24, -26), (-11, 25), (-29, 54), (-67, 60)],
             [(-21, -23), (12, 15), (40, 47), (48, 71)],
             [(17, 20), (62, 18), (96, 39), (122, 37)]]
    for limb in limbs:
        for i, (a, b) in enumerate(zip(limb, limb[1:])):
            strokes.append(("Spruce", stem(*a, *b, 2.7-.55*i)))
    veins = CrossSection()
    for i, (x, y, length, angle) in enumerate([
        (-77, 30, 35, 203), (-48, 21, 28, 236), (-34, 16, 44, 151),
        (-45, 57, 34, 145), (-27, 53, 30, 115), (-14, 31, 35, 79),
        (2, 3, 33, 18), (26, 31, 46, 116), (40, 46, 40, 37), (47, 68, 22, 77),
        (49, 18, 41, 32), (88, 34, 43, 64), (97, 39, 39, 23), (114, 38, 32, -34),
        (80, 29, 35, -26), (62, 18, 35, -65), (40, 18, 28, -126),
    ]):
        tip = [(length*j/18, length*.212*sin(pi*j/18)) for j in range(19)]
        base = [(x, -.76*y) for x, y in tip[1:-1]]
        leaf = shape(*tip, *reversed(base)).rotate(angle).translate((x, y))
        strokes.append(("Moss" if i % 3 == 1 else "Spruce", leaf))
        detail = polygon((.1*length, 0), (.46*length, .95), (.88*length, .1), (.41*length, -.39))
        for u in (.32, .49, .65):
            detail += stroke(.59, (u*length, 0), ((u+.11)*length, .12*length))
        veins += detail.rotate(angle).translate((x, y))
    shadow, highlights = CrossSection(), CrossSection()
    for x, y, r in ((-90, 10, 16), (-59, 46, 13), (17, 48, 15), (80, 11, 18), (68, -55, 16)):
        fruit = oval(x, y, r, r*.97)
        veins -= fruit
        shadow += fruit - oval(x-r*.19, y+r*.23, 1.07*r, 1.04*r)
        for dx, dy in ((.58, .12), (.43, -.16), (.25, -.43), (.68, -.11), (.21, -.59)):
            shadow += oval(x+dx*r, y+dy*r, .78, .63)
        highlights += oval(x-.62*r, y+.22*r, .93, 1.79)
        strokes.extend([("Ochre", oval(x, y, r, r*.97)),
                        ("Honey", oval(x-r*.43, y+r*.44, r*.15, r*.1)),
                        ("Spruce", oval(x, y+r*.91, 3, 1.25))])
    jug = (oval(-21, -45, 32, 32) + square(-21, -20, 32, 32)) - square(-21, -86, 68, 31)
    handle = oval(8, -28, 18, 19) - oval(8, -28, 12, 13)
    strokes.extend([("Night", handle), ("Lagoon", jug),
                    ("Night", square(-21, -6, 35, 5)), ("Night", square(-21, -71, 34, 5))])
    for i in range(-2, 3):
        strokes.append(("Ivory", oval(-21+i*10, -44, 1.65, 12)))
    veins -= jug + handle
    for i, (colour, stamp) in enumerate(reversed(strokes)):
        visible = region ^ stamp
        if not visible.is_empty():
            solid = visible.extrude(.19).rotate((90, 0, -90)).translate((-10, 0, 0))
            m.part(f"Print{i}", solid, colour)
            region -= visible
    jug_shadow = (jug - jug.translate((-6, 3))) - square(-21, -71, 34, 5)
    lanes = CrossSection()
    for i in range(4):
        lanes += stroke(.92, (-151, -55-i*5), (-75+i*7, -55-i*5))
        lanes += stroke(.69, (96+i*4, -67-i*5), (148-i*8, -67-i*5))
    overprint(m, [("Honey", veins), ("Clay", shadow), ("Rose", lanes),
                  ("Ivory", highlights), ("Night", jug_shadow)], (308, 186), x=-10.19)


def handholds(m):
    """Short carrying lugs screwed to the stiles of the travelling display."""
    def piece(name, centre, size, shape, material):
        m.part(name, shape, material, "Grips")
        m.collider(name, centre, size, material, "Grips")

    for side, sign in (("Left", 1), ("Right", -1)):
        pos = (0, 186.5*sign, 0)
        base = plate(0, 0, 0, 27, 44, 3, 5, .6).rotate((90, 0, 0)).translate(pos)
        screws = []
        for z in (-15, 15):
            head = disk(0, 0, 0, 3.3, 1.4).rotate((90, 0, 0)).translate((0, 188.7*sign, z))
            screws.append(head - box(0, 189.3*sign, z, 7, 1.1, .9))
        piece(side+"Plate", pos, (27, 3, 44), base, "Brass")
        m.part(side+"Screws", union(screws), "Steel", "Grips")
        # Separate cork pads form the opposed bearing surfaces of each handle.
        pos, size = (0, 206*sign, 0), (26, 36, 15)
        piece(side+"Pull", pos, size, plate(*pos, *size, 4, 1.8), "Beech")
        for label, z in (("Top", 8.25), ("Bottom", -8.25)):
            pos, size = (0, 206*sign, z), (21, 29, 1.5)
            piece(side+label, pos, size, plate(*pos, *size, 3, .25), "Cork")
        m.frame("Grips/"+side, (0, 206*sign, 0))


def print_frame():
    m = Model("framed_botanical", "FramedBotanical")
    m.material("Pine", (.206, .094, .038), .51, 0, 490, (.69, .54))
    m.material("Mount", (.801, .759, .637), .85, 0, 640, (.55, .42))
    m.material("Felt", (.152, .125, .091), .9, 0, 260, (.56, .44))
    m.material("Steel", *MATERIALS["Steel"])
    m.material("Brass", *MATERIALS["Brass"])
    m.material("Beech", (.69, .344, .093), .48, 0., 685, (.64, .46))
    m.material("Cork", (.224, .118, .05), .85, 0., 235, (.8, .64))
    m.finish(["Pine", "Beech"], tile_mm=136, pattern="wood")
    m.finish(["Felt"], tile_mm=79, pattern="felt")
    m.finish(["Mount"], tile_mm=86, pattern="paper")
    m.finish(["Cork"], tile_mm=45, pattern="cork")
    m.finish(["Steel", "Brass"], tile_mm=38, pattern="brushed")
    for i, s in enumerate((-1, 1)):
        bevelled_rail(m, f"Stile{i}", (0, 179*s, 0), (30, 12, 248), "Pine", 1.2, .7)
        bevelled_rail(m, f"Rail{i}", (0, 0, 118*s), (30, 346, 12), "Pine", 1.2, .7)
        prism(m, f"Batten{i}", (9, 0, 95*s), (12, 346, 34), "Pine", .9)
        foot = shaft(24, 111*s, -93, 9, 18)
        pad = shaft(35.25, 111*s, -93, 9, 4.5)
        m.part(f"Foot{i}", foot, "Pine")
        m.part(f"Pad{i}", pad, "Felt")
        m.convex_collider(f"Foot{i}", foot, "Pine")
        # The lower edge swings towards the wall on release.
        m.convex_collider(f"Pad{i}", pad, "Felt", contact_offset_mm=.5)
    mat = box(-10.5, 0, 0, 1, 346, 224) - box(-10.5, 0, 0, 2, 308, 186)
    m.part("Mat", mat + box(-9.45, 0, 0, 1.1, 346, 224), "Mount")
    m.collider("Art", (-9.95, 0, 0), (2.1, 346, 224), "Mount")
    m.detail("Liner", place(surround(345., 223., 1.42, 2.14, 1.27), (-11, 0, 0), "-x"), "Brass")
    m.detail("Recess", place(surround(341.1, 219.1, 1., 1.04, .36), (-11, 0, 0), "-x"), "Felt")
    m.detail("Rule", place(surround(316, 194, .83, .48), (-11, 0, 0), "-x"), "Pine")
    m.detail("FaceTrim", union(box(-15.11, s*179, 0, .22, .94, 235.8) +
                               box(-15.11, 0, s*118, .22, 343.1, .94) for s in (-1, 1)), "Beech")
    citrus(m)
    handholds(m)
    smooth_turns(m, "Rail0", "Rail1", "Stile0", "Stile1", "Foot0", "Foot1", "LeftPull", "RightPull")

    # Two pressed steel bridges on the back. Their lower faces bear on the
    # hook seats. A real opening is left for the upturned hook tips.
    for side, y in (("Left", 111), ("Right", -111)):
        beam = box(28, y, 95, 2.4, 36, 10)
        m.collider(side+"Beam", (28, y, 95), (2.4, 36, 10), "Steel", "Hardware")
        for i, s in enumerate((-1, 1)):
            pos = (20.9, y+16*s, 95)
            beam += box(*pos, 11.8, 4, 10)
            m.collider(f"{side}Return{i}", pos, (11.8, 4, 10), "Steel", "Hardware")
            flange = face(16, y+23*s, 95, 2, 10, 10, 2)
            beam += flange + shaft(17.6, y+23*s, 95, 2.5, 1.2)
            m.collider(f"{side}Tab{i}", (16.6, y+23*s, 95), (3.2, 10, 10), "Steel", "Hardware")
        m.part(side+"Bridge", beam, "Steel", "Hardware")
        m.frame("Hardware/"+side, (28, y, 90))
    fittings = {side+key: {"Hardware": (0, y, 0), "Grips": (0, 0, z)}
                for side, y in (("Left", 12), ("Right", -12))
                for key, z in zip("ABCD", (0, 18, 36, 54))}
    m.export(["370 × 248 mm pine print frame with two offset steel hangers and a cream mount.",
              "Pine, board, print and felt densities assumed 490, 640, 720 and 260 kg/m³.",
              "Detachable beech carrying lugs with two cork faces each (685 and 235 kg/m³ assumed).",
              "The print and backing share a thin contact hull. The steel bridges have open throats.",
              ESTIMATES], [STEEL, *STOCK], fittings, variant_set="Hangers")


def build():
    wall()
    print_frame()


if __name__ == "__main__":
    build()
