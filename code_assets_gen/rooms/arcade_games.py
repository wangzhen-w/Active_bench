"""Fixed amusement equipment around the prize arcade, in millimetres."""

from math import cos, pi, sin, sqrt

from manifold3d import Manifold

from code_assets_gen.curves import tube
from code_assets_gen.objects.model import box, face, plate
from . import arcade_print
from .arcade_neon import cabinet_trim
from .architecture import louvres


def pedestal(g, finish, depth, width, top, *, casters=False):
    """Recessed kick plate over four pads or locking casters. The front is at X=0."""
    for x in (55, depth-55):
        for y in (55-width/2, width/2-55):
            if casters:
                g.cyl("black_rubber", x, y, 24, 24, 23, "y")
                for s in (-1, 1):
                    g.box("satin_steel", x, y+s*14, 34, 30, 5, 40, 1)
                    g.cyl("dark_steel", x, y+s*18, 24, 7, 3, "y", sides=8)
                g.box("dark_steel", x-17, y, 49, 64, 28, 6, 2)
            else:
                g.cyl("black_rubber", x, y, 18, 32, 36, sides=12)
                g.cyl("satin_steel", x, y, 45, 12, 18, sides=12)
    g.box("Ink", depth/2, 0, 79, depth-44, width-42, 50, 5)
    g.part(finish, plate(depth/2, 0, (104+top)/2, depth, width, top-104, 13, 4))


def mains(g, depth, wall, y):
    """Socket and short flex behind the appliance, out of the customer aisle."""
    g.box("Milk", wall-7, y, 381, 14, 86, 86, 4)
    g.box("Ink", wall-34, y, 381, 40, 40, 50, 6)
    g.part("black_rubber", tube([(wall-34, y, 356), (wall-34, y-8, 190),
                                 (wall-68, y-56, 113), (depth+36, y-106, 172),
                                 (depth, y-120, 214)], 4, steps=24, sides=8))


def payment(g, x, y, z):
    """Coin reject, vertical slot, return trough and cash-door lock."""
    g.part("Ink", face(x-4, y, z, 8, 105, 181, 10, 1))
    g.part("satin_steel", face(x-10, y, z, 4, 91, 164, 6))
    g.box("dark_steel", x-17, y, z+39, 10, 66, 66, 3)
    g.box("satin_metal", x-25, y+13, z+39, 6, 22, 61, 2)
    g.box("black_rubber", x-29, y+13, z+39, 2, 5, 46, contact=False)
    g.box("RoseLight", x-27, y-16, z+33, 10, 21, 30, 4)
    g.box("black_rubber", x-16, y, z-36, 8, 63, 44, 3)
    g.box("satin_steel", x-23, y, z-61, 22, 65, 6, 2)
    g.cyl("satin_steel", x-6, y+83, z+21, 13, 12, "x")
    g.box("Ink", x-12.5, y+83, z+21, 1, 14, 3, contact=False)


def joystick(g, x, y, z, colour):
    g.cyl("Ink", x, y, z+4, 30, 8)
    g.cyl("black_rubber", x, y, z+11, 16, 6)
    g.cyl("satin_steel", x, y, z+32, 6, 36)
    g.part(colour, Manifold.sphere(20, 20).translate((x, y, z+68)))


def switch(g, x, y, z, radius, colour):
    g.cyl("Ink", x, y, z+4, radius+4, 8)
    g.cyl("satin_metal", x, y, z+10, radius+2, 4)
    g.cyl(colour, x, y, z+16, radius, 8)


def prize(g, model, coat, scale, *, exposed=False):
    """Static sewn prize on its seat. Sealed cases and lids take the impacts."""
    name = f"{g.name}/Prize{len(g.room.displays):02d}"
    g.room.displays.append((name, "plush_"+model, coat, g.origin, g.yaw, scale))
    if exposed:
        # Outside the glass a soft, rounded envelope gives the display a contact surface.
        core = Manifold.sphere(1, 16).scale((45, 47, 55)).translate((0, 0, 49))
        g.part("PlushContact", (core-box(0, 0, -10, 110, 110, 20)).scale((scale,)*3))


def fill_bay(g, index):
    """Tiered merchandise deck. Mix the stock, colours and orientation independently of play."""
    g.box("Mochi", 299, 0, 795, 152, 634, 36, 5)
    g.box("Mochi", 478, 0, 820, 199, 634, 86, 5)
    animals = ("bunny", "bear", "penguin", "cat", "bunny", "frog", "cat", "bear", "bunny")
    dyes = ("cream", "pink", "mint", "toffee", "blue", "honey", "cream", "pink", "honey", "mint", "cream")
    for row, (x, z) in enumerate(((485, 1089), (471, 863), (299, 813), (114, 777))):
        positions = (-238, -97, 44) if row == 3 else (-237, -79, 79, 237)
        for col, y in enumerate(positions):
            n = 31*index+row*16+col*5
            model = animals[(n+index+row) % len(animals)]
            dye = dyes[(n+col) % len(dyes)]
            size = (1.19, 1.28, 1.20, 1.26)[n % 4]
            depth = x + (25 if row == 3 and col == 1 else 0) + (3*n % 13)-6
            yaw = (7*n % 27)-13 if row == 0 else (9*n % 76)-38
            prize(g.local(depth, y, z, yaw), model, dye, size)


def hoist(g, x, y):
    """The fixed exhibit's wire rope, coiled electrical lead and articulated claw."""
    g.box("satin_metal", x, 0, 1568, 43, 638, 25, 3)
    g.box("Ink", x, y, 1517.5, 94, 88, 76, 7)
    g.cyl("dark_steel", x, y, 1380, 1.7, 201, sides=10)
    coil = [(x+11*cos(i*pi/4), y+11*sin(i*pi/4), 1480-i*3.125) for i in range(65)]
    g.part("Ink", tube(coil, 2.5, steps=96, sides=8), contact=False)
    g.cyl("satin_steel", x, y, 1240, 30, 80)
    g.cyl("Ink", x, y, 1221, 31, 12, contact=False)
    for angle in (0, 120, 240):
        claw = g.local(x, y, 1202, angle)
        claw.part("satin_steel", tube([(19, 0, 0), (60, 0, -26), (98, 0, -86), (89, 0, -136)],
                                      5, steps=12, sides=8))
        claw.rod("black_rubber", (89, 0, -136), (73, 0, -151), 7, sides=10)


def prize_game(room, index, y):
    """A 710 mm-wide cabinet against the back wall."""
    name = f"Bay{index+1:02d}"
    g = room.group(name, origin=(2600, y, 0))
    colour, light, tint = (
        ("Lilac", "LilacTube", (.64, .32, 1.)), ("Rose", "PinkTube", (1., .18, .48)),
        ("Lemon", "GoldTube", (1., .73, .15)), ("SeaGlass", "IceTube", (.15, .89, 1.)),
    )[index]
    pedestal(g, "Milk", 620, 710, 755, casters=True)
    mains(g, 620, 740, -181)
    g.part("Ink", face(-4, -117, 417, 8, 353, 493, 17))
    g.part(colour, face(-11, -117, 417, 6, 344, 482, 14))
    payment(g, -14, -106, 480)
    g.decal(name+"Cost", arcade_print.coin_card(index), -14.3, -230, 483, 75, 109)
    louvres(g, -14, -117, 286, 208, 5, colour)
    g.part(colour, face(-5, 187, 398, 10, 248, 252, 23, 2))
    g.part("Ink", face(-11, 187, 398, 4, 224, 228, 18))
    cabinet_trim(g, light, -14, 187, 398, 241, 245, 21, 9)
    g.label("Opal", "PUSH", -13.1, 187, 405, 26)
    g.label("Marine", "PRIZE OUT", -.3, 187, 559, 23)
    g.part(colour, plate(-93, -103, 747, 186, 335, 107, 34, 6))
    g.part("Milk", plate(-93, -103, 811, 186, 335, 21, 34, 4))
    joystick(g, -88, -26, 821.5, ("Rose", "Lilac", "Ginger", "Rose")[index])
    switch(g, -88, -184, 821.5, 32, "Opal")
    g.box("Ink", -188, -103, 749, 4, 110, 40, 1)
    g.label("LemonLight", "00", -190.1, -103, 750, 25)
    g.box(light, -186, -103, 798, 6, 274, 10, 2)
    for s in (-1, 1):
        g.box(light, -93, -103+s*168, 798, 124, 6, 10, 2)
    g.box(light, -93, -103, 691, 24, 286, 5, 1)
    room.accents[name+"Console"] = (g.local(-98, -103, 682).origin, (16, 275), (0, 33, 0), 6860, tint)
    room.accents[name+"Return"] = (g.local(-20, 187, 279).origin, (8, 190), (0, 42, 0), 17500, tint)

    # Extruded corner posts and glazed side panels. The solid backboard
    # masks cables and supports a second shelf of display stock.
    g.box("Milk", 310, 0, 766, 620, 710, 22, 3)
    g.box("Milk", 604, 0, 1208, 32, 642, 862, 2)
    g.box("Opal", 584, 0, 1208, 8, 642, 862)
    g.decal(name+"Lining", arcade_print.insert(index), 579.7, 0, 1208, 641, 861, luminous=True)
    g.box("Milk", 486, 0, 1082, 188, 630, 14, 2)
    g.box("Opal", 397, 0, 1071, 10, 618, 8, 2)
    for s in (-1, 1):
        for x in (17, 603):
            g.box("Milk", x, 338*s, 1208, 34, 34, 862, 5)
        g.box("CaseGlass", 310, 341*s, 1208, 552, 5, 862)
        g.box(light, -2, 338*s, 1208, 4, 13, 838, 1)
        g.box("satin_steel", 17, 320*s, 1208, 32, 2, 838)
        # The back face of each corner post carries an inward-facing strip.
        # These avoid the hoist shadow on the top shelf, even through the glass.
        g.box("Opal", 36, 329*s, 1255, 4, 12, 560, 1)
        strip = name+("LeftStrip" if s == 1 else "RightStrip")
        room.accents[strip] = (g.local(42, 329*s, 1255).origin, (548, 10), (0, -90, -33*s),
                               20120, (1., .968, .94))
        for z in (818, 1597):
            g.box("satin_steel", 7, 308*s, z, 8, 26, 29, 3)
            g.cyl("dark_steel", 2, 308*s, z, 3, 2, "x", sides=8)
        g.box("satin_metal", 310, 325*s, 1568, 552, 12, 32, 2)
    g.box("CaseGlass", 15, 0, 1208, 6, 638, 862)
    g.part("Milk", plate(310, 0, 1739, 620, 710, 200, 16, 4))
    g.part(colour, face(-8, 0, 1739, 16, 690, 183, 22, 3))
    cabinet_trim(g, light, -18, 0, 1739, 684, 179, 20, 11)
    g.decal(name+"Sign", arcade_print.header(index), -16.2, 0, 1739, 650, 148, luminous=True)
    g.box("Opal", 87, 0, 1632, 50, 589, 14, 3)
    room.accents[name+"Cabinet"] = (g.local(87, 0, 1624).origin, (48, 580), (0, 0, 0),
                                    10870, (.94, .977, 1.))
    room.accents[name+"Shelf"] = (g.local(397, 0, 1065).origin, (9, 604), (0, 12, 0),
                                  3820, (1., .88, .83))
    hoist(g, 192+33*index, (-125, 123, -73, 46)[index])
    fill_bay(g, index)
    g.box("Ink", 116, 220, 778, 186, 186, 2)
    for x, y, dx, dy in ((207, 220, 4, 184), (116, 129, 178, 4)):
        g.box("CaseGlass", x, y, 805, dx, dy, 52)


def tokens(room):
    """Change dispenser with a recessed receipt slot and metal token hopper."""
    g = room.group("Change", origin=(2670, 1520, 0))
    pedestal(g, "Marine", 545, 743, 1820)
    mains(g, 545, 670, 170)
    g.part("Milk", face(-8, 0, 963, 16, 688, 1650, 36, 3))
    g.part("Marine", face(-21, 0, 1638, 10, 642, 213, 26, 3))
    g.label("LemonLight", "TOKENS", -26.1, 0, 1637, 90)
    g.part("Ink", face(-28, 0, 1239, 24, 577, 387, 26, 5))
    g.decal("PaymentMenu", arcade_print.pricing(), -40.3, 0, 1240, 533, 300, luminous=True)
    payment(g, -16, -159, 904)
    g.part("Ink", face(-26, 110, 932, 20, 243, 78, 10, 3))
    g.part("satin_metal", face(-38, 110, 932, 4, 205, 24, 5, 1))
    g.box("black_rubber", -42, 110, 932, 4, 188, 9, 1)
    g.box("MintLight", -38, 110, 955, 4, 154, 4, 1)
    g.label("Marine", "INSERT BILL", -16.1, 110, 1004, 25)
    g.part("Marine", face(-24, 0, 540, 16, 522, 392, 20, 3))
    g.part("Ink", face(-36, 0, 540, 8, 420, 200, 21, 3))
    g.label("Milk", "COLLECT", -32.2, 0, 683, 36)
    trough = plate(-119, 0, 459, 158, 445, 82, 27, 4) - plate(-119, 0, 480, 144, 431, 94, 22)
    g.part("satin_metal", trough)
    for y in (-349, 349):
        g.box("LemonLight", -3, y, 1195, 6, 6, 1020, 2)


def capsules(room):
    """Twin-deck capsule vending units with a mechanical twist handle on each door."""
    colours = ("Rose", "Ginger", "SeaGlass")
    toys = ((("bear", "pink", -97), ("cat", "toffee", 97)), (("frog", "cream", 0),),
            (("penguin", "blue", -97), ("bunny", "pink", 97)))
    shell = Manifold.sphere(31, 12) - box(0, 0, -16, 65, 65, 32)
    for i, x in enumerate((487, 937, 1387)):
        g = room.group(f"Capsule{i}", -90, (x, -2475, 0))
        pedestal(g, "Marine", 446, 420, 206, casters=True)
        mains(g, 446, 575, 64)
        for model, colour, y in toys[i]:
            prize(g.local(149+(i*11+y)%35, y, 1666, 4+7*i-y*.08), model, colour, 1.56, exposed=True)
        for tier in range(2):
            unit = g.local(0, 0, 206+tier*730)
            accent = colours[i]
            unit.part("Milk", plate(223, 0, 156, 446, 420, 312, 21, 5))
            unit.part(accent, face(-8, 0, 156, 16, 371, 257, 24, 3))
            unit.cyl("Ink", -24, 66, 152, 75, 16, "x")
            unit.cyl("Milk", -39, 66, 152, 64, 14, "x")
            unit.part("satin_metal", face(-59, 66, 152, 26, 115, 26, 12, 4))
            unit.part("Ink", face(-19, -88, 121, 6, 116, 112, 28))
            unit.part("satin_metal", face(-23, -88, 224, 14, 102, 29, 8))
            unit.box("Ink", -30.5, -88, 224, 1, 65, 6, contact=False)
            unit.box("Milk", 391, 0, 495, 110, 408, 366, 5)
            unit.part("Milk", plate(223, 0, 704, 446, 420, 52, 21, 4))
            unit.box("CaseGlass", 19, 0, 495, 6, 380, 366)
            for side in (-1, 1):
                unit.box("CaseGlass", 179, side*196, 495, 314, 8, 366)
                unit.box("Milk", 31, side*202, 495, 17, 4, 366)
            unit.box(accent, 324, 0, 495, 24, 380, 366)
            unit.box("Opal", 87, 0, 674, 55, 355, 8, 2)
            room.accents[f"Hopper{i}_{tier}"] = (unit.local(87, 0, 669).origin, (45, 340), (0, 0, -90),
                                                 2010, (1., .937, .893))
            # Two rows of 62 mm shells behind the fixed display glass. Each row
            # nests in the row below. The lids face different ways in the hopper.
            for layer, px in enumerate((55, 119, 183, 247)):
                for row in range(5):
                    count = 6-row%2
                    pz = 343+31*sqrt(3)*row
                    for col in range(count):
                        centre = px, 62*col-31*(count-1), pz
                        n = 29*col + 37*row + 43*i + 31*tier + 71*layer
                        angle = (19*n, 43*n, 17*n)
                        finish = colours[(n+n//7) % 3]
                        lid = shell.rotate(angle).translate(centre)
                        bottom = shell.rotate((180, 0, 0)).rotate(angle).translate(centre)
                        unit.part(finish, lid, contact=False)
                        unit.part("Milk", bottom, contact=False)
            unit.box("Milk", 13, 0, 596, 6, 328, 116, 1)
            unit.label("Marine", "CAPSULE", 9.8, 0, 606, 37)
            unit.label(accent, "SERIES   0"+str(1+2*i+tier), 9.8, 0, 563, 19)


def uprights(room):
    """A pair of upright coin-ops with under-glass attract screens and six-button decks."""
    for i, x in enumerate((740, 1490)):
        g = room.group(f"Video{i}", 90, (x, 2230, 0))
        accent, light = ("SeaGlass", "MintLight") if i == 0 else ("Rose", "RoseLight")
        pedestal(g, "Ink", 680, 700, 855)
        mains(g, 680, 820, -132)
        g.part("Marine", face(-4, 0, 455, 8, 534, 594, 12))
        g.part("Ink", face(-10, 0, 455, 4, 514, 574, 11))
        payment(g, -12, 0, 565)
        louvres(g, -12, 0, 326, 337, 8, "dark_steel")
        g.part(accent, plate(226, 0, 888, 908, 700, 66, 32, 5))
        g.part("Ink", plate(215, 0, 927, 877, 686, 12, 26, 3))
        joystick(g, -79, 174, 933, accent)
        for row in (0, 1):
            for col in range(3):
                switch(g, -108+row*55, -72-col*54, 933, 17, light if col < 2 else "Milk")
        g.box("Ink", 397, 0, 1314.5, 514, 700, 763, 10)
        g.part("dark_steel", face(116, 0, 1325, 48, 666, 553, 24, 5))
        g.decal(f"TitleScreen{i}", arcade_print.game(i), 91.6, 0, 1325, 610, 458, luminous=True)
        g.part(accent, plate(323, 0, 1782, 659, 708, 172, 26, 5))
        g.part("Ink", face(-12, 0, 1782, 12, 656, 133, 20, 2))
        g.label(light, arcade_print.TITLES[i], -18.2, 0, 1782, 65)
        for s in (-1, 1):
            g.box(light, 138, 341*s, 1319, 4, 10, 693, 1)
            g.cyl("graphite_plastic", 135, 233*s, 1648, 43, 10, "x")
            g.cyl("satin_metal", 129, 233*s, 1648, 35, 2, "x")
            for v in range(-2, 3):
                g.box("Ink", 127, 233*s, 1648+v*10, 2, 45, 6, 0, contact=False)
