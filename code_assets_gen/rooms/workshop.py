"""Tall repair shop with clerestories, a roller shutter and a fitted tool wall."""

from manifold3d import CrossSection

from code_assets_gen.curves import tube
from code_assets_gen.objects.model import face, plate
from .architecture import Window, caster, louvres, pull, shell, wall
from .geometry import Room, blank, pin
from .workshop_rack import stores
from .workshop_services import power, roof
from .workshop_tools import fasteners, hand_tools, tool_wall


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
        shutter.box("dark_steel", 2903, side*1274, 1425, 2, 7, 2824, contact=False)
        for z in range(83, 2820, 282):
            shutter.cyl("dark_steel", 2899, side*1313, z, 7, 10, "x", sides=6)
    for lo, hi, n in ((0, 1570, 13), (2020, 2850, 7)):
        pitch = (hi-lo)/n
        for i in range(n):
            z = lo+pitch*(i+.5)
            shutter.box("warm_gray_metal", 3020, 0, z, 48, 2460, pitch-2, 5)
            for side in (-1, 1):
                shutter.box("Conduit", 2996, 0, z+side*19, 4, 2458, 6, 1, contact=False)
                shutter.box("zinc_sheet", 2993, side*1190, z, 7, 70, pitch-3, 1)
                for dz in (-35, 35):
                    shutter.cyl("dark_steel", 2988, side*1190, z+dz, 6, 4, "x", sides=8, contact=False)
    shutter.box("charcoal_metal", 2930, 0, 2990, 285, 2850, 280, 18)
    shutter.box("black_rubber", 2978, 0, 34, 36, 2460, 68, 4)
    pull(shutter, 2996, 0, 115, 306)
    for y in (-1130, 1130):
        shutter.box("Signal", 2994, y, 310, 4, 138, 92, 1)
        for dy in (-42, 0, 42):
            hazard = blank(1, 17, 80, 0).rotate((23, 0, 0))
            shutter.part("charcoal_metal", hazard.translate((2991.5, y+dy, 310)), contact=False)
    roof(room)
    power(room)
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
            g.cyl("zinc_sheet", x-31, y, 50, 10, 9, "x", sides=6, contact=False)
            if x < 0:
                g.box("satin_metal", x, y-52, 97, 49, 41, 7, 2)
                g.rod("satin_metal", (x, y-67, 98), (x, y, 119), 8)
    g.box("charcoal_powder_coat", 0, 0, 145, 632, 1288, 30, 7)
    g.part("Oxblood", plate(16, 0, 526, 580, 1270, 732, 22, 5))
    g.box("black_rubber", -280, 0, 522, 12, 1190, 696)
    # Separate bearing strips, aluminium finger rails, recessed label cards.
    z = 176
    labels = ("POWER", "PULLERS", "PUNCHES", "SOCKETS", "BITS", "GAUGES")
    for label, pitch in zip(labels, (168, 142, 116, 104, 88, 78)):
        g.part("Oxblood", face(-297, 0, z+pitch/2, 22, 1180, pitch-6, 8, 2))
        g.box("satin_metal", -325, 0, z+pitch-18, 34, 1160, 16, 3)
        g.box("satin_steel", -341, 0, z+pitch-21, 5, 1150, 14, 1)
        g.box("black_rubber", -329, 0, z+pitch-29, 22, 1152, 6, 2)
        for end in (-1, 1):
            g.box("charcoal_powder_coat", -326, end*580, z+pitch-20, 37, 10, 25, 3)
            g.cyl("zinc_sheet", -345, end*580, z+pitch-20, 3.5, 2, "x", sides=8, contact=False)
        g.box("zinc_sheet", -308.9, 453, z+pitch-54, 1.8, 143, 33, contact=False)
        g.box("paper", -310.2, 453, z+pitch-54, .8, 119, 23, contact=False)
        g.label("Seal", label, -310.6, 453, z+pitch-54, 12)
        z += pitch
    for y in (-611, 611):
        g.box("Oxblood", -293, y, 526, 38, 42, 729, 8)
    g.cyl("satin_steel", -318, 611, 842, 13, 12, "x")
    g.cyl("dark_steel", -325, 611, 842, 9, 2, "x", sides=20, contact=False)
    g.box("satin_metal", -326.5, 611, 842, 1, 3, 9, contact=False)
    g.box("zinc_sheet", 0, 0, 913, 637, 1290, 42, 5)
    g.box("charcoal_powder_coat", -319.5, -452, 913, 2, 164, 28, contact=False)
    g.label("cream_enamel", "SERIES 06", -320.5, -452, 913, 15)
    g.box("charcoal_rubber", 0, 0, 936, 561, 1216, 4, 1.5)
    for side in (-1, 1):
        g.box("zinc_sheet", 0, 633*side, 939, 625, 17, 10, 1)
        g.box("zinc_sheet", 308*side, 0, 939, 14, 1249, 10, 1)
        g.box("satin_steel", 203*side, -642, 799, 61, 14, 118, 4)
        for z in (759, 839):
            g.cyl("dark_steel", 203*side, -652, z, 6, 6, "y", sides=6)
    handle = [(-203,-644,805), (-203,-690,805), (-194,-712,805), (-158,-721,805),
              (0,-721,805), (158,-721,805), (194,-712,805), (203,-690,805), (203,-644,805)]
    g.part("satin_steel", tube(handle, 16, steps=48))
    g.cyl("charcoal_rubber", 0, -721, 805, 19, 286, "x")

    # Portable latching case resting on the rubber top.
    g.part("charcoal_powder_coat", plate(48, -210, 1006, 335, 575, 136, 29, 9))
    g.part("warm_gray_metal", plate(48, -210, 1082, 339, 579, 16, 31, 4))
    g.part("charcoal_powder_coat", plate(48, -210, 1112, 335, 575, 44, 29, 9))
    for y in (-407, -13):
        g.box("Signal", -131.5, y, 1070, 21, 50, 72, 5)
        g.cyl("zinc_sheet", -144, y, 1088, 6, 55, "y")
        g.box("Oxblood", -143, y, 1045, 3, 28, 3, contact=False)
        g.box("charcoal_metal", 48, y, 1137, 289, 23, 6, 2)
    # Handle lies flat in the top recess, held by two pivot lugs.
    for y in (-304, -116):
        g.box("warm_gray_metal", 49, y, 1139, 44, 26, 10, 3)
        g.box("charcoal_metal", 11, y, 1146, 88, 18, 14, 3)
        g.cyl("satin_metal", 49, y, 1146, 5, 23, "y")
    g.part("black_rubber", plate(-30, -210, 1148, 32, 211, 17, 12, 4))
    for y in (-465, -352, -68, 45):
        g.box("charcoal_metal", -120, y, 996, 7, 15, 96, 2)
    g.box("zinc_sheet", -120.6, -210, 1027, 2.2, 129, 38, contact=False)
    g.label("Seal", "WORK KIT", -121.7, -210, 1027, 13)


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
        for side in (-1, 1):
            g.box("Joist", -262.4, y+side*254, 413, 3, 28, 347, 1, contact=False)
            for z in (251, 581):
                g.cyl("dark_steel", -266, y+side*254, z, 6, 5, "x", sides=8, contact=False)
        g.box("zinc_sheet", -262.6, y+150, 418, 2.2, 149, 44, contact=False)
        g.box("paper", -264.2, y+150, 418, 1, 136, 33, contact=False)
        g.label("Seal", ("DRIVE", "GAUGES", "SPARES")[i], -264.7, y+150, 418, 15)
        if i != 1:
            louvres(g, -261.5, y, 334, 295, 6, "dark_steel")
    # Desktop vice with a lead screw and a sliding Tommy bar.
    g.cyl("MachineBlue", -184, 610, 939, 112, 46)
    g.box("MachineBlue", -184, 610, 994, 290, 109, 64, 10)
    g.cyl("zinc_sheet", -184, 610, 935, 114, 6, sides=48, contact=False)
    for side in (-1, 1):
        g.cyl("MachineBlue", -184, 610+side*106, 925, 30, 18)
        g.cyl("satin_steel", -184, 610+side*115, 940, 13, 12, sides=6)
        g.box("zinc_sheet", -194, 610+side*55, 1002, 145, 4, 26, 1.5, contact=False)
    for x in (-304, -90):
        g.box("MachineBlue", x, 610, 1070, 52, 145, 88, 9)
        g.box("satin_steel", x, 610, 1122, 54, 152, 16, 2)
    g.cyl("satin_steel", -180, 610, 1053, 12, 395, "x")
    for x in range(-264, -129, 5):
        g.cyl("dark_steel", x, 610, 1053, 13.5, 2.1, "x", sides=20, contact=False)
    for x in (-328, -345):
        g.cyl("satin_steel", x, 610, 1053, 23, 10, "x")
    g.cyl("dark_steel", -378, 610, 1053, 22, 48, "x")
    g.cyl("satin_steel", -387, 610, 1053, 7, 241)
    for z in (931, 1175):
        g.cyl("charcoal_metal", -387, 610, z, 12, 14)
    # Rubber service mat with a soft-face mallet and a ratchet.
    g.part("charcoal_rubber", plate(24, 100, 918, 442, 539, 4, 14, 1))
    hand_tools(g)
    # Bins with a lowered pick lip, folded label slot and bulk hardware.
    for i, y in enumerate((-881, -629, -377)):
        tray = plate(105, y, 1004, 340, 236, 176, 12, 3)
        cavity = plate(105, y, 1014, 322, 218, 180, 8)
        notch = face(-61, y, 1074, 31, 181, 124, 21)
        resin = "BinBlue" if i != 1 else "Signal"
        g.part(resin, tray-cavity-notch)
        for sign in (-1, 1):
            g.box(resin, 105, y+sign*117, 1088, 341, 13, 10, 2)
            g.box(resin, -65, y+sign*66, 969, 6, 8, 51, 1)
            g.box(resin, -65, y, 969+sign*23, 6, 138, 6, 1)
        g.box("paper", -65.5, y, 969, 1, 105, 32, contact=False)
        size = 12+i*4
        g.label("Seal", f"M{size}", -66, y, 969, 17)
        fasteners(g.local(105, y, 924), size)


def lockers(room):
    g = room.group("Lockers", origin=(2150, -2300, 0))
    g.box("charcoal_powder_coat", 0, 0, 615, 480, 1060, 1230, 8)
    for y in (-261, 261):
        g.box("MachineBlue", -250, y, 642, 20, 514, 1142, 4)
        louvres(g, -260, y, 1064, 319, 6, "MachineBlue")
        louvres(g, -260, y, 209, 319, 4, "MachineBlue")
        for z in (141, 642, 1124):
            g.cyl("satin_steel", -258, y+251, z, 6, 79)
            g.cyl("dark_steel", -258, y+251, z, 7, 4, contact=False)
        g.box("charcoal_metal", -261.4, y-183, 654, 3, 51, 227, 1, contact=False)
        pull(g, -260, y-183, 654, 156, vertical=True)
        g.cyl("zinc_sheet", -264, y-183, 807, 19, 8, "x")
        g.cyl("charcoal_metal", -269, y-183, 807, 15, 2, "x")
        g.cyl("satin_metal", -273, y-183, 807, 13, 6, "x")
        g.box("charcoal_metal", -276.6, y-183, 807, 1.2, 4, 16, contact=False)
        for z in (555, 753):
            g.cyl("satin_steel", -264, y-183, z, 4, 3, "x", sides=8, contact=False)
        g.box("zinc_sheet", -261.3, y, 934, 3, 142, 46, 1, contact=False)
        g.box("paper", -263.3, y, 934, 1, 128, 35, contact=False)
        g.label("Seal", "B-12" if y < 0 else "B-11", -263.8, y, 934, 18)
    g.box("Joist", 0, 0, 1238, 490, 1069, 16, 4)


def build():
    room = Room("maker_workshop", 3450, "concrete", "cool_paint", fill_mount=(1590, 3230))
    room.colour("Oxblood", "shop_enamel", (.392, .034, .025))
    room.colour("MachineBlue", "shop_enamel", (.062, .143, .282))
    room.colour("Joist", "shop_enamel", (.074, .077, .079))
    room.colour("Conduit", "satin_metal", (.448, .416, .366))
    room.colour("Board", "shop_enamel", (.565, .526, .431))
    room.colour("BinBlue", "graphite_plastic", (.051, .124, .314))
    room.colour("Signal", "shop_enamel", (.772, .343, .034))
    room.surfaces["Stripe"] = "floor_paint"
    room.colour("Band", "gray_rubber", (.644, .654, .592))
    room.colour("Kraft", "corrugated_card", (.51, .302, .17))
    room.colour("Recycled", "corrugated_card", (.397, .243, .138))
    room.colour("Tape", "beige_enamel", (.378, .194, .063))
    room.colour("BuffTape", "beige_enamel", (.395, .249, .137))
    room.colour("Crease", "paper", (.179, .102, .048))
    room.colour("Seal", "brown_webbing", (.046, .034, .026))
    room.colour("CopperSleeve", "gray_rubber", (.51, .077, .015))
    structure(room)
    air_line(room)
    tool_chest(room)
    tool_wall(room)
    bench(room)
    stores(room)
    lockers(room)
    return room
