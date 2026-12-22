"""The maintenance station. Tools hang from the board or sit on dedicated clipped rails."""

from math import cos, pi, sin

from manifold3d import CrossSection
import numpy as np

from code_assets_gen.curves import tube
from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import box, face, plate, shaft
from .geometry import blank, pin


def hand_tools(g):
    """A soft-face mallet and a reversible ratchet resting on the service mat."""
    mallet = g.local(-63, -4, 954, yaw=12)
    haft = lathe([(0, 0), (13, 0), (17, 3), (17, 15), (15, 33), (14, 98),
                  (11, 184), (12, 236), (16, 266), (16, 337), (0, 338)], 24)
    mallet.part("ash", haft.rotate((-86.7, 0, 0)).translate((0, -76, -17)))
    mallet.cyl("black_rubber", 0, 226, 0, 32, 120, "x")
    for side in (-1, 1):
        end = lathe([(0, 0), (32, 0), (34, 2), (34, 16), (31, 19), (0, 19)], 32)
        mallet.part("cream_enamel", end.rotate((0, 90*side, 0)).translate((64*side, 226, 0)))
        mallet.cyl("satin_steel", 62*side, 226, 0, 33, 4, "x")
        mallet.cyl("dark_steel", 49*side, 226, 0, 32.6, 5, "x", contact=False)
    ratchet = g.local(93, 18, 935, yaw=-13)
    ratchet.cyl("satin_steel", 0, 117, 0, 10, 296, "y")
    grip = lathe([(0, 0), (10, 0), (15, 4), (15, 93), (12, 110),
                  (14, 119), (15, 121), (15, 129), (12, 132), (0, 132)], 24)
    ratchet.part("Oxblood", grip.rotate((-90, 0, 0)).translate((0, -71, 0)))
    for y in (-59, -53, -47, 54):
        ratchet.cyl("black_rubber", 0, y, 0, 15.3, 3, "y", contact=False)
    ratchet.part("satin_steel", plate(0, 259, 0, 57, 77, 30, 27, 2))
    ratchet.cyl("dark_steel", 0, 269, 18, 20, 6)
    ratchet.box("satin_steel", 0, 269, 29, 13, 13, 16, 1)
    ratchet.part("dark_steel", plate(0, 236, 17, 23, 11, 4, 5, 1), contact=False)


def fasteners(g, size):
    """Three bins of bulk hardware. Build one turned profile per size and reuse it."""
    if size == 12:
        head = lathe([(0, 0), (9, 0), (11, 1), (11, 7), (9, 8), (0, 8)], 24)
        head ^= pin(10.7, 10, 6).translate((0, 0, 4))
        stem = lathe([(0, -36), (5, -36), (6, -35), (6, 0), (0, 0)], 12)
        part = head + stem
        pitch, rows, cols, finish = 44, 7, 5, "dark_steel"
    elif size == 16:
        core = lathe([(8, -7), (11.6, -7), (14.7, -5), (14.7, 5), (11.6, 7),
                      (8, 7), (7, 6), (7, -6)], 24)
        part = core ^ pin(13.85, 16, 6)
        pitch, rows, cols, finish = 35, 8, 5, "satin_steel"
    else:
        part = lathe([(11, -1.5), (18, -1.5), (18.5, -1), (18.5, 1),
                      (18, 1.5), (11, 1.5), (10.5, 1), (10.5, -1)], 20)
        pitch, rows, cols, finish = 42, 7, 5, "zinc_sheet"
    # The low lip exposes the first row. The back of the pile sits higher.
    bed = blank(287, 201, 69, 14).rotate((0, -3, 0)).translate((0, 0, 42))
    g.part("charcoal_metal", bed, contact=False)
    rng = np.random.default_rng(419+size)
    for n in range(rows*cols):
        row, col = divmod(n, cols)
        a = rng.uniform(0, 2*pi)
        x = (row-(rows-1)/2)*pitch + rng.uniform(-8, 8)
        y = (col-2)*(38 if size == 12 else pitch) + rng.uniform(-5, 5)
        z = 81 + .059*x + 4*sin(a)
        if size == 12:
            rotation = (14*cos(a), 74+25*sin(a), rng.uniform(0, 360))
            g.part(finish, part.translate((0, 0, 12)).rotate(rotation).translate((x, y, z)), contact=False)
        elif size == 16:
            rotation = (19*sin(3*a), 29*cos(a), n*37)
            g.part(finish, part.rotate(rotation).translate((x, y, z)), contact=False)
            if n % 3:
                loose = part.rotate((29*cos(a), 18*sin(a), 57*n))
                g.part(finish, loose.translate((x+10, y-7, z+13)), contact=False)
        else:
            # Tilt each short stack together so that the bores line up.
            for layer in range(2+n % 4):
                stock = part.translate((0, 0, layer*3.25)).rotate((12*sin(a), 25*cos(a), n*23))
                g.part(finish, stock.translate((x, y, z)), contact=False)


def combination_spanner(length):
    """Stamped silhouette with an open jaw and a box end that hangs on the pin."""
    size = length*.104
    shank = blank(7, size*.64, length, 1.5).translate((0, 0, -length*.5))
    ring = shaft(0, 0, 0, size*.81, 8)
    jaw = shaft(0, 0, -length, size, 8)
    slot = box(0, 0, -size*.57, 12, size, size*1.50).rotate((17, 0, 0))
    jaw -= slot.translate((0, 0, -length))
    return (shank + ring + jaw - shaft(0, 0, 0, size*.47, 11)).simplify(.015)


def spanners(g):
    y = 2265
    for i, length in enumerate((380, 355, 326, 304, 279, 251, 237, 216, 197, 186, 165, 151, 138)):
        z = 1844
        radius = length*.104
        g.cyl("dark_steel", 2412, y, z, 4, 74, "x", sides=12)
        g.cyl("dark_steel", 2375, y, z, 7, 6, "x", sides=12)
        ring = z+4-radius*.47
        g.part("satin_steel", combination_spanner(length).translate((2400, y, ring)))
        g.box("zinc_sheet", 2396, y, ring-length*.5, 1, radius*.37, length*.51, contact=False)
        g.cyl("dark_steel", 2395, y, ring-length*.79, min(3., radius*.13), 1.6,
              "x", sides=8, contact=False)
        y -= max(51, round(radius*2.43))
    # A service bar and a shorter extension stand to the left of the wrench set.
    for y, length in ((2395, 398), (2349, 298)):
        g.cyl("satin_metal", 2413, y, 1826, 7, 72, "x")
        g.cyl("dark_steel", 2395, y, 1818-length/2, 8, length)
        g.cyl("satin_steel", 2395, y, 1820-length, 13, 26)
        g.cyl("Oxblood", 2395, y, 1766, 15, 108)


def drivers(g):
    rail = 1276
    g.box("charcoal_powder_coat", 2383, 1378, rail, 114, 817, 24, 4)
    g.box("zinc_sheet", 2324, 1378, rail+4, 4, 806, 13, 1)
    for i, (size, grip) in enumerate(((14, 103), (16, 114), (16, 118), (14, 100),
                                      (13, 93), (17, 125), (15, 104), (12, 80), (14, 96))):
        y = 1710-i*82
        start = rail+83+(i%3)*13
        g.cyl("satin_steel", 2361, y, (rail+start)/2-15, 4.8, start-rail+30, sides=12)
        g.cyl("dark_steel", 2361, y, rail+16, 13, 16, sides=16)
        handle = lathe([(0, 0), (size, 0), (size+3, 4), (size+2, 12), (size-2, 17),
                        (size-2, 32), (size+2, 45), (size+2, grip-10), (size, grip), (0, grip)], 16)
        colour = ("Signal", "Oxblood", "black_rubber", "Oxblood")[i % 4]
        g.part(colour, handle.translate((2361, y, start)))
        g.cyl("black_rubber", 2361, y, start+grip+3, size, 6, sides=16)
        for side in (-1, 1):
            g.box("charcoal_rubber", 2360-size, y+side*6, start+(grip+31)/2, 4, 5,
                  grip-57, 1.5, contact=False)
    for side in (-1, 1):
        g.box("charcoal_metal", 2430, 1378+side*382, 1325, 20, 33, 74, 2)
        g.cyl("satin_steel", 2418, 1378+side*382, 1341, 6, 6, "x", sides=6, contact=False)


def pliers(g, y, z, length, jaw, grip):
    """A pivot and opposed forged jaws, with two swept insulated handles."""
    g.cyl("dark_steel", 2412, y, z, 7, 66, "x", sides=12)
    for side in (-1, 1):
        x = 2394 + 5*side
        path = [(x, y+side*4, z+6), (x, y+side*19, z-28), (x, y+side*26, z-65),
                (x, y+side*38, z-length+7), (x, y+side*42, z-length)]
        g.part("dark_steel", tube(path[:3], 8, steps=10, sides=10))
        g.part(grip, tube(path[1:], 12, steps=18, sides=12))
        g.cyl("black_rubber", x, y+side*19, z-33, 15, 11, sides=16)
        g.cyl("charcoal_rubber", x, y+side*42, z-length, 12, 7, sides=16)
        # A flat gripping face, wire cutter and tapered tip on each forging.
        tip = 6 if jaw > 70 else 12
        outline = [(2, 6), (19, 6), (20, 19), (17, 31), (tip, jaw-2), (1, jaw),
                   (1, jaw*.62), (5, jaw*.58), (7, jaw*.49), (4, jaw*.4), (2, jaw*.39)]
        forging = CrossSection([outline]).extrude(14).translate((0, 0, -7))
        forging = forging.rotate((90, 0, 90))
        if side < 0:
            forging = forging.mirror((0, 1, 0))
        g.part("satin_steel", forging.translate((2394, y, z)))
        for dz in range(jaw-6, int(jaw*.66), -5):
            g.box("dark_steel", 2386.6, y+side*3.5, z+dz, .8, 5, 1, contact=False)
    g.cyl("satin_steel", 2394, y, z, 21, 23, "x")
    g.cyl("dark_steel", 2380, y, z, 9, 6, "x", sides=8)


def sockets(g):
    for i, (y0, count) in enumerate(((2307, 15), (1616, 16), (956, 10))):
        width = 42*count + 17
        y = y0-(count-1)*21
        g.box("charcoal_metal", 2376, y, 1118, 130, width, 26, 3)
        g.box("zinc_sheet", 2311, y, 1134, 5, width, 16, 1)
        for n in range(count):
            y = y0 - n*42
            radius = 17.5 - .50*n
            height = 58 + 18*(i % 2) - 1.45*n
            sleeve = lathe([(0, 0), (radius-1, 0), (radius, 3), (radius, 10),
                            (radius-2, 12), (radius-2, 15), (radius, 17),
                            (radius, height-2), (radius-2, height), (radius-5, height),
                            (radius-5, height-16), (0, height-16)], 16)
            g.part("satin_steel", sleeve.translate((2340, y, 1131)))
            g.cyl("dark_steel", 2340, y, 1144.5, radius-1, 2.7, sides=16, contact=False)
    # Offset rail at the back for the long impact set.
    g.box("Oxblood", 2413, 2080, 1222, 54, 651, 14, 2)
    for j in range(12):
        y = 2360-51*j
        g.cyl("charcoal_metal", 2406, y, 1274, 20-0.42*j, 90, sides=16)
        g.cyl("zinc_sheet", 2406, y, 1252, 20.2-0.42*j, 7, sides=16, contact=False)


def tape_measure(g, y, z, size):
    g.cyl("dark_steel", 2420, y, z, 8, 60, "x")
    g.part("black_rubber", face(2390, y, z, 49, size, size*.95, size*.32, 4))
    g.part("Signal", face(2363, y+4, z+2, 9, size*.85, size*.77, size*.28, 2))
    g.cyl("charcoal_metal", 2356, y+7, z, size*.244, 7, "x")
    g.label("cream_enamel", "8 m" if size > 100 else "5 m", 2352.5, y+7, z, size*.129)
    g.box("black_rubber", 2389, y-size*.43, z+size*.19, 21, 23, 32, 4, contact=False)
    g.box("zinc_sheet", 2384, y-size*.44, z-size*.46, 29, 24, 17, 2)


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
    holes = [CrossSection.circle(4.5, circular_segments=8).translate((y, z))
             for y in range(-105, 106, 30) for z in range(-101, 103, 29)]
    board = (grid-CrossSection.compose(holes)).extrude(6).simplify(.02).rotate((90, 0, -90))
    for y in range(450, 2371, 240):
        for z in range(1152, 1849, 232):
            g.part("Board", board.translate((2446, y, z)))
    for y in (280, 2540):
        g.box("charcoal_powder_coat", 2427, y, 1500, 38, 42, 994, 3)
    spanners(g)
    drivers(g)
    sockets(g)
    pliers(g, 820, 1574, 178, 58, "Oxblood")
    pliers(g, 685, 1519, 155, 87, "black_rubber")
    pliers(g, 540, 1574, 213, 62, "CopperSleeve")
    pliers(g, 412, 1546, 143, 77, "Oxblood")
    tape_measure(g, 787, 1802, 134)
    tape_measure(g, 518, 1830, 98)
    # Loops of cable on a fixed hook.
    g.cyl("dark_steel", 2340, 1134, 1846, 13, 213, "x")
    for x in (2290, 2307, 2324, 2341, 2358):
        coil = lathe([(116, -6), (122, -8), (128, -6), (130, 0),
                      (128, 6), (122, 8), (116, 6), (114, 0)], segments=38)
        g.part("black_rubber", coil.rotate((0, 90, 0)).translate((x, 1134, 1745)))
    g.part("charcoal_rubber", tube([(2307, 1012, 1745), (2307, 1008, 1685), (2307, 1002, 1634),
                                    (2307, 968, 1594)], 7.5))
    g.cyl("zinc_sheet", 2307, 968, 1586, 11, 25, sides=12)
    for y in (1010, 1258):
        g.box("cream_enamel", 2325, y, 1745, 92, 23, 17, 1, contact=False)
    # A folded steel power strip between the pegboard and worktop.
    g.box("warm_gray_metal", 2438, 1320, 959, 44, 1880, 76, 5)
    for y in (550, 650, 1000, 1100, 1710, 1810, 2110, 2210):
        g.cyl("cream_enamel", 2414, y, 959, 28, 4, "x")
        for dy in (-10, 10):
            g.cyl("charcoal_powder_coat", 2411, y+dy, 959, 4, 2, "x", sides=8, contact=False)
