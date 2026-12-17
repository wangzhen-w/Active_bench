"""A residential galley with a window sink, fitted cabinetry and breakfast crockery."""

from math import cos, pi, sin

from manifold3d import CrossSection, FillRule, Manifold

from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import face, plate
from .architecture import Window, louvres, pull, shell, wall
from .geometry import Room, blank, pin


def structure(room):
    shell(room, 2280, 2450)
    trim = "ivory_paint"
    wall(room, 0, 2280, 2450, skirting=trim, windows=(Window(410, 1620, 1110, 2450, 3, 1, trim),))
    wall(room, 90, 2450, 2280, skirting=trim, windows=(Window(1400, 1240, 825, 2380, 2, 2, trim),))
    wall(room, 180, 2280, 2450, skirting=trim, door=(1270, 960, 2120, "white_oak"))
    wall(room, -90, 2450, 2280, skirting=trim, windows=(Window(-280, 3220, 255, 2520, 4, 2, trim),))
    ceiling = room.group("Cornice")
    for side in (-1, 1):
        for z, span, h in ((2778, 22, 72), (2823, 44, 18), (2841, 67, 18)):
            ceiling.box(trim, side*(2280-span/2), 0, z, span, 4900, h, 2)
            ceiling.box(trim, 0, side*(2450-span/2), z, 4560-2*span, span, h, 2)

    # Pleated curtains collect to either side of the broad garden window.
    g = room.group("Curtains", -90)
    g.cyl("Brass", 2290, -280, 2615, 13, 3800, "y")
    for side in (-1, 1):
        y = -280+side*1660
        g.cyl("Brass", 2370, y, 2615, 9, 160, "x")
        g.cyl("Brass", 2290, -280+side*1912, 2615, 21, 24, "y")
        wave = [(2290+33*sin(i*pi/5), y+(i-35)*6) for i in range(71)]
        fabric = CrossSection([[(x+5, p) for x, p in wave]+wave[::-1]])
        g.part("Linen", fabric.extrude(2537).translate((0, 0, 45)))
        for i in range(8):
            loop = pin(30, 8, 24) - pin(23, 12, 24)
            # Offset the rings down by the clearance so their inner rims rest on the pole.
            g.part("Brass", loop.rotate((90, 0, 0)).translate((2290, y+60*(i-3.5), 2605)))


def runner(room):
    """Low-pile runner in the toe space with a woven border and chevrons."""
    g = room.group("Runner", origin=(1586, 390, 0))
    g.box("Madder", 0, 0, 3, 360, 3140, 6, 2)
    for s in (-1, 1):
        for x, w in ((162, 6), (128, 12), (106, 4)):
            g.box("Linen", s*x, 0, 6.15, w, 3052, .3, contact=False)
        for y in (1541, 1490, 1455):
            g.box("Linen", 0, s*y, 6.15, 200, 8, .3, contact=False)
        for y in range(-1320, 1321, 220):
            stitch = blank(106, 12, .3, 0).rotate((0, 0, 37*s))
            g.part("Linen", stitch.translate((s*44, y, 6.15)), contact=False)


def front(g, y1, y2, z1, z2, handle):
    """Recessed Shaker panel set behind rails and stiles."""
    y, z = (y1+y2)/2, (z1+z2)/2
    w, h = y2-y1-5, z2-z1-5
    rail = min(62, h/4)
    for side in (-1, 1):
        g.box("Chalk", 1711, y+side*(w-rail)/2, z, 22, rail, h, 3)
        g.box("Chalk", 1711, y, z+side*(h-rail)/2, 22, w-2*rail, rail, 3)
    g.box("Chalk", 1717, y, z, 10, w-2*rail, h-2*rail, 2)
    if handle:
        pull(g, 1700, y+handle*(w-rail)/2, z2-172, 215, finish="Brass", vertical=True)
    else:
        pull(g, 1700, y, z2-rail/2, 182, finish="Brass")


def cabinetry(room):
    g = room.group("Cabinets")
    g.box("walnut", 2018, 390, 47, 480, 3340, 94, 2)
    g.box("Lacquer", 2000, 390, 121, 556, 3340, 54, 3)
    # The upper box has a real void below the counter for the bowl.
    base = blank(556, 3340, 716, 2).translate((2000, 390, 506))
    cavity = blank(476, 762, 238, 0).translate((1968, 410, 764))
    g.part("Lacquer", base-cavity)
    for y in (-1280, 900):
        for low, high in ((94, 406), (406, 682), (682, 864)):
            front(g, y, y+600, low, high, 0)
    for y1, y2, handle in ((-680, -80, 1), (-80, 410, 1), (410, 900, -1), (1500, 2060, -1)):
        front(g, y1, y2, 94, 864, handle)
    for y in (-872, 1652):
        for z in (1508, 1970):
            g.box("white_oak", 2150, y, z, 260, 790, 38, 4)
            for side in (-1, 1):
                yy = y+side*289
                g.box("Brass", 2272, yy, z-85, 16, 29, 132, 3)
                g.rod("Brass", (2264, yy, z-144), (2070, yy, z-19), 7)
    for name, y in (("BreadLight", -872), ("TeaLight", 1652)):
        room.strip(name, 2042, y, 1489, 34, 710, 14, 14800, 3000, "satin_metal")
    # Narrow grout joints on the wet wall, with alternating half-tile courses.
    g.box("plaster", 2277, 390, 986, 6, 3340, 172)
    for row in range(2):
        x0 = -1280
        while x0 < 2060:
            x1 = min(2060, x0+(167 if row and x0 == -1280 else 334))
            g.box("cream_enamel", 2270, (x0+x1)/2, 943+86*row, 8, x1-x0-3, 83, 2)
            x0 = x1

    # Woven tea towel draped over its rail. Both layers turn around the same 14 mm bar.
    pull(g, 1700, -410, 830, 340, finish="Brass")
    bend = [i*pi/16 for i in range(17)]
    outer = [(1680, 514), *[(1670+10*cos(a), 830+10*sin(a)) for a in bend], (1643, 354)]
    inner = [(1646, 354), *[(1670+7*cos(a), 830+7*sin(a)) for a in reversed(bend)], (1677, 514)]
    fold = CrossSection([outer+inner], FillRule.EvenOdd)
    edge = -278
    for width in (16, 4, 7, 11, 188, 11, 7, 4, 16):
        fabric = fold.extrude(width).rotate((90, 0, 0)).translate((0, edge, 0))
        g.part("Madder" if width in (4, 11) else "Linen", fabric)
        edge -= width


def wall_details(room):
    g = room.group("Clock", 90, (-125, 2450, 1670))
    g.cyl("walnut", -23, 0, 0, 188, 46, "x", sides=48)
    g.cyl("cream_enamel", -48, 0, 0, 171, 4, "x", sides=48)
    rim = pin(187, 12, 48) - pin(171, 14, 48)
    g.part("Brass", rim.rotate((0, 90, 0)).translate((-52, 0, 0)))
    for angle in range(0, 360, 30):
        tick = blank(1, 7, 29 if angle % 90 == 0 else 17, 0).translate((-50.5, 0, 144))
        g.part("charcoal_metal", tick.rotate((angle, 0, 0)), contact=False)
    for x, size, angle in ((-53, 96, -61), (-56, 127, 49)):
        hand = blank(2, 8, size+24, 0).translate((x, 0, (size-24)/2))
        g.part("charcoal_metal", hand.rotate((angle, 0, 0)), contact=False)
    g.cyl("Brass", -56, 0, 0, 13, 12, "x")

    g = room.group("ChoppingBoards", origin=(2280, -1757, 0))
    for y, wood in ((-161, "walnut"), (161, "white_oak")):
        if y < 0:
            board = pin(133, 28, 40).rotate((0, 90, 0)).translate((-19, y, 1349))
        else:
            board = face(-19, y, 1309, 28, 250, 367, 32, 4)
        grip = face(-19, y, 1534, 24, 57, 185, 24, 4)
        hole = pin(11, 34, 24).rotate((0, 90, 0)).translate((-19, y, 1598))
        g.part(wood, board+grip-hole)
        g.cyl("Brass", -22, y, 1603, 6, 44, "x")
        g.cyl("Brass", -48, y, 1603, 12, 8, "x")


def sink(room):
    g = room.group("Sink")
    slab = blank(630, 3360, 36, 4).translate((1965, 390, 882))
    g.part("marble", slab - plate(1944, 410, 882, 396, 652, 68, 44))
    basin = plate(1944, 410, 774, 412, 668, 180, 52, 6)
    hollow = plate(1944, 410, 788, 396, 652, 192, 44, 8)
    drain = pin(36, 16, 32).translate((1944, 410, 688))
    g.part("satin_steel", basin-hollow-drain)
    g.cyl("dark_steel", 1944, 410, 687, 36, 6, sides=32)
    g.cyl("satin_steel", 1944, 410, 691, 29, 2, sides=32)
    for i in range(8):
        g.cyl("dark_steel", 1944+20*cos(i*pi/4), 410+20*sin(i*pi/4), 692.2, 3, .4,
              contact=False, sides=10)
    # The faucet neck is swept around the centre of the bend.
    g.cyl("satin_steel", 2200, 410, 909, 31, 18)
    g.cyl("satin_steel", 2200, 410, 962, 23, 88)
    g.cyl("satin_steel", 2200, 410, 1066, 12, 120)
    arch = CrossSection.circle(12, 20).translate((107, 0)).revolve(32, 180)
    g.part("satin_steel", arch.rotate((90, 0, 0)).translate((2093, 410, 1126)))
    g.cyl("satin_steel", 1986, 410, 1100, 12, 52)
    g.cyl("dark_steel", 1986, 410, 1069, 14, 10)
    g.cyl("satin_steel", 2200, 382, 984, 15, 34, "y")
    g.rod("satin_steel", (2200, 365, 984), (2140, 365, 1044), 6)


def kettle(g):
    """Cordless enamel kettle with an arched handle, flared spout and a separate docking plinth."""
    g.cyl("walnut", 0, 0, 10, 121, 20, sides=48)
    g.cyl("satin_steel", 0, 0, 25, 100, 10, sides=48)
    shell = lathe([(0, 30), (92, 30), (101, 39), (102, 68), (96, 137), (89, 188),
                   (79, 209), (71, 213), (64, 213), (64, 202), (0, 202)], 48)
    g.part("Paprika", shell)
    spout = lathe([(32, 0), (33, 5), (17, 94), (14, 94), (28, 3), (28, 0)], 32)
    g.part("satin_steel", spout.rotate((-41, 0, 0)).translate((0, 71, 143)))
    arc = CrossSection.circle(16, 16).translate((64, 0)).revolve(36, 180)
    g.part("graphite_plastic", arc.rotate((0, 90, 180)).translate((0, -90, 126)))
    for z in (62, 190):
        g.cyl("satin_steel", 0, -95, z, 19, 34, "y")
    g.part("satin_steel", lathe([(0, 213), (75, 213), (73, 220), (42, 229), (0, 229)], 40))
    g.cyl("Brass", 0, 0, 236, 10, 14)
    g.cyl("walnut", 0, 0, 247, 25, 12)


def crockery(room):
    g = room.group("Crockery")
    # Stacked pasta dishes, tea mugs and stoppered stoneware jars.
    plate = lathe([(0, 0), (72, 0), (75, 2), (77, 6), (112, 17), (113, 20),
                   (110, 22), (78, 13), (60, 10), (0, 10)], 40)
    for i in range(6):
        g.part("Cobalt" if i in (0, 5) else "cream_enamel", plate.translate((2150, 1477, 1527+i*12)))
    cup = lathe([(0, 0), (33, 0), (39, 4), (43, 89), (42, 91), (39, 91), (35, 8), (0, 8)], 32)
    ear = CrossSection.circle(6, 12).translate((26, 0)).revolve(20, 180).rotate((0, 90, 0))
    for i, y in enumerate((1680, 1836, 1980)):
        mug = g.local(2110 if i else 2145, y, 1527, (8, -10, 12)[i])
        finish = ("Ochre", "cream_enamel", "Cobalt")[i]
        mug.part(finish, cup)
        mug.part(finish, ear.translate((0, 40, 49)))
    for y, h, finish in ((-1104, 246, "cream_enamel"), (-878, 178, "Ochre"), (-637, 192, "Cobalt"),
                         (1350, 224, "Cobalt"), (1586, 148, "cream_enamel"), (1780, 161, "Paprika")):
        z = 1989 if y > 0 else 1527
        jar = lathe([(0, 0), (72, 0), (77, 6), (77, h-8), (71, h), (0, h)], 40)
        g.part(finish, jar.translate((2150, y, z)))
        g.cyl("white_oak", 2150, y, z+h+9, 78, 18, sides=40)
        g.cyl("Brass", 2150, y, z+h+24, 10, 12)
    for i, y in enumerate((-1064, -790)):
        vessel = lathe([(0, 0), (51, 0), (85, 35), (92, 65), (78, 108), (55, 123), (26, 134),
                        (26, 168), (22, 168), (22, 134), (42, 123), (71, 101), (86, 64),
                        (80, 35), (50, 6), (0, 6)], 36)
        g.part("Paprika" if i == 0 else "cream_enamel", vessel.translate((2144, y, 1989)))
    kettle(g.local(1916, 1680, 900, -21))

    # Staved chopping block, bread loaf and a soap bottle next to the sink.
    g.box("ash", 1932, -829, 921, 384, 526, 42, 7)
    g.box("walnut", 1734, -829, 921, 12, 516, 32, 3)
    loaf = lathe([(0, 0), (64, 0), (78, 11), (85, 25), (86, 46), (77, 74),
                  (57, 94), (32, 101), (0, 103)], 40).scale((1, 2.35, 1))
    crumb = loaf.scale((.966, .964, .934)).translate((0, 0, 2))
    # Diagonal scoring cuts through the crust to an ochre crumb.
    scores = Manifold.batch_hull([pin(14, 114, 16).rotate((0, 90, 26)).translate((0, 0, z))
                                  for z in (0, 12)])
    for pos, z in ((-85, 96), (0, 102), (84, 95)):
        loaf -= scores.translate((0, pos, z))
    bread = g.local(1920, -849, 942, 12)
    bread.part("Crust", loaf-crumb)
    bread.part("Wheat", crumb)
    bottle = lathe([(0, 0), (37, 0), (40, 7), (40, 114), (26, 133), (15, 135), (15, 149), (0, 149)])
    g.part("Cobalt", bottle.translate((2114, -161, 900)))
    g.cyl("Brass", 2114, -161, 1055, 18, 12)
    g.cyl("satin_steel", 2114, -161, 1070, 5, 18)
    g.box("Brass", 2114, -132, 1083, 21, 78, 8, 3)


def herbs(g):
    """Tapered ceramic pot. Leaves arch from branching stalks at different inclinations."""
    pot = lathe([(0, 0), (67, 0), (90, 138), (94, 140), (94, 156), (82, 156),
                 (80, 139), (62, 8), (0, 8)], 40)
    g.part("Paprika", pot)
    g.cyl("dark_timber", 0, 0, 134, 79, 8)
    leaf = Manifold.batch_hull([blank(w, 2, 3, 0).translate((0, y, z)) for w, y, z in (
        (2, 0, 0), (44, 20, 8), (49, 42, 9), (39, 57, 7), (2, 80, -7))])
    for i in range(11):
        angle = i*137.5
        shoot = g.local(0, 0, 138, angle)
        d, h = 94-8*i, 133+13*i+(i % 3)*7
        shoot.rod("Fern", (0, d*.29, 0), (0, d, h), 2, sides=8)
        for j in range(4):
            f = 1-.132*j
            yaw = (0, 103, -84, 23)[j]
            orientation = (32-11*j, 18*(-1)**j, yaw)
            p = leaf.rotate(orientation).translate((0, d*(.29+.71*f), h*f))
            shoot.part("Fern" if (i+j) % 2 else "Basil", p)


def refrigerator(room):
    g = room.group("Cooler", 90, (925, 2045, 0))
    for x in (-235, 235):
        for y in (-311, 311):
            g.cyl("black_rubber", x, y, 21, 24, 42)
    g.part("satin_metal", face(20, 0, 965, 670, 808, 1846, 41, 10))
    g.box("charcoal_rubber", -319, 0, 1002, 8, 778, 1750)
    louvres(g, -315, 0, 86, 705, 4, "dark_steel")
    for low, high in ((130, 661), (669, 1880)):
        g.part("Oat", face(-362, 0, (low+high)/2, 78, 804, high-low, 38, 12))
        pull(g, -401, 318, low+296 if low > 600 else high-175, 264, vertical=True, finish="Brass")
    g.box("Brass", -403, 0, 1734, 4, 180, 38, 1)
    for i, y in enumerate((-182, 15)):
        note = blank(1, 131, 160, 0).rotate(((-1)**i*9, 0, 0))
        g.part("paper", note.translate((-401.5, y, 1367-54*i)))
        g.cyl(("Cobalt", "Paprika")[i], -411, y, 1428-54*i, 20, 18, "x")
        for z, span in ((1392, 57), (1378, 67), (1364, 95), (1350, 86), (1336, 84)):
            g.box("graphite_plastic", -402.3, y, z-54*i, .6, span, 3, contact=False)


def coffee_maker(g):
    """Countertop espresso machine with a ceramic cup, grille, group head and steam wand."""
    g.part("graphite_plastic", plate(0, 0, 23, 382, 306, 46, 25, 4))
    g.part("satin_steel", plate(-90, 0, 50, 168, 276, 8, 15, 1))
    for i in range(-7, 8):
        g.box("charcoal_rubber", -90, i*16, 54.3, 125, 5, .6, contact=False)
    g.part("Cobalt", plate(94, 0, 208, 180, 304, 324, 18, 6))
    g.part("Cobalt", plate(-91, 0, 312, 190, 304, 116, 22, 6))
    g.part("satin_steel", plate(-1, 0, 376, 364, 291, 12, 13, 3))
    g.cyl("satin_steel", -84, 0, 239, 55, 30)
    g.cyl("Brass", -84, 0, 220, 39, 8)
    g.cyl("satin_steel", -84, 0, 204, 8, 24)
    g.cyl("black_rubber", -191, 0, 236, 14, 117, "x")
    g.cyl("satin_steel", -193, 0, 311, 41, 14, "x", sides=32)
    g.cyl("cream_enamel", -201, 0, 311, 36, 2, "x", sides=32)
    g.rod("charcoal_metal", (-203, 0, 311), (-203, 13, 333), 2, sides=8)
    for y in (-101, 101):
        g.cyl("Brass", -196, y, 313, 19, 20, "x")
    g.rod("satin_steel", (-67, -108, 254), (-98, -127, 171), 6)
    g.cyl("satin_steel", -98, -127, 139, 7, 64)
    cup = lathe([(0, 54), (30, 54), (33, 59), (44, 111),
                 (45, 122), (42, 122), (31, 80), (25, 62), (0, 62)], 28)
    ear = CrossSection.circle(5, 12).translate((20, 0)).revolve(16, 180)
    g.part("cream_enamel", cup.translate((-84, 0, 0)))
    g.part("cream_enamel", ear.rotate((0, 90, 0)).translate((-84, 38, 90)))


def fruit_bowl(g):
    bowl = lathe([(0, 0), (71, 0), (84, 8), (119, 65),
                  (120, 70), (114, 70), (79, 9), (0, 9)], 40)
    g.part("cream_enamel", bowl)
    for i in range(3):
        angle = 2*pi*i/3
        g.part("Citrus", Manifold.sphere(35.5, 20).translate((42*cos(angle), 42*sin(angle), 44.5)))
    g.part("Paprika", Manifold.sphere(38, 20).translate((0, 0, 104)))
    g.cyl("walnut", 0, 0, 145, 3, 9, sides=8)
    leaf = Manifold.sphere(10, 12).scale((.9, 2.2, .2)).rotate((19, 0, 36))
    g.part("Basil", leaf.translate((-11, 15, 154)))


def dresser(room):
    """Slatted oak buffet with two contrasting cupboard doors and a framed botanical print."""
    g = room.group("Buffet", 180, (-2010, 829, 0))
    for x in (-156, 156):
        for y in (-934, 934):
            g.box("walnut", x, y, 75, 54, 54, 150, 4)
    g.box("walnut", 0, 0, 485, 445, 2096, 670, 6)
    for y in (-757, 757):
        g.box("Cobalt", -234.5, y, 484, 24, 543, 614, 4)
        g.cyl("Brass", -258.5, y*.74, 564, 15, 24, "x")
    for y in range(-455, 456, 35):
        g.box("white_oak", -238, y, 484, 31, 20, 618, 4)
    g.box("ash", -4, 0, 845, 493, 2140, 50, 4)
    for i in (-1, 1):
        y = i*360
        g.box("walnut", 245, y, 1623, 50, 580, 776, 5)
        g.box("paper", 219, y, 1623, 2, 538, 734)
        g.cyl("Ochre" if i == 1 else "Paprika", 217, y, 1725, 168, 2, "x", sides=48, contact=False)
        for side in (-1, 1):
            g.cyl("Cobalt" if i == 1 else "Fern", 215, y+side*110, 1472, 107, 2, "x",
                  sides=40, contact=False)
        g.box("walnut", 213, y, 1476, 2, 22, 302, contact=False)
    herbs(g.local(0, 710, 870))
    fruit_bowl(g.local(-45, 12, 870, 19))
    coffee_maker(g.local(-12, -724, 870))


def build():
    room = Room("pantry_studio", 2850, "wood_strip_flooring", "warm_plaster", fill_mount=(1540, 2850))
    room.colour("Brass", "satin_metal", (.74, .444, .14))
    room.colour("Linen", "brown_webbing", (.74, .643, .48))
    room.colour("Madder", "brown_webbing", (.296, .04, .022))
    room.colour("Ochre", "beige_enamel", (.92, .466, .072))
    room.colour("Citrus", "ivory_paint", (.886, .267, .023))
    room.colour("Cobalt", "beige_enamel", (.052, .115, .226))
    room.colour("Paprika", "beige_enamel", (.601, .105, .038))
    room.colour("Oat", "beige_enamel", (.74, .678, .51))
    room.colour("Chalk", "ivory_paint", (.735, .675, .565))
    room.colour("Lacquer", "ivory_paint", (.533, .457, .35))
    room.colour("Crust", "paper", (.51, .233, .057))
    room.colour("Wheat", "paper", (.78, .48, .19))
    room.colour("Fern", "ivory_paint", (.059, .154, .032))
    room.colour("Basil", "ivory_paint", (.173, .31, .066))
    structure(room)
    runner(room)
    cabinetry(room)
    wall_details(room)
    sink(room)
    crockery(room)
    refrigerator(room)
    dresser(room)
    herbs(room.group("WindowHerbs", origin=(1980, 1078, 900)))
    return room
