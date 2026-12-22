"""Cable carriers, pneumatic services and metrology accessories. Dimensions in mm."""

from math import cos, pi, sin

from manifold3d import Manifold

from code_assets_gen.curves import tube
from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import face, plate
from .geometry import blank


def socket_head(g, x, y, z, r, axis="x"):
    """Counterbored socket screws on a front or horizontal surface."""
    for finish, radius, depth, length, sides in (("dark_steel", r, 0, .75, 16),
                                                  ("satin_steel", .82*r, .4, 1., 16),
                                                  ("black_rubber", .43*r, 1., .4, 6)):
        g.cyl(finish, x-(axis == "x")*depth, y, z+(axis == "z")*depth,
              radius, length, axis, sides=sides, contact=False)


def air_lines(g, probe_y):
    """A 24 mm pitch energy chain, supported by a trough on the bridge."""
    g.box("satin_metal", 10, 293, 1875, 76, 537, 8, 1.5)
    g.box("Indigo", 10, 48, 1892, 62, 41, 26, 3)
    lower, upper, bend = 1893, 2001, 54
    y0, end = 82, 514
    links = [(y, lower, 0) for y in range(y0, end, 24)]
    for i in range(8):
        angle = i*pi/7
        links.append((end+bend*sin(angle), lower+bend*(1-cos(angle)), i*180/7))
    links += [(y, upper, 180) for y in range(end-24, probe_y+15, -24)]
    link = blank(6, 23, 27, 2)
    for y, z, angle in links:
        for x in (-14, 34):
            g.part("charcoal_rubber", link.rotate((angle, 0, 0)).translate((x, y, z)), contact=False)
        g.cyl("dark_steel", -18, y, z, 4, 2, "x", sides=10, contact=False)
        g.part("graphite_plastic", blank(44, 12, 4, 1).translate((0, 0, -10))
               .rotate((angle, 0, 0)).translate((10, y, z)), contact=False)
    # The two live ends terminate at a connector plate on top of the moving head.
    g.box("Indigo", 10, probe_y, upper, 66, 69, 38, 5)
    g.box("satin_metal", -52, probe_y, upper-11, 124, 63, 10, 2)
    g.box("satin_metal", -102, probe_y, 1958, 24, 61, 68, 4)
    for dx, material in ((-11, "black_rubber"), (9, "Air")):
        path = [(10+dx, y0-19, lower), (10+dx, 344, lower),
                (10+dx, end-18, lower), (10+dx, end+32, lower+10),
                (10+dx, end+bend, lower+bend), (10+dx, end+32, upper-10),
                (10+dx, end-18, upper), (10+dx, 202, upper),
                (10+dx, probe_y, upper)]
        g.part(material, tube(path, 7, steps=96, sides=8), contact=False)
        path = [(10+dx, probe_y, upper+12), (-9+dx, probe_y, 2050),
                (-56, probe_y+dx, 2063), (-101, probe_y+dx, 2028),
                (-102, probe_y+dx, 1942)]
        g.part(material, tube(path, 5.5, steps=28), contact=False)
        g.cyl("satin_steel", -102, probe_y+dx, 1940, 9, 25, sides=6, contact=False)
    for offset in (0, 22):
        path = [(-95-offset, probe_y-77, 1922), (-92-offset, probe_y-109, 2005),
                (-132-offset, probe_y-83, 2110), (-191-offset, probe_y-11, 2118),
                (-193-offset, probe_y+8, 2068)]
        g.part("charcoal_rubber", tube(path, 5, steps=37), contact=False)
        g.cyl("satin_metal", -193-offset, probe_y+8, 2077, 9, 12, sides=6, contact=False)
    # A flexible service loop on the outboard shoe, with a clipped air hose.
    for x, radius, finish in ((42, 9, "black_rubber"), (68, 5, "Air")):
        path = [(x, 854, 1091), (x, 946, 1102), (x-56, 1015, 984),
                (x-86, 1027, 630), (x-53, 1021, 384), (x+67, 966, 360),
                (x+88, 862, 457)]
        g.part(finish, tube(path, radius, steps=67))
        g.cyl("satin_steel", x, 880, 1091, radius+5, 24, "y", sides=8, contact=False)


def gantry(g, probe_y):
    air_lines(g, probe_y)
    for y in (-800, 800):
        # Brushed rail, bearing seals and bellows compressed at the bridge shoe.
        g.box("dark_steel", 0, y, 1052.7, 850, 44, 1.4, contact=False)
        for x in (-259, 306):
            for j in range(-7, 8):
                g.box("charcoal_rubber", x+j*10, y, 1061, 9, 60, 16, 2, contact=False)
        for x in (-127, 227):
            g.box("gray_rubber", x, y, 1086, 4, 127, 62, 1, contact=False)
        for dy in (-42, 42):
            for x in (-395, -214, 295, 395):
                socket_head(g, x, y+dy, 1052, 6, "z")
            socket_head(g, -127, y+dy, 1090, 6)
            for z in (1768, 1848):
                socket_head(g, -45, y+dy, z, 6)
        for z in (1145, 1718):
            g.part("Indigo", plate(50, y, z, 179, 127, 35, 23, 2))
            g.part("satin_metal", plate(50, y, z, 182, 129, 7, 23, 1), contact=False)
        g.box("gray_rubber", -36, y+26, 1431, 2, 6, 548, contact=False)
        g.box("satin_metal", -47, y, 1807, 4, 76, 44, 1, contact=False)
    for z in (1770, 1846):
        g.box("charcoal_metal", -39, 0, z, 5, 1470, 6, 1, contact=False)
    g.box("satin_metal", -45, 0, 1821, 2, 1449, 20, contact=False)
    for i in range(-71, 72):
        g.box("dark_steel", -46.3, 10*i, 1824, .6, 1, 15 if i % 5 == 0 else 8, contact=False)
    for dy in (-53, 53):
        for z in (1712, 1904):
            socket_head(g, -256, probe_y+dy, z, 5)
    g.part("Indigo", face(-258, probe_y, 1841, 4, 115, 62, 7, 1), contact=False)
    g.label("Ice", "CMM", -260.2, probe_y, 1850, 24)
    g.label("Ice", "07   /   CNC", -260.2, probe_y, 1825, 7)
    for i, material in enumerate(("satin_metal", "GreenLamp", "satin_metal")):
        g.cyl(material, -257.5, probe_y+17*i-17, 1779, 5, 3, "x", sides=16, contact=False)
    for z in (1224, 1687):
        g.part("gray_rubber", plate(-196, probe_y, z, 88, 94, 14, 12, 2), contact=False)
    for z, r, finish in ((1201, 36.5, "charcoal_metal"), (1180, 32, "satin_steel"),
                         (1160, 29, "satin_steel"), (1147, 29, "Ruby"), (1134, 29, "gray_rubber")):
        g.cyl(finish, -196, probe_y, z, r, 5, sides=32, contact=False)
    g.cyl("satin_steel", -196, probe_y, 1124, 9, 10, sides=20)
    for step in range(26):
        g.box("dark_steel", -234.5, probe_y+21, 1267+step*15, 1, 15 if step % 5 == 0 else 7, 1,
              contact=False)
    # M8 grid inserts and two hold-downs outside the probe's working envelope.
    for y in range(-600, 601, 150):
        for x in (-350, -50, 100, 250, 400):
            g.cyl("satin_metal", x, y, 1020.3, 7.7, .6, sides=16, contact=False)
            g.cyl("dark_steel", x, y, 1020.8, 4.5, .4, sides=12, contact=False)
    for sign in (-1, 1):
        y = probe_y+sign*132
        g.box("satin_steel", -187, y+sign*25, 1030, 39, 40, 20, 2)
        g.box("dark_steel", -187, y-sign*10, 1045, 34, 95, 10, 1.5)
        g.cyl("satin_steel", -187, y, 1039, 6, 38)
        g.cyl("satin_steel", -187, y, 1054, 12, 8, sides=6)
    # Filter/regulator controls on the right service door.
    g.part("charcoal_metal", face(-388, -435, 576, 6, 445, 92, 8, 2), contact=False)
    g.label("Ice", "AIR    /    MPa", -391.3, -321, 592, 13)
    g.label("Ice", "0.45    -    0.55", -391.3, -321, 563, 11)
    g.cyl("satin_metal", -390, -463, 576, 34, 10, "x")
    dial(g, -403, -463, 576, 34, 101)
    for y in (-554, -603):
        g.cyl("satin_metal", -392, y, 576, 20, 14, "x")
        g.cyl("charcoal_metal", -407, y, 576, 16, 18, "x", sides=16)
        g.box("Ice", -416.6, y, 582, 1.2, 3, 12, contact=False)
    g.part("Indigo", face(-465, 662, 948, 2, 406, 71, 4), contact=False)
    g.label("Ice", "METROLOGY     /     07", -466.2, 662, 948, 22)
    for dy in (-186, 186):
        socket_head(g, -466, 662+dy, 948, 4)


def dial(g, x, y, z, r, angle):
    unit = g.local(x, y, z)
    unit.cyl("satin_steel", 5, 0, 0, r, 15, "x", sides=40)
    unit.cyl("black_rubber", -2.5, 0, 0, .90*r, 1, "x", sides=40, contact=False)
    unit.cyl("Ice", -3.2, 0, 0, .85*r, .4, "x", sides=40, contact=False)
    for i in range(41):
        a = (i-20)*pi/24
        unit.rod("charcoal_metal", (-3.6, .79*r*sin(a), .79*r*cos(a)),
                 (-3.6, (.59 if i % 5 == 0 else .69)*r*sin(a), (.59 if i % 5 == 0 else .69)*r*cos(a)),
                 .024*r if i % 5 == 0 else .015*r, sides=5, contact=False)
    unit.part("Ruby", blank(2, 3, .87*r, .5).translate((-5, 0, r*.25)).rotate((angle, 0, 0)),
              contact=False)
    unit.cyl("dark_steel", -6, 0, 0, .1*r, 4, "x", sides=14, contact=False)


def microscope(g):
    """Focus wheels, retaining rings, pivot locks and lamp power lead."""
    for sign in (-1, 1):
        g.cyl("satin_metal", 61, sign*118, 1322, 31, 5, "y", contact=False)
        g.cyl("charcoal_metal", 61, sign*122, 1322, 14, 4, "y", contact=False)
        for i in range(24):
            a = i*pi/12
            g.cyl("charcoal_rubber", 61+42*cos(a), sign*102, 1322+42*sin(a), 2, 26, "y",
                  sides=6, contact=False)
        g.rod("satin_metal", (-131, sign*34, 1465), (-144, sign*36, 1480), 31, contact=False)
        g.rod("charcoal_rubber", (-181, sign*39, 1526), (-192, sign*40, 1538), 32, contact=False)
        g.rod("black_rubber", (-192, sign*40, 1538), (-193, sign*40, 1539), 19, contact=False)
    for z in (1078, 1241, 1386, 1474):
        g.cyl("dark_steel", 157, 0, z, 34, 15)
        g.cyl("graphite_plastic", 157, 43, z, 9, 25, "y", sides=12)
    for z in (1197, 1233, 1380):
        g.cyl("dark_steel", -52, 0, z, 71.5, 6, sides=48, contact=False)
    g.label("Indigo", "10x", -123, 0, 1292, 15)
    g.part("Ice", lathe([(37, 0), (68, 0), (74, 9), (74, 29), (44, 29), (37, 19)], 48)
           .translate((-52, 0, 1146)))
    path = [(12,-19,1168), (85,-66,1156), (151,-54,1209), (193,-16,1236),
            (239,-50,1137), (225,-108,1013), (173,-407,1013), (119,-578,985), (98,-725,910)]
    g.part("black_rubber", tube(path, 4, steps=72))
    for y in (-756, 756):
        dial(g, -131, y, 1196, 57, 12 if y < 0 else -23)
        g.cyl("dark_steel", 0, y, 1196, 17, 39)
        g.cyl("charcoal_metal", 0, y+23, 1196, 10, 23, "y")
        g.cyl("satin_metal", -105, y, 1103, 9, 77)
        g.cyl("satin_steel", -105, y, 1139, 16, 19)
        g.cyl("satin_steel", -105, y, 1040, 5, 53)


def desk(g):
    """Controller bellows, a machine stop, rubber keys and a cable grommet."""
    # A compact pointing device on the open side of the keyboard.
    mouse = g.local(-176, 371, 920, yaw=6)
    mouse.part("black_rubber", plate(0, 0, 4, 114, 67, 8, 31, 2))
    crown = Manifold.sphere(1, 40).scale((57, 33.5, 32)).translate((0, 0, 7))
    mouse.part("graphite_plastic", crown.trim_by_plane((0, 0, 1), 8))
    mouse.part("charcoal_rubber", tube([(6, 0, 39), (25, 0, 36), (42, 0, 28), (56, 0, 13)],
                                       1.3, steps=16, sides=8), contact=False)
    mouse.cyl("black_rubber", 21, 0, 32, 9, 7, "y", contact=False)
    mouse.cyl("satin_metal", 21, 0, 32, 9.3, 2, "y", contact=False)
    for i in range(4):
        g.cyl("charcoal_rubber", -188, -344, 998+i*5, 32-i*5, 4, sides=32, contact=False)
    for i in range(3):
        for j in range(2):
            g.box("Indigo" if i != 2 else "gray_rubber", -188-i*26, -251-j*26, 989,
                  21, 21, 6, 2, contact=False)
    g.cyl("Ruby", -113, -262, 1016, 21, 12, sides=28)
    g.cyl("charcoal_metal", -118, -361, 991, 21, 10)
    g.cyl("gray_rubber", -118, -361, 1004, 16, 16, sides=17)
    g.box("charcoal_rubber", -281, -312, 954, 2, 160, 3, contact=False)
    g.cyl("charcoal_rubber", 306, -363, 917, 38, 2, sides=36)
    for y in (-290, -217):
        g.box("graphite_plastic", 191, y, 1137, 7, 34, 60, 3, contact=False)
        g.box("black_rubber", 206, y, 1128, 24, 20, 16, 3, contact=False)
        g.part("charcoal_rubber", tube([(212, y, 1128), (252, y, 1127), (285, y+12, 1094),
                                        (306, y+33, 953), (310, y-8, 924), (306, -361, 918)], 4))
    # Plug into the actual side outlet of the wall service rail.
    g.cyl("graphite_plastic", 447, 54, 1040, 21, 45, "x", contact=False)
    g.part("black_rubber", tube([(430,54,1040), (405,54,1034), (408,33,965),
                                 (379,-32,934), (355,-240,921), (322,-361,918)], 4), contact=False)
    g.part("Indigo", tube([(-73,-324,959), (5,-327,947), (11,-390,930),
                           (85,-426,923), (218,-439,923), (303,-408,923), (313,-368,918)], 6))
    for y in range(-120, 131, 10):
        g.box("black_rubber", 171, y, 1457, 14, 4, 1, contact=False)
    for i in range(5):
        g.box("gray_rubber", 151, -280+15*i, 1091, 2, 8, 3, contact=False)
    g.cyl("GreenLamp", 151, -296, 1091, 2.5, 2, "x", sides=12, contact=False)


def air_return(room):
    """Low return under the blinds, split filters and differential pressure indicator."""
    g = room.group("Return", 90, (0, 2290, 0))
    g.part("Ice", face(-44, 0, 468, 88, 2072, 576, 20, 6))
    g.box("satin_metal", -91, 0, 468, 6, 2042, 539, 1)
    for y in (-465, 465):
        g.box("charcoal_metal", -96, y, 468, 4, 875, 440, 1)
        for dy in (-278, 0, 278):
            g.box("satin_metal", -102, y+dy, 468, 8, 10, 440, contact=False)
        for i in range(24):
            g.part("Ice", blank(25, 874, 6, 1).rotate((0, -23, 0))
                   .translate((-110, y, 261+i*18)))
        for dy in (-456, 456):
            for dz in (-234, 234):
                socket_head(g, -94, y+dy, 468+dz, 6)
    g.box("Ice", -105, 0, 237, 22, 1848, 22, 2)
    g.box("Ice", -105, 0, 699, 22, 1848, 22, 2)
    for y in (-913, 0, 913):
        g.box("Ice", -105, y, 468, 22, 22, 440, 2)
    dial(g, -105, -969, 649, 36, 46)
    g.label("Indigo", "Pa", -95, -969, 587, 16)
    for y in (-1782, 1550):
        # Clip-on cover joints along the surface service trunking.
        g = room.group("Services", 90)
        g.box("satin_metal", 2275.5, y, 1040, 5, 8, 91, 1, contact=False)
    for y in (-1749, 1480, 2140):
        # Braided blind lift cords with a pair of moulded end stops.
        g = room.group("Blinds", 90, (0, 2236, 0))
        for dy in (-5, 5):
            g.cyl("gray_rubber", -40, y+dy, 2108, 1.5, 900, sides=6, contact=False)
        g.cyl("Ice", -40, y, 1650, 8, 23, sides=10, contact=False)
    g.part("gray_rubber", tube([(-44,-1860,2552), (-54,-1861,2081), (-63,-1865,1577),
                                (-63,-1856,1362), (-62,-1820,1361), (-56,-1817,1690),
                                (-47,-1816,2552)], 2.2, steps=104, sides=8), contact=False)
    g.box("Ice", -62, -1839, 1354, 26, 53, 37, 8, contact=False)
