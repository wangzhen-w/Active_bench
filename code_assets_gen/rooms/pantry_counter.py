"""Stainless drainboard, dishes, wiring and countertop fittings."""

from math import cos, pi, sin

from manifold3d import Manifold

from code_assets_gen.curves import tube
from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import face, plate
from .geometry import blank, pin


def dish_rack(g):
    """The feet of the rack sit on the counter. Sloping plates rest in individual wire dividers."""
    g.part("satin_steel", plate(0, 0, 6, 340, 447, 12, 24, 1.5))
    rim = plate(0, 0, 16, 338, 445, 10, 23) - plate(0, 0, 16, 330, 437, 16, 19)
    g.part("satin_steel", rim)
    for side in (-1, 1):
        for sign in (-1, 1):
            g.cyl("satin_steel", side*149, sign*204, 59, 4, 94, sides=12)
        for z in (38, 106):
            g.cyl("satin_steel", side*149, 0, z, 4, 408, "y", sides=12)
            g.cyl("satin_steel", 0, side*204, z, 4, 298, "x", sides=12)
    for y in range(-176, 66, 60):
        # Each hoop has two straight legs and a rounded top bend.
        for x in (-72, 72):
            path = [(x, y-5, 12), (x, y, 59), (x, y+8, 106),
                    (x, y+12, 112), (x, y+17, 106), (x, y+12, 57), (x, y+7, 12)]
            g.part("satin_steel", tube(path, 3, steps=28, sides=8))
    dish = lathe([(0, 0), (58, 0), (61, 2), (61, 6), (80, 8), (117, 21),
                  (118, 24), (116, 26), (82, 14), (56, 10), (0, 10)], 52)
    for i, colour in enumerate(("glazed_stoneware", "glazed_stoneware", "Cobalt", "glazed_stoneware")):
        angle = [78, 78, 80, 77][i]
        shape = dish.rotate((angle, 0, 0))
        z = 12 - shape.bounding_box()[2]
        g.part(colour, shape.translate((0, -120+i*60, z)))
        if i != 2:
            line = lathe([(108, 23.2), (111, 24.25), (111, 24.75), (108, 23.7)], 48)
            g.part("Cobalt", line.rotate((angle, 0, 0)).translate((0, -120+i*60, z)), contact=False)
    glass = lathe([(0, 116), (29, 116), (32, 113), (38, 12), (35, 12),
                   (28, 106), (26, 108), (0, 108)], 40)
    for x in (-10, 86):
        g.part("clear_glass", glass.translate((x, 150, 0)))
    holder = lathe([(0, 12), (38, 12), (42, 16), (42, 123), (38, 123),
                    (38, 19), (0, 19)], 32)
    g.part("Ink", holder.translate((-102, 150, 0)))
    for i, yaw in enumerate((0, 73, 144, 238, 312)):
        pos = g.local(-102, 150, 19, yaw)
        h, tilt = 156+7*i, 12+3*(i % 2)
        spoon = pin(3.6, h, 12).translate((0, 0, h/2))
        cap = Manifold.sphere(18, 20).scale((1, .22, 1.52)).translate((0, 0, h+21))
        pos.part("satin_steel", (spoon+cap).rotate((-tilt, 0, 0)))


def utensils(g):
    """Three turned wooden handles, a spoon, straight spatula and a wire balloon whisk."""
    crock = lathe([(0, 0), (57, 0), (63, 6), (70, 164), (71, 169), (67, 173),
                   (62, 171), (58, 159), (52, 9), (0, 9)], 48)
    g.part("glazed_stoneware", crock)
    for z in (138, 147):
        band = lathe([(66, z), (70, z), (70, z+3), (66, z+3)], 48)
        g.part("Cobalt", band, contact=False)
    for j, yaw in enumerate((16, 135, 283)):
        tool = g.local(0, 0, 10, yaw)
        tilt = (-16, -12, -17)[j]
        handle = lathe([(0, 0), (7, 0), (11, 8), (10, 150), (8, 225), (0, 228)], 16)
        tool.part(("ash", "walnut", "walnut")[j], handle.rotate((tilt, 0, 0)))
        if j == 0:
            bowl = Manifold.sphere(38, 28).scale((1, .45, 1.56))
            scoop = bowl - bowl.translate((0, -7, 3)).scale((.90, 1., .94))
            tool.part("ash", scoop.translate((0, 6, 266)).rotate((tilt, 0, 0)))
        elif j == 1:
            blade = Manifold.batch_hull([blank(18, 14, 16, 3).translate((0, 0, 224)),
                                         blank(72, 6, 55, 2).translate((0, 0, 288))])
            tool.part("walnut", blade.rotate((tilt, 0, 0)))
        else:
            for angle in range(0, 180, 30):
                wire = tube([(0,-6,222), (0,-13,252), (0,-35,307), (0,-30,341),
                             (0,0,356), (0,30,341), (0,35,307), (0,13,252), (0,6,222)],
                            1.6, steps=32, sides=6)
                tool.part("satin_steel", wire.rotate((0, 0, angle)).rotate((tilt, 0, 0)))


def outlet(g, plugged):
    """A double outlet centred on the tile or wall plane. Local X=0 on its face."""
    g.part("cream_enamel", face(-6, 0, 0, 12, 160, 83, 8, 2))
    for y in (-36, 36):
        g.cyl("satin_metal", -13, y, 0, 26, 2, "x")
        g.cyl("Chalk", -14.5, y, 0, 23, 1, "x")
        for dy in (-9, 9):
            g.cyl("dark_steel", -15.4, y+dy, 0, 3.5, .8, "x", sides=10, contact=False)
    if plugged:
        g.cyl("graphite_plastic", -35, 36, 0, 22, 40, "x")
        g.cyl("charcoal_rubber", -66, 36, 0, 10, 22, "x")


def sink_fittings(room):
    # Small fittings on the taps and the drainboard.
    g = room.group("Sink")
    for z, radius, finish in ((903, 34, "charcoal_rubber"), (918, 29, "satin_steel"),
                              (989, 24, "dark_steel"), (1004, 25, "satin_steel")):
        g.cyl(finish, 2200, 410, z, radius, 3, sides=32, contact=False)
    g.cyl("satin_steel", 1986, 410, 1082, 15, 14)
    g.cyl("satin_steel", 1986, 410, 1066, 15, 4)
    g.box("cream_enamel", 2184, 371, 989, 3, 16, 6, 1, contact=False)
    g.cyl("Paprika", 2182, 367, 989, 2, 2, "x", contact=False)
    g.cyl("Cobalt", 2182, 375, 989, 2, 2, "x", contact=False)
    g = room.group("Crockery")
    dish_rack(g.local(1921, 1008, 900))
    utensils(g.local(2115, -402, 900, -13))
    outlet(g.local(2266, 1682, 1013), True)
    outlet(g.local(2266, -875, 1013), False)
    lead = [(2190, 1718, 1013), (2164, 1718, 1005), (2151, 1730, 950),
            (2125, 1789, 914), (2055, 1836, 907), (1978, 1804, 909), (1963, 1788, 912)]
    g.part("charcoal_rubber", tube(lead, 4.5))
    # Sponge on a slotted porcelain rest in front of the pump.
    g.part("glazed_stoneware", plate(1860, -159, 907, 102, 166, 14, 32, 5))
    sponge = g.local(1860, -159, 914, -8)
    sponge.part("Ochre", plate(0, 0, 13, 78, 124, 26, 10, 4))
    sponge.part("GreenPad", plate(0, 0, 28, 78, 124, 5, 10, 1))
    for z in (1054, 1059):
        g.cyl("dark_steel", 2114, -161, z, 18.7, 1, sides=28, contact=False)
    g.cyl("Brass", 2114, -97, 1077, 5, 10, sides=16)
    g.box("glazed_stoneware", 2074, -161, 962, 3, 36, 55, 1, contact=False)
    g.label("Ink", "SOAP", 2072.3, -161, 963, 8)


def espresso(g):
    """Pressure dial, indicators and cup warmer on top of the coffee machine."""
    for i in range(27):
        a = (i-13)*pi/16
        r = 22 if i % 4 == 1 else 26
        g.rod("charcoal_metal", (-202.4, r*sin(a), 311+r*cos(a)),
              (-202.4, 30*sin(a), 311+30*cos(a)), .84, sides=6, contact=False)
    g.cyl("charcoal_metal", -204, 0, 311, 3, 4, "x", sides=12, contact=False)
    for side in (-1, 1):
        g.cyl("walnut", -211, side*101, 313, 16, 20, "x")
        g.box("Brass", -222, side*101, 322, 2, 2, 12, contact=False)
        g.cyl("satin_steel", -189, side*55, 344, 6, 6, "x", sides=16, contact=False)
        g.cyl("Paprika" if side < 0 else "GreenPad", -193, side*55, 344, 4, 2, "x", contact=False)
        g.cyl("satin_steel", 0, side*134, 409, 4, 291, "x")
        for x in (-142, 142):
            g.cyl("satin_steel", x, side*134, 395, 4, 27)
    g.cyl("walnut", -218, 0, 236, 15, 72, "x")
    g.cyl("satin_steel", -172, 0, 236, 15, 20, "x")
    for y in (-54, 54):
        cup = lathe([(0, 62), (23, 62), (28, 57), (39, 17), (42, 0), (38, 0),
                     (27, 32), (21, 54), (0, 54)], 36)
        g.part("glazed_stoneware", cup.translate((68, y, 382)))
    g.cyl("walnut", -84, 0, 110, 38, 4, sides=28)
    outlet(g.local(282, -85, 124), True)
    g.part("black_rubber", tube([(207,-49,124), (193,-75,119), (205,-129,68), (209,-156,15),
                                 (180,-186,10), (149,-165,25), (153,-139,32)], 4, steps=32))


def coffee_service(g):
    """A coffee canister, nested saucers, tamper and steaming pitcher beside the machine."""
    g.part("walnut", plate(0, 0, 7, 330, 357, 14, 23, 4))
    rim = plate(0, 0, 21, 330, 357, 14, 23, 2) - plate(0, 0, 21, 314, 341, 25, 16)
    g.part("walnut", rim)
    g.part("Linen", plate(0, 0, 15.5, 313, 340, 3, 15, 1))
    canister(g.local(72, 74, 17, -14), 172, "Cobalt", "COFFEE")
    saucer = lathe([(0, 0), (30, 0), (33, 4), (48, 7), (67, 15), (68, 18), (66, 20),
                    (47, 12), (32, 8), (0, 8)], 40)
    line = lathe([(61, 17.6), (63, 18.4), (63, 19.2), (61, 18.4)], 40)
    for i, x in enumerate((-78, -76, -79, -77)):
        shift = (x, 76-i*1.5, 17+8*i)
        g.part("glazed_stoneware", saucer.translate(shift))
        g.part("Cobalt", line.translate(shift), contact=False)
    tamper = g.local(-77, -77, 17)
    tamper.cyl("black_rubber", 0, 0, 2, 39, 4, sides=40)
    tamper.cyl("satin_steel", 0, 0, 14, 29, 20, sides=40)
    grip = lathe([(0, 24), (17, 24), (17, 33), (13, 43), (14, 51),
                  (23, 65), (24, 73), (19, 80), (0, 82)], 32)
    tamper.part("walnut", grip)
    tamper.cyl("Brass", 0, 0, 27, 18, 5, sides=32, contact=False)
    jug = g.local(62, -67, 17, -14)
    pitcher = lathe([(0, 0), (49, 0), (52, 5), (49, 43), (43, 84), (45, 103),
                     (43, 104), (41, 84), (47, 43), (50, 5), (0, 3)], 48)

    def spout(p):
        # Pull out the thin rim in front of the handle.
        x, y, z = p
        t = max(0., (z-67)/37) * max(0., 1-abs(y)/24) if x < 0 else 0
        return x-14*t, y, z+6*t

    jug.part("satin_steel", pitcher.warp(spout))
    handle = tube([(0, -43, 90), (0, -67, 94), (0, -77, 83), (0, -78, 44),
                   (0, -65, 29), (0, -49, 30)], 3.6, steps=28)
    jug.part("satin_steel", handle.scale((2, 1, 1)))


def canister(g, height, finish, title):
    """Stoneware with a shoulder and gasket, a wooden lid, and lettering curved with the body."""
    from code_assets_gen.objects.craft import front_print
    import numpy as np

    h = height
    profile = [(0, 0), (62, 0), (68, 3), (75, 9), (77, 17), (77, h-26),
               (76, h-17), (73, h-12), (68, h-7), (68, h), (0, h)]
    g.part(finish, lathe(profile, 56))
    g.cyl("gray_rubber", 0, 0, h+1.5, 68, 3, sides=48)
    lid = lathe([(0, 3), (73, 3), (78, 8), (78, 17), (74, 21), (0, 21)], 48)
    g.part("ash", lid.translate((0, 0, h)))
    g.cyl("Brass", 0, 0, h+26, 10, 10)
    g.cyl("Brass", 0, 0, h+33, 15, 5)
    for z in (24, h-33):
        band = lathe([(76, z), (77.5, z), (77.5, z+1.8), (76, z+1.8)], 56)
        g.part("Brass", band, contact=False)

    def wrap(vertices):
        a = vertices[:, 1]/77
        return np.stack([(vertices[:, 0]-77.2)*np.cos(a), 77.2*np.sin(a), vertices[:, 2]], axis=1)

    text = front_print(title, 17, (0, 0, h*.47), depth=.4).rotate((0, 0, -90)).warp_batch(wrap)
    g.part("Ink" if finish != "Cobalt" else "cream_enamel", text, contact=False)


def freezer(g):
    """Continuous gasket, escutcheons, hinge covers and a small pressed faceplate."""
    for low, high in ((130, 661), (669, 1880)):
        z = (low+high)/2
        gasket = face(-320, 0, z, 10, 791, high-low-12, 31, 1)
        g.part("gray_rubber", gasket)
        handle_z = low+296 if low > 600 else high-175
        for dz in (-119, 119):
            g.cyl("Brass", -405, 318, handle_z+dz, 17, 8, "x")
            g.cyl("satin_steel", -416, 318, handle_z+dz, 10, 14, "x")
        for sign in (-1, 1):
            g.cyl("satin_steel", -431, 318, handle_z+sign*119, 9, 28)
        g.cyl("walnut", -431, 318, handle_z, 11, 208)
    for z in (123, 664, 1885):
        g.box("satin_metal", -324, -335, z, 116, 48, 13, 3)
        g.cyl("satin_steel", -362, -335, z, 13, 29)
    g.part("Ink", face(-404, 0, 1734, 2.5, 175, 34, 6, .6), contact=False)
    g.label("Chalk", "F R O S T    F R E E", -405.6, 0, 1734, 11)
    for i, y in enumerate((-182, 15)):
        g.cyl("Brass", -421, y, 1428-54*i, 14, 2, "x", contact=False)
        g.cyl("walnut", -424, y, 1428-54*i, 11, 5, "x", contact=False)
