"""Tall repair shop with clerestories, a roller shutter and a fitted tool wall."""

from manifold3d import CrossSection

from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import box, face, plate, shaft
from .architecture import Window, caster, louvres, pull, shell, wall
from .geometry import Room, blank, pin


def structure(room):
    shell(room, 2460, 3080)
    wall(room, 0, 2460, 3080, windows=(Window(-1360, 2550, 1350, 2940, 3, 2),))
    wall(room, 90, 3080, 2460, windows=(Window(0, 3890, 2170, 3110, 5),))
    wall(room, 180, 2460, 3080, door=(-1320, 980, 2160, "warm_gray_metal", "WORKSHOP"),
         windows=(Window(780, 2080, 1110, 2740, 3, 2),))
    wall(room, -90, 3080, 2460, windows=(Window(0, 2460, 1570, 2020, 4),))
    shutter = room.group("Shutter", -90)
    for side in (-1, 1):
        shutter.box("charcoal_powder_coat", 2980, side*1300, 1425, 144, 140, 2850, 6)
        shutter.box("satin_metal", 2906, side*1300, 1425, 4, 84, 2850)
    for lo, hi, n in ((0, 1570, 13), (2020, 2850, 7)):
        pitch = (hi-lo)/n
        for i in range(n):
            shutter.box("warm_gray_metal", 3020, 0, lo+pitch*(i+.5), 48, 2460, pitch-2, 5)
    shutter.box("charcoal_metal", 2930, 0, 2990, 285, 2850, 280, 18)
    shutter.box("black_rubber", 2978, 0, 34, 36, 2460, 68, 4)
    pull(shutter, 2996, 0, 115, 306)
    for y in (-1130, 1130):
        shutter.box("Signal", 2994, y, 310, 4, 138, 92, 1)
    girders = room.group("Roof")
    for x in (-1590, 600, 1590):
        for z in (3442, 3238):
            girders.box("charcoal_metal", x, 0, z, 122, 6160, 16, 2)
        girders.box("charcoal_metal", x, 0, 3340, 14, 6160, 188)
    for y in (-2050, 2010):
        girders.cyl("satin_metal", 0, y, 3030, 92, 4920, "x", sides=32)
        for x in (-1590, 600, 1590):
            clamp = pin(98, 36, 32) - pin(92, 40, 32)
            girders.part("dark_steel", clamp.rotate((0, 90, 0)).translate((x, y, 3030)))
            girders.box("dark_steel", x, y, 3178, 28, 12, 104)
    lines = room.group("FloorMarkings")
    for side in (-1, 1):
        lines.box("Stripe", 0, side*1710, .18, 2940, 49, .36, contact=False)
        lines.box("Stripe", -1445, side*1048, .18, 50, 1275, .36, contact=False)
    lines.box("Stripe", 1445, 0, .18, 50, 3371, .36, contact=False)
    for y in (-260, 0, 260):
        lines.box("Stripe", -1445, y, .18, 50, 140, .36, contact=False)
    for y in range(-1200, 1300, 300):
        stripe = blank(120, 42, .36, 0).rotate((0, 0, 45))
        lines.part("Stripe", stripe.translate((1530, y, .18)), contact=False)


def air_line(room):
    """A hand-wound shop air hose, with a parked coupling and a loop below the reel."""
    g = room.group("AirReel", -90, (-1840, -3080, 1440))
    g.part("MachineBlue", face(-16, 0, 0, 32, 182, 472, 21, 3))
    g.cyl("satin_steel", -128, 0, 0, 56, 192, "x")
    def wheel(finish, blank, x):
        rim = blank - pin(56, 148, 24)
        g.part(finish, rim.rotate((0, 90, 0)).translate((x, 0, 0)))

    wheel("MachineBlue", pin(210, 24, 48), -46)
    wheel("CopperSleeve", pin(156, 140, 40), -128)
    turn = CrossSection.circle(10, 8).translate((166, 0)).revolve(40)
    for x in range(-68, -189, -20):
        g.part("CopperSleeve", turn.rotate((0, 90, 0)).translate((x, 0, 0)))
    flange = pin(210, 21, 48)
    for theta in range(0, 360, 90):
        window = plate(116, 0, 0, 106, 99, 28, 40)
        flange -= window.rotate((0, 0, theta))
    wheel("MachineBlue", flange, -209)
    g.cyl("satin_metal", -232, 0, 0, 49, 16, "x")
    g.cyl("black_rubber", -264, 91, -91, 18, 89, "x")
    g.cyl("CopperSleeve", -188, -166, -304, 10, 608)
    bend = CrossSection.circle(10, 8).translate((148, 0)).revolve(24, 180)
    g.part("CopperSleeve", bend.rotate((-90, 0, 90)).translate((-188, -18, -608)))
    g.cyl("CopperSleeve", -188, 130, -526, 10, 164)
    g.cyl("satin_steel", -188, 130, -401, 16, 86, sides=12)
    g.box("dark_steel", -93, 130, -419, 186, 33, 15, 2)
    for y in (-66, 66):
        for z in (-209, 209):
            g.cyl("satin_steel", -37, y, z, 9, 10, "x", sides=6)
    # Surface-mounted shutter controls, fed by a clipped conduit.
    g.part("warm_gray_metal", face(-42, 327, -283, 84, 137, 254, 12, 4))
    for z, finish in ((-220, "cream_enamel"), (-283, "Oxblood"), (-346, "cream_enamel")):
        g.cyl("charcoal_powder_coat", -89, 327, z, 23, 10, "x")
        g.cyl(finish, -100, 327, z, 16, 12, "x")
    g.cyl("satin_metal", -22, 327, 927, 12, 2166)
    for z in (12, 764, 1489):
        g.box("dark_steel", -18, 327, z, 36, 51, 16, 3)


def tool_chest(room):
    g = room.group("RollCabinet", origin=(1930, -831, 0))
    for x in (-249, 249):
        for y in (-538, 538):
            caster(g, x, y)
    g.box("charcoal_powder_coat", 0, 0, 145, 632, 1288, 30, 7)
    g.part("Oxblood", plate(16, 0, 526, 580, 1270, 732, 22, 5))
    g.box("black_rubber", -280, 0, 522, 12, 1190, 696)
    # Separate bearing strips, aluminium finger rails, recessed label cards.
    z = 176
    for drawer, pitch in enumerate((168, 142, 116, 104, 88, 78), start=1):
        g.part("Oxblood", face(-297, 0, z+pitch/2, 22, 1180, pitch-6, 8, 2))
        g.box("satin_metal", -325, 0, z+pitch-18, 34, 1160, 16, 3)
        g.box("black_rubber", -329, 0, z+pitch-29, 22, 1152, 6, 2)
        g.box("paper", -308.3, 453, z+pitch-54, .6, 108, 27, contact=False)
        g.label("charcoal_metal", f"A{drawer}", -308.6, 453, z+pitch-54, 17)
        z += pitch
    for y in (-611, 611):
        g.box("Oxblood", -293, y, 526, 38, 42, 729, 8)
    g.cyl("satin_steel", -318, 611, 842, 13, 12, "x")
    g.box("ash", 0, 0, 913, 637, 1290, 42, 5)
    g.box("charcoal_rubber", 0, 0, 936, 561, 1216, 4, 1.5)

    # Portable latching case resting on the rubber top.
    g.part("charcoal_powder_coat", plate(48, -210, 1006, 335, 575, 136, 29, 9))
    g.part("warm_gray_metal", plate(48, -210, 1082, 339, 579, 16, 31, 4))
    g.part("charcoal_powder_coat", plate(48, -210, 1112, 335, 575, 44, 29, 9))
    for y in (-407, -13):
        g.box("Signal", -131.5, y, 1070, 21, 50, 69, 5)
    pull(g, -119.5, -210, 1045, 183, finish="black_rubber")


def combination_spanner(length):
    """Stamped silhouette with an open jaw and a box end that hangs on the pin."""
    size = length*.104
    shank = box(0, 0, -length*.5, 6, size*.6, length)
    ring = shaft(0, 0, 0, size*.81, 8)
    jaw = shaft(0, 0, -length, size, 8)
    slot = box(0, 0, -size*.57, 12, size, size*1.50).rotate((17, 0, 0))
    jaw -= slot.translate((0, 0, -length))
    return shank + ring + jaw - shaft(0, 0, 0, size*.47, 11)


def tool_wall(room):
    # Project the work light past the tools. Two short wall brackets support its folded hood.
    hood = room.group("ToolLightMount")
    for y in (685, 2135):
        hood.box("charcoal_metal", 2454, y, 2150, 12, 68, 250, 2)
        hood.box("charcoal_metal", 2294, y, 2095, 308, 54, 34, 3)
        hood.rod("charcoal_metal", (2449, y, 2244), (2172, y, 2110), 10)
        for z in (2054, 2240):
            hood.cyl("satin_steel", 2444, y, z, 11, 8, "x", sides=6)
    room.strip("ToolLight", 2150, 1410, 2078, 132, 1820, 49, 9850, 4350, "charcoal_powder_coat")
    g = room.group("ToolWall")
    # Perforated backboard with real bores and a dark backing plate.
    g.box("charcoal_powder_coat", 2453, 1410, 1500, 14, 2260, 994, 3)
    grid = CrossSection.square((238, 230), center=True)
    holes = [CrossSection.circle(6, circular_segments=8).translate((y, z))
             for y in range(-90, 91, 60) for z in range(-87, 88, 58)]
    board = (grid-CrossSection.compose(holes)).extrude(6).rotate((90, 0, -90))
    for y in range(450, 2371, 240):
        for z in range(1152, 1849, 232):
            g.part("Board", board.translate((2446, y, z)))
    for y in (280, 2540):
        g.box("charcoal_powder_coat", 2427, y, 1500, 38, 42, 994, 3)
    for i, length in enumerate((414, 382, 341, 306, 275, 246)):
        y = 2160 - i*120
        z = 1819
        g.cyl("satin_steel", 2412, y, z, 5, 74, "x")
        g.part("satin_steel", combination_spanner(length).translate((2400, y, z+5-length*.104*.47)))
    rail = 1155
    g.box("charcoal_powder_coat", 2380, 1060, rail, 120, 1210, 39, 5)
    for i in range(5):
        y = 1430 - i*182
        g.cyl("satin_steel", 2341, y, rail+129, 5, 220)
        g.cyl("Oxblood" if i % 2 else "Signal", 2341, y, rail+297, 20, 116)
        g.cyl("black_rubber", 2341, y, rail+355, 21, 15)
    # Loops of cable on a fixed hook.
    g.cyl("dark_steel", 2340, 919, 1819, 13, 213, "x")
    for x in (2290, 2307, 2324, 2341, 2358):
        coil = lathe([(116, -6), (122, -8), (128, -6), (130, 0),
                      (128, 6), (122, 8), (116, 6), (114, 0)], segments=38)
        g.part("black_rubber", coil.rotate((0, 90, 0)).translate((x, 919, 1718)))
    # A folded steel power strip between the pegboard and worktop.
    g.box("warm_gray_metal", 2438, 1320, 959, 44, 1880, 76, 5)
    for y in (550, 650, 1000, 1100, 1710, 1810, 2110, 2210):
        g.cyl("cream_enamel", 2414, y, 959, 28, 4, "x")
        for dy in (-10, 10):
            g.cyl("charcoal_powder_coat", 2411, y+dy, 959, 4, 2, "x", sides=8, contact=False)


def bench(room):
    g = room.group("Workbench", origin=(2030, 1410, 0))
    for x in (-280, 280):
        for y in (-1110, 1110):
            g.box("black_rubber", x, y, 12, 85, 85, 24, 5)
            g.box("charcoal_metal", x, y, 440, 65, 65, 832, 4)
        g.box("charcoal_metal", x, 0, 810, 42, 2155, 92, 3)
        g.box("charcoal_metal", x, 0, 166, 42, 2155, 52, 3)
    g.box("charcoal_metal", 0, 0, 206, 572, 2148, 28, 3)
    g.box("white_oak", 0, 0, 886, 740, 2460, 60, 6)
    for i, y in enumerate((-721, 0, 721)):
        g.box("charcoal_powder_coat", -32, y, 418, 459, 600, 396, 17)
        g.box("dark_steel", -32, y, 621, 476, 610, 10, 3)
        g.box("satin_metal", -266, y, 522, 9, 162, 73, 3)
        pull(g, -270.5, y, 522, 122, finish="black_rubber")
        if i != 1:
            louvres(g, -261.5, y, 334, 295, 6, "dark_steel")
    # Desktop vice with a lead screw and a sliding Tommy bar.
    g.cyl("MachineBlue", -184, 610, 939, 112, 46)
    g.box("MachineBlue", -184, 610, 994, 290, 109, 64, 10)
    for x in (-304, -90):
        g.box("MachineBlue", x, 610, 1070, 52, 145, 88, 9)
        g.box("satin_steel", x, 610, 1122, 54, 152, 16, 2)
    g.cyl("satin_steel", -180, 610, 1053, 12, 395, "x")
    g.cyl("dark_steel", -378, 610, 1053, 22, 48, "x")
    g.cyl("satin_steel", -387, 610, 1053, 7, 241)
    for z in (931, 1175):
        g.cyl("charcoal_metal", -387, 610, z, 12, 14)
    # Open bins with a lowered pick lip. The worktop remains clear around the vice.
    for i, y in enumerate((-881, -629, -377)):
        tray = plate(105, y, 1004, 340, 236, 176, 12, 3)
        cavity = plate(105, y, 1014, 322, 218, 180, 8)
        notch = face(-61, y, 1074, 31, 181, 124, 21)
        g.part("BinBlue" if i != 1 else "Signal", tray-cavity-notch)
        g.box("paper", -65.5, y, 969, 1, 105, 32, contact=False)
        for k in (-12, 1, 14):
            g.box("dark_steel", -66.3, y+k, 969, .6, 6, 17, contact=False)


def carton(g, depth, width, height, finish, strapped):
    """One taped carton. The shipping label sits to the left of the seam."""
    g.box(finish, 0, 0, height/2, depth, width, height, 4)
    g.box("Tape", 0, 0, height+.3, depth-8, 48, .6, contact=False)
    g.box("Seal", 0, 0, height+.7, depth-8, 1.4, .2, contact=False)
    x = -depth/2
    if strapped:
        for side in (-1, 1):
            y = side*width*.38
            g.box("Band", 0, y, height+.3, depth-8, 17, .6, contact=False)
            for end in (-1, 1):
                g.box("Band", end*(depth/2+.3), y, height/2, .6, 17, height-8, contact=False)
    g.box("Tape", x-.3, 0, height-58, .6, 48, 108, contact=False)
    g.box("paper", x-.4, 96, height-76, .8, 112, 80, contact=False)
    for z, w in ((48, 48), (57, 90), (66, 75)):
        g.box("charcoal_metal", x-1, 142-w/2, height-z, .4, w, 4, contact=False)
    line = 141
    for wide in (5, 2, 4, 7, 3, 2, 5, 2, 2, 6, 5, 3):
        g.box("charcoal_metal", x-1, line-wide/2, height-91, .4, wide, 22, contact=False)
        line -= wide+4
    # Paired upright arrows on the opposite corner.
    for yy in (-115, -81):
        g.box("Seal", x-.25, yy, 61, .5, 8, 41, contact=False)
        for side in (-1, 1):
            bar = blank(.5, 7, 21, 0).rotate((side*40, 0, 0))
            g.part("Seal", bar.translate((x-.25, yy+side*6, 76)), contact=False)
    g.box("Seal", x-.25, -98, 34, .5, 70, 6, contact=False)


def spool(g, finish):
    """Cable drum standing on a flat flange. A hollow centre and end-grain faces remain visible."""
    body = lathe([(44, 0), (190, 0), (192, 2), (192, 14), (190, 16), (84, 16),
                  (84, 213), (190, 213), (192, 215), (192, 227), (190, 229), (44, 229)], 48)
    for y in (-115, 115):
        grip = blank(84, 28, 40, 6).translate((0, y, 222))
        body -= grip
    g.part("pale_wood_panel", body)
    # Exposed turns on the final course of insulated cable.
    for i in range(12):
        z = 16+i*16.4
        wrap = lathe([(84, z), (156, z), (162, z+3), (164, z+8.2), (162, z+13.4),
                      (156, z+16.4), (84, z+16.4)], 40)
        g.part(finish, wrap)


def stores(room):
    # Offset the rack to preserve an aisle alongside the end of the vice bench.
    g = room.group("Stores", 90, (-430, 0, 0))
    for x in (2400, 2960):
        for y in (-1730, 0, 1730):
            g.box("MachineBlue", x, y, 983, 56, 56, 1966, 3)
    for z in (115, 680, 1245, 1810):
        for y in (-865, 865):
            g.box("Signal", 2680, y, z, 585, 1674, 74, 4)
            g.box("paper", 2387, y+620, z, 1, 160, 45, contact=False)
            for offset in (-58, -44, -40, -28, -16, -3, 4, 19, 26, 34, 40, 58):
                g.box("charcoal_metal", 2386.2, y+620+offset, z, .6, 3, 26, contact=False)
    for y in (-865, 865):
        for side in (-1, 1):
            g.rod("MachineBlue", (2998, y+side*840, 120), (2998, y-side*840, 1820), 11)
    cartons = (
        # Shelf top, depth position, lateral position, yaw, package dimensions.
        (152, 2680, -1320, 0, 455, 590, 405),
        (152, 2685, -685, 4, 448, 546, 350),
        (152, 2678, 360, -2, 405, 535, 380),
        (152, 2690, 1000, 1, 464, 580, 417),
        (717, 2650, -1430, -4, 396, 416, 314),
        (717, 2660, 790, 2, 422, 452, 245),
        (717, 2682, 1330, -3, 360, 434, 364),
        (1282, 2660, -1200, 1, 320, 484, 280),
        (1282, 2640, -645, 0, 388, 500, 290),
        (1282, 2670, 355, -6, 400, 462, 295),
        (1282, 2700, 914, 3, 362, 420, 225),
    )
    for i, (z, x, y, yaw, depth, width, height) in enumerate(cartons):
        card = "Recycled" if i in (1, 4, 5, 9) else "Kraft"
        carton(g.local(x, y, z, yaw), depth, width, height, card, i in (0, 3, 5, 8))
    spool(g.local(2670, -872, 717, 14), "black_rubber")
    spool(g.local(2660, -345, 717, -23), "CopperSleeve")
    spool(g.local(2670, 263, 717, 37), "black_rubber")
    g = room.group("Lockers", origin=(2150, -2300, 0))
    g.box("charcoal_powder_coat", 0, 0, 615, 480, 1060, 1230, 8)
    for y in (-261, 261):
        g.box("MachineBlue", -250, y, 642, 20, 514, 1142, 4)
        louvres(g, -260, y, 1064, 319, 6, "MachineBlue")
        pull(g, -260, y-183, 654, 156, vertical=True)
        g.box("paper", -260.5, y, 934, 1, 91, 37, contact=False)


def build():
    room = Room("maker_workshop", 3450, "concrete", "cool_paint", fill_mount=(1590, 3230))
    room.colour("Oxblood", "charcoal_powder_coat", (.45, .030, .022))
    room.colour("MachineBlue", "charcoal_powder_coat", (.078, .145, .236))
    room.colour("Board", "beige_enamel", (.55, .556, .513))
    room.colour("BinBlue", "graphite_plastic", (.08, .212, .45))
    room.colour("Signal", "beige_enamel", (.795, .361, .031))
    room.colour("Stripe", "ivory_paint", (.734, .355, .055))
    room.colour("Band", "gray_rubber", (.644, .654, .592))
    room.colour("Kraft", "paper", (.52, .296, .128))
    room.colour("Recycled", "paper", (.39, .23, .122))
    room.colour("Tape", "beige_enamel", (.378, .194, .063))
    room.colour("Seal", "brown_webbing", (.046, .034, .026))
    room.colour("CopperSleeve", "gray_rubber", (.51, .077, .015))
    structure(room)
    air_line(room)
    tool_chest(room)
    tool_wall(room)
    bench(room)
    stores(room)
    return room
