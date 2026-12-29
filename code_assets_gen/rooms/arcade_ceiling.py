"""Exposed ventilation, painted coving and fabric bunting in the arcade shop."""

from math import atan2, degrees, hypot, sin

from manifold3d import CrossSection

from code_assets_gen.curves import tube
from .geometry import blank, pin


def crown(room, name, angle, origin, length):
    """Folded aluminium cove with two neon diffusers and a recessed wall wash."""
    g = room.group(name, angle, origin)
    g.box("Shell", -66, 0, 2410, 132, length, 84, 4)
    g.box("Petal", -144, 0, 2410, 24, length, 134, 3)
    for z, finish in ((2365, "IceTube"), (2455, "PinkTube")):
        g.box("Berry", -158, 0, z, 4, length, 19, 1)
        g.cyl(finish, -167, 0, z, 7, length, "y", sides=12)
    # Hidden top and bottom LEDs throw a soft wash across the return wall.
    for tag, z, pitch, tint in (("Up", 2454, -149, (1., .33, .54)),
                                ("Down", 2366, -41, (.41, .89, 1.))):
        room.accents[name+tag] = (g.local(-67, 0, z).origin, (32, length-32), (0, pitch, angle),
                                  870, tint)


def ducts(room):
    returns = room.group("AirReturns", origin=(0, 0, room.ceiling))
    for side in (-1, 1):
        y = side*1810
        returns.box("Petal", 0, y, -10, 2130, 182, 20, 4)
        returns.box("Ink", 0, y, -21, 2108, 158, 2, .75)
        for step in range(-2, 3):
            returns.box("warm_gray_metal", 0, y+step*29, -26, 2110, 14, 8, 2)
    # The trunk spans the shop. The narrower branch meets its side at a saddle.
    g = room.group("Supply")
    g.cyl("satin_metal", 2860, 0, 2708, 131, 6100, "y", sides=40)
    branch = pin(110, 6069, 40).rotate((0, 90, 0)).translate((-305.5, -2470, 2708))
    g.part("satin_metal", branch)
    for run, width, radius in ((g.local(2860, 0, 2708), 6100, 131),
                               (g.local(-305.5, -2470, 2708, 90), 6069, 110)):
        for i in range(-12, 13):
            run.cyl("warm_gray_metal", 0, width*i/26, 0, radius+2, 5, "y", sides=40, contact=False)
        for i in (-10, -3, 4, 11):
            y = width*i/26
            run.cyl("satin_steel", 0, y, 0, radius+7, 22, "y", sides=40, contact=False)
            for side in (-1, 1):
                x = (radius-15)*side
                run.box("satin_steel", x, y, 232, 8, 19, 360, 1)
                run.box("warm_gray_metal", x, y, 408, 56, 36, 8, 1)
    for x in (-2470, -560, 1610):
        saddle = blank(332, 133, 100, 4).translate((x, -2470, 2585))
        g.part("satin_metal", saddle - branch)
        g.box("Petal", x, -2470, 2525, 378, 172, 20, 2)
        g.box("Ink", x, -2470, 2513, 352, 151, 4, 1)
        for shift in (-60, -30, 0, 30, 60):
            g.box("satin_metal", x, -2470+shift, 2509, 350, 12, 4, 1)
    # Parallel conduit routes, connected to the main ceiling junction boxes.
    for x in (3026, 3077):
        g.cyl("RoseSteel", x, 0, 2975, 17, 6100, "y", sides=16)
    for y in (-1930, -710, 800, 2180):
        g.box("RoseSteel", 3052, y, 2953, 143, 28, 10, 2)
        g.cyl("satin_metal", 3052, y, 3039, 4, 162)
    # A slim linear pendant over each machine aisle.
    for i, side in enumerate((-1, 1)):
        name = f"Pendant{i}"
        top = 2782
        for y in (side*1640-496, side*1640+496):
            room.group(name).cyl("satin_steel", 2200, y, (room.ceiling+top)/2, 5, room.ceiling-top)
        room.strip(name, 2200, side*1640, top, 74, 1190, 34, 3350, 3890, "Petal")


def flags(room):
    """Stitched triangular pennants follow the actual sag of a cord between two hanging eyes."""
    g = room.group("Bunting")
    a, b = (2695, -120), (1170, -2290)
    length = hypot(b[0]-a[0], b[1]-a[1])
    angle = degrees(atan2(b[1]-a[1], b[0]-a[0]))
    run = g.local(*a, 0, angle)

    def height(x):
        t = x/length
        return 2716-4*114*t*(1-t)

    for x in (0, length):
        run.cyl("satin_metal", x, 0, (room.ceiling+2716)/2, 3, room.ceiling-2716, sides=12)
        run.cyl("Ink", x, 0, 2716, 10, 12, "y", sides=12)
    run.part("Mochi", tube([(length*i/8, 0, height(length*i/8)) for i in range(9)],
                           3.6, steps=72, sides=8))
    colours = ("BannerMint", "BannerRose", "BannerGold", "BannerMint", "BannerGold", "BannerRose")
    for i in range(14):
        x = length*(i+.5)/14
        w = (70, 79, 75)[i % 3]
        drape = height(x)-(144, 169, 154, 162)[i % 4]
        point = (x+14*sin(1.3*i), drape)
        profile = [(x-w, height(x-w)), point, (x+w, height(x+w))]
        pennant = CrossSection([profile]).extrude(2).rotate((90, 0, 0))
        run.part(colours[i % len(colours)], pennant, contact=False)
        if i % 3 == 2:
            # Printed confetti on the patterned flags, inside the stitched edge.
            for j in range(3):
                for col in range(3-j):
                    y = x+(col-(2-j)/2)*34
                    z = height(y)-22-j*34
                    run.cyl(("Milk", "BannerRose", "BannerMint")[(i+j+col)%3],
                            y, -2.12, z, 11, .24, "y", sides=8, contact=False)


def build(room):
    crown(room, "PrizeCove", 0, (3340, 0, 0), 6100)
    crown(room, "CapsuleCove", -90, (755, -3050, 0), 4818)
    crown(room, "SeatCove", 90, (2152, 3050, 0), 2024)
    ducts(room)
    flags(room)
