"""Dimensional inspection room with a bridge measuring machine and a separate optical bench."""

from math import atan2, degrees, hypot

from manifold3d import Manifold

from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import box, face, plate, union
from .architecture import Window, louvres, pull, shell, wall
from .geometry import Room, blank, pin


def structure(room):
    shell(room, 2840, 2290)
    frame = "satin_metal"
    wall(room, 0, 2840, 2290, skirting="Indigo",
         windows=(Window(0, 3970, 1180, 2700, 5, 2, frame),))
    wall(room, 90, 2290, 2840, skirting="Indigo",
         windows=(Window(200, 4200, 1120, 2550, 5, 1, frame),))
    wall(room, 180, 2840, 2290, skirting="Indigo", door=(-1420, 1110, 2180, "Ice", "METROLOGY"),
         windows=(Window(670, 2500, 1920, 2600, 3, 1, frame),))
    wall(room, -90, 2290, 2840, skirting="Indigo",
         windows=(Window(1506, 1750, 1580, 2530, 2, 1, frame),))

    # Slats on a head rail with ladder tapes. The open lower panes admit side light.
    g = room.group("Blinds", 90, (0, 2236, 0))
    g.box("satin_metal", 0, 200, 2585, 108, 4240, 70, 4)
    for i in range(16):
        slat = blank(76, 4198, 4, 1).rotate((0, -24, 0))
        g.part("Ice", slat.translate((0, 200, 2510-54*i)))
    for y in (-1710, -442, 855, 2107):
        g.box("satin_metal", -37, y, 2107, 4, 11, 886)
    g.box("satin_metal", 0, 200, 1661, 90, 4200, 28, 3)

    # A suspended ceiling on a 625 mm module. Leave the two panel lights and
    # the suspension bosses on the slab without crossing them with joint trim.
    rails = [box(x, 0, 0, 8, 4580, .6) for x in range(-2500, 2501, 625)]
    rails += [box(0, y, 0, 5680, 8, .6) for y in range(-1875, 1876, 625)]
    mounts = [box(x, 0, 0, 614, 1174, 2) for x in (-1560, 1560)]
    mounts += [pin(42, 2, 24).translate((0, y, 0)) for y in (-440, 440)]
    seams = (union(rails)-union(mounts)).translate((0, 0, room.ceiling-.3))
    room.group("Ceiling").part("warm_gray_metal", seams, contact=False)
    for x in (-1562.5, 1562.5):
        for y in (-1562.5, 1562.5):
            g = room.group("Diffusers", origin=(x, y, room.ceiling))
            g.box("dark_steel", 0, 0, -10, 550, 550, 20, 4)
            for i in range(4):
                span = 550-109*i
                rim = blank(span, span, 12, 3) - box(0, 0, 0, span-68, span-68, 18)
                g.part("Ice", rim.translate((0, 0, -26)))
            g.box("Ice", 0, 0, -26, 116, 116, 12, 3)
    for yaw in (0, 90):
        d, span = (2840, 4552) if yaw == 0 else (2290, 5680)
        g = room.group("Services", yaw)
        g.box("Indigo", d-6, 0, 1040, 12, span, 90, 3)
        g.box("satin_metal", d-12, 0, 989, 24, span, 12, 2)
        for y in (-1690, -990, 920, 1660):
            g.box("Ice", d-15, y, 1040, 6, 172, 72, 2)
            for side in (-1, 1):
                g.cyl("gray_rubber", d-19, y+side*36, 1040, 25, 2, "x")
                for dy in (-9, 9):
                    g.cyl("black_rubber", d-21, y+side*36+dy, 1040, 3, 2, "x", sides=10)


def level_feet(g, dx, dy):
    """Fixed levelling screws and rubber pads support the frame at 82 mm."""
    for x in (-dx, dx):
        for y in (-dy, dy):
            g.cyl("black_rubber", x, y, 11, 38, 22)
            g.cyl("satin_steel", x, y, 27, 34, 10)
            g.cyl("satin_steel", x, y, 57, 11, 50)
            g.cyl("dark_steel", x, y, 73, 19, 18, sides=6)


def measuring_machine(room):
    """A stationary coordinate measuring machine with a reference sphere and a stepped sample."""
    g = room.group("Gantry", origin=(2300, 590, 0))
    level_feet(g, 304, 763)
    g.box("Indigo", 0, 0, 110, 752, 1740, 56, 6)
    g.part("Ice", plate(0, 0, 471, 746, 1730, 666, 39, 9))
    for y in (-414, 414):
        g.box("gray_rubber", -375, y, 461, 4, 743, 481, 1)
        g.box("Ice", -381, y, 461, 8, 731, 469, 3)
        for z in (265, 657):
            for side in (-1, 1):
                g.cyl("satin_steel", -387, y+side*322, z, 7, 4, "x", sides=8)
        louvres(g, -385, y, 336, 464, 7, "Ice")
    g.box("Indigo", 0, 0, 832, 814, 1772, 56, 7)
    g.box("Platen", 0, 0, 940, 928, 1880, 160, 5)
    # Rails, air-bearing shoes and bridge columns.
    for y in (-800, 800):
        g.box("satin_metal", 0, y, 1036, 864, 102, 32, 3)
        g.box("Indigo", 50, y, 1087, 354, 141, 70, 12)
        g.part("Ice", plate(50, y, 1431, 170, 116, 618, 25, 4))
        g.box("satin_steel", -36, y, 1431, 2, 27, 594)
        g.box("Indigo", 50, y, 1808, 190, 122, 136, 8)
    g.box("Ice", 50, 0, 1808, 172, 1478, 126, 9)
    for y in (-641, 632):
        g.box("Indigo", -37, y, 1854, 2, 135, 14, contact=False)
    g.box("satin_steel", -40, 0, 1808, 8, 1478, 72, 3)
    room.strip("GaugeLight", 2335, 590, 1745, 72, 1320, 24, 8920, 5500, "satin_metal")
    probe_y = -166
    g.box("Indigo", -101, probe_y, 1808, 114, 187, 239, 19)
    g.box("satin_metal", -196, probe_y, 1619, 76, 84, 812, 5)
    carriage = blank(98, 133, 224, 11).translate((-207, probe_y, 1808))
    guide = box(-193, probe_y, 1808, 82, 84, 234)
    g.part("Ice", carriage - guide)
    g.box("Indigo", -196, probe_y, 2049, 82, 92, 48, 8)
    g.cyl("satin_steel", -196, probe_y, 1198, 36, 30)
    g.cyl("charcoal_metal", -196, probe_y, 1156, 28, 54)
    g.cyl("satin_steel", -196, probe_y, 1107, 3, 44, sides=12)
    g.part("Ruby", Manifold.sphere(5, circular_segments=16).translate((-196, probe_y, 1083)))
    for y in range(-555, 560, 185):
        for x in (-332, 0, 332):
            g.cyl("charcoal_metal", x, y, 1020.3, 8, .6, sides=12, contact=False)
    g.box("satin_steel", -187, probe_y, 1030, 132, 182, 20, 3)
    g.box("satin_steel", -187, probe_y, 1057, 75, 102, 34, 2)
    g.cyl("satin_steel", 10, 481, 1029, 58, 18)
    g.cyl("dark_steel", 10, 481, 1100, 9, 124)
    g.part("cream_enamel", Manifold.sphere(26, circular_segments=32).translate((10, 481, 1176)))


def monitor(g):
    """Stationary CAD view of the stepped reference block on the measuring machine."""
    g.part("graphite_plastic", face(170, 0, 1268, 36, 642, 378, 16, 4))
    g.part("Screen", face(151, 0, 1274, 2, 610, 344, 6))
    display = g.local(150, 0, 1274)
    display.box("Toolbar", -.2, 0, 156, .4, 600, 24, contact=False)
    display.box("Toolbar", -.2, 232, 0, .4, 136, 276, contact=False)
    display.box("Toolbar", -.2, 0, -154, .4, 600, 20, contact=False)
    for i, width in enumerate((75, 84, 35, 98, 67, 91, 76, 55)):
        display.box("Trace", -.6, 284-width/2, 114-i*31, .4, width, 6, contact=False)
    def project(w, d, z):
        return [(y-.82*x-63, .32*x+.27*y+1.43*z-39)
                for x, y in ((-w/2, -d/2), (w/2, -d/2), (w/2, d/2), (-w/2, d/2))]

    strokes = []
    for base, high, w, d in ((0, 20, 132, 182), (20, 54, 75, 102)):
        lo, hi = project(w, d, base), project(w, d, high)
        edges = [*zip(lo, hi), *zip(hi, hi[1:]+hi[:1]), (lo[0], lo[1]), (lo[3], lo[0])]
        for (y0, z0), (y1, z1) in edges:
            angle = degrees(atan2(z1-z0, y1-y0))
            line = box(0, 0, 0, .4, hypot(y1-y0, z1-z0), 6).rotate((angle, 0, 0))
            strokes.append(line.translate((-.2, (y0+y1)/2, (z0+z1)/2)))
    display.part("Trace", union(strokes), contact=False)


def control_pedestal(room):
    g = room.group("ControlDesk", origin=(2350, -1080, 0))
    level_feet(g, 295, 393)
    g.box("Indigo", 0, 0, 113, 781, 935, 62, 5)
    g.box("satin_metal", 8, 0, 512, 764, 924, 736, 9)
    for z in (243, 426, 609, 792):
        g.box("Indigo", -389, 0, z, 30, 901, 169, 4)
        pull(g, -404, 0, z+34, 266)
        g.box("Ice", -405, 321, z, 2, 108, 62, contact=False)
        for i, w in enumerate((56, 81, 51)):
            g.box("dark_steel", -406.3, 321, z+12*(1-i), .6, w, 4, contact=False)
    g.box("Ice", 0, 0, 898, 864, 1004, 36, 6)
    g.box("gray_rubber", -137, 0, 918, 438, 863, 4, 1)
    # Stand, monitor, keyboard with function key bank, and hand controller.
    g.box("charcoal_metal", 190, 0, 927, 225, 262, 22, 6)
    g.box("charcoal_metal", 216, 0, 1090, 56, 82, 304, 4)
    monitor(g)
    g.box("graphite_plastic", -154, 74, 927, 172, 489, 14, 5)
    for i in range(6):
        for j in range(17):
            if i == 0 and 4 <= j <= 11:
                continue
            g.box("charcoal_metal", -217+i*25, 278-26*j, 939, 22, 22, 10, 2)
    g.box("charcoal_metal", -217, 83, 939, 22, 199, 10, 2)
    g.part("Ice", plate(-176, -312, 953, 210, 173, 66, 21, 7))
    g.cyl("charcoal_rubber", -188, -344, 993, 31, 14)
    g.cyl("charcoal_metal", -188, -344, 1033, 12, 66)
    g.part("graphite_plastic", Manifold.sphere(22, circular_segments=24).translate((-188, -344, 1060)))
    g.cyl("Amber", -113, -262, 991, 24, 10)
    g.cyl("Ruby", -113, -262, 1006, 16, 20)
    cable = [(-68, 128, 926), (-21, 128, 923), (31, 151, 923), (76, 156, 919),
             (235, 156, 919), (273, 109, 919), (271, 57, 921), (235, 21, 956)]
    for start, end in zip(cable, cable[1:]):
        g.rod("charcoal_rubber", start, end, 3, sides=10)


def stool(room):
    """Five-spoke technician's stool with a height-adjustment spindle and steel foot ring."""
    g = room.group("Stool", origin=(1360, -1206, 0))
    for i in range(5):
        spoke = g.local(0, 0, 0, 12+i*72)
        for y in (-12, 12):
            spoke.cyl("charcoal_rubber", 276, y, 26, 26, 14, "y")
        spoke.cyl("satin_steel", 276, 0, 26, 7, 42, "y")
        spoke.box("dark_steel", 276, 0, 44, 21, 10, 45, 3)
        spoke.rod("satin_steel", (276, 0, 70), (0, 0, 110), 17)
        spoke.cyl("satin_steel", 90, 0, 260, 8, 180, "x")
    g.cyl("charcoal_metal", 0, 0, 159, 37, 142)
    g.cyl("satin_steel", 0, 0, 350, 26, 240)
    g.part("satin_steel", lathe([(176, 251), (186, 251), (190, 260), (186, 269),
                                 (176, 269), (172, 260)], 56))
    g.cyl("charcoal_metal", 0, 0, 483, 167, 26, sides=56)
    cushion = lathe([(0, 496), (164, 496), (173, 501), (180, 513), (180, 543), (168, 555),
                     (130, 560), (0, 560)], 56)
    g.part("IndigoVinyl", cushion)
    g.rod("black_rubber", (0, 0, 482), (65, 207, 449), 8)


def optics_bench(room):
    g = room.group("OpticalBench", 180, (-2400, -443, 0))
    level_feet(g, 296, 922)
    for x in (-296, 296):
        for y in (-922, 922):
            g.box("satin_metal", x, y, 465, 78, 85, 766, 4)
        g.box("Ice", x, 0, 782, 69, 1759, 132, 5)
    g.box("Indigo", 0, 0, 258, 648, 1759, 46, 5)
    g.box("Ice", 0, 0, 877, 773, 2058, 58, 6)
    g.box("Platen", 0, 0, 957, 668, 1162, 102, 8)
    for y in (-411, 411):
        g.box("gray_rubber", 0, y, 297, 532, 682, 32, 10)
        g.box("Ice", 0, y, 457, 533, 677, 288, 14)
        g.box("Indigo", 0, y, 622, 557, 695, 42, 9)
        pull(g, -266.5, y, 506, 166)
    # Binocular inspection scope on a laboratory post.
    g.box("Ice", 0, 0, 1033, 392, 346, 50, 14)
    g.cyl("charcoal_powder_coat", -41, 0, 1060, 128, 4, sides=48)
    post = pin(25, 424, 24).translate((157, 0, 1270))
    objective = pin(71, 210, 40).translate((-52, 0, 1298))
    focus = pin(38, 174, 24).rotate((90, 0, 0)).translate((61, 0, 1322))
    arm = blank(262, 125, 102, 12).translate((54, 0, 1320))
    g.part("satin_steel", post)
    g.part("Ice", objective)
    g.part("charcoal_metal", focus)
    g.part("Indigo", arm - post - objective - focus)
    g.cyl("charcoal_metal", -52, 0, 1166, 51, 54)
    g.cyl("satin_metal", -52, 0, 1132, 33, 14)
    for side in (-1, 1):
        g.cyl("gray_rubber", 61, side*102, 1322, 42, 30, "y")
        g.rod("Ice", (-52, side*28, 1370), (-137, side*35, 1472), 30)
        g.rod("black_rubber", (-137, side*35, 1472), (-186, side*39, 1531), 24)
    # Pairs of dial gauges and machined ring standards.
    for y, r in ((-392, 68), (-230, 54), (294, 86), (474, 58)):
        ring = lathe([(r*.74, 0), (r-4, 0), (r, 4), (r, 41), (r-3, 44), (r*.74, 44)], 36)
        g.part("satin_steel", ring.translate((-64, y, 1008)))
    for y in (-756, 756):
        g.box("Indigo", 0, y, 949, 208, 153, 86, 8)
        g.cyl("satin_steel", 0, y, 1102, 8, 220)
        g.cyl("satin_steel", -48, y, 1196, 9, 114, "x")
        g.cyl("charcoal_metal", -105, y, 1196, 57, 42, "x", sides=36)
        g.cyl("Ice", -127, y, 1196, 50, 2, "x", sides=36)
        g.rod("Ruby", (-130, y, 1196), (-130, y-21, 1224), 2, sides=8)

    # Pinned calibration sheets on a rail beneath the clerestory.
    g = room.group("BenchRecords", 180, (-2840, -586, 0))
    g.part("satin_metal", face(-10, 0, 1540, 20, 1250, 525, 14, 3))
    g.box("Indigo", -27, 0, 1767, 14, 1238, 53, 3)
    for i, y in enumerate((-450, -152, 145, 449)):
        g.box("paper", -20.7, y, 1511, 1.4, 266, 393, contact=False)
        g.box("Indigo", -21.8, y, 1669, .8, 215, 18, contact=False)
        g.box("dark_steel", -25, y, 1714, 10, 63, 48, 2)
        for j in range(5):
            g.box("graphite_plastic", -21.8, y+8, 1354+j*26, .8, 164+9*((j+i) % 4), 6, contact=False)
        if i % 2:
            for j in range(7):
                h = 102-17*abs(j-3)
                g.box("Indigo", -21.8, y-78+j*26, 1520+h/2, .8, 17, h, contact=False)
        else:
            ring = pin(65, .8, 36)-pin(46, 2, 36)
            g.part("dark_steel", ring.rotate((0, 90, 0)).translate((-21.8, y, 1572)), contact=False)


def supply_wall(room):
    """Closed sample storage and the room air handler under removable service covers."""
    # Reference the cabinet front. A shallow carcass leaves space for a 561 mm leaf
    # to open even beside the long end of the half-ring bench.
    g = room.group("Cupboards", -90, (-740, -1856, 0))
    g.box("Indigo", 210, 0, 60, 365, 2260, 120, 3)
    g.box("Ice", 215, 0, 1191, 430, 2310, 2142, 7)
    for y in (-858, -286, 286, 858):
        g.box("gray_rubber", -1.5, y, 1190, 3, 567, 2110)
        g.part("Ice", face(-16.5, y, 1190, 27, 561, 2104, 11, 4))
        g.box("Indigo", -32.5, y, 1629, 5, 551, 89, 2)
        g.box("satin_metal", -35.5, y, 1629, 1, 119, 60)
        g.box("paper", -36.5, y, 1629, 1, 100, 46, contact=False)
        for z in (1637, 1621):
            g.box("dark_steel", -37.3, y, z, .6, 59, 4, contact=False)
        dx = 196 if abs(y) == 858 else -196
        handle_y = y+dx if y < 0 else y-dx
        pull(g, -30, handle_y, 1000, 417, vertical=True)
        g.cyl("dark_steel", -34.5, handle_y, 1277, 14, 9, "x")
        louvres(g, -30, y, 407, 364, 6, "Ice")
    g = room.group("AirHandler", -90, (1310, -2020, 0))
    g.box("satin_metal", 0, 0, 79, 446, 807, 158, 7)
    g.box("Ice", 0, 0, 832, 489, 924, 1348, 15)
    g.box("Indigo", -249.5, 0, 1163, 10, 894, 179, 3)
    g.box("Screen", -257.5, 0, 1163, 6, 284, 92, 2)
    g.cyl("Amber", -262.5, 217, 1163, 21, 16, "x")
    louvres(g, -244.5, 0, 591, 763, 31, "satin_metal")
    louvres(g, -244.5, 0, 1393, 763, 7, "Ice")


def build():
    room = Room("inspection_lab", 3160, "terrazzo", "ivory_paint", fill_mount=(1560, 3160))
    room.colour("Ice", "beige_enamel", (.764, .805, .835))
    room.colour("Indigo", "charcoal_powder_coat", (.063, .141, .308))
    room.colour("IndigoVinyl", "gray_rubber", (.075, .136, .295))
    room.colour("Platen", "slate", (.43, .46, .52))
    room.colour("Amber", "beige_enamel", (.99, .45, .024))
    room.colour("Ruby", "graphite_plastic", (.72, .014, .016))
    # Low-level panel emission marks the electronics without adding another area light.
    glass = (.013, .019, .026)
    room.colour("Screen", "charcoal_metal", glass, emission=(.009, .023, .051))
    room.colour("Toolbar", "charcoal_metal", glass, emission=(.027, .074, .136))
    room.colour("Trace", "charcoal_metal", glass, emission=(.16, .179, .19))
    structure(room)
    measuring_machine(room)
    control_pedestal(room)
    stool(room)
    optics_bench(room)
    supply_wall(room)
    return room
