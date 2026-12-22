"""Shop ductwork, electrical distribution and fixed installation details in millimetres."""

import numpy as np

from code_assets_gen.curves import tube
from code_assets_gen.objects.model import face
from .geometry import pin


def roof(room):
    g = room.group("Roof")
    for x in (-1590, 600, 1590):
        for z in (3442, 3238):
            g.box("Joist", x, 0, z, 122, 6160, 16, 2)
        g.box("Joist", x, 0, 3340, 14, 6160, 188)
        for sign in (-1, 1):
            g.box("Joist", x, 3075*sign, 3340, 170, 10, 220, 3)
            for dx in (-61, 61):
                for z in (3288, 3395):
                    g.cyl("satin_steel", x+dx, 3065*sign, z, 10, 10, "y", sides=6, contact=False)
    # Precast slab joints and the service channel supporting the drops to the bench.
    for y in range(-2700, 3001, 900):
        g.box("warm_gray_metal", 0, y, 3449.6, 4920, 7, .8, contact=False)
    for side in (-1, 1):
        g.box("zinc_sheet", 0, side*440, 3427, 48, 590, 33, 3, contact=False)
        g.box("Joist", 0, side*440, 3421, 54, 530, 6, 1, contact=False)
        for j in range(-5, 6):
            g.box("zinc_sheet", 0, side*440+j*41, 3417, 19, 28, 4, 1, contact=False)
        # The drop rod in the shell carries the spine of the luminaire. A pair
        # of braces picks up the rod at a threaded sleeve below the channel.
        for sign in (-1, 1):
            g.rod("satin_steel", (0, side*440+sign*207, 3419),
                  (0, side*440, 2924), 3.8, contact=False)
            g.cyl("dark_steel", 0, side*440+sign*207, 3414, 9, 12, sides=6, contact=False)
        for z in (2919, 2957, 2620):
            g.cyl("dark_steel", 0, side*440, z, 12, 9, sides=6, contact=False)
        g.cyl("zinc_sheet", 0, side*440, 2938, 10, 30, contact=False)
        g.box("zinc_sheet", 0, side*440, 2604, 67, 56, 8, 2, contact=False)
        for x in (-22, 22):
            g.cyl("dark_steel", x, side*440, 2612, 6, 8, sides=6, contact=False)
    g.part("charcoal_rubber", tube([(0, 315, 3410), (-7, 320, 3345), (-14, 370, 3275),
                                    (-14, 414, 3190), (-12, 433, 2960), (-12, 430, 2800),
                                    (0, 409, 2700), (0, 353, 2650), (0, 340, 2600)], 4.5),
           contact=False)
    for y in (-2050, 2010):
        g.cyl("zinc_sheet", 0, y, 3030, 92, 4920, "x", sides=64)
        # A continuous raised folded seam follows the spiral-wound sheet instead of a
        # printed line. The flange and clamps sit proud of the seam.
        phase = np.linspace(0., 46*np.pi, 461)
        path = np.column_stack((np.linspace(-2446, 2446, len(phase)),
                                y+92.3*np.sin(phase), 3030+92.3*np.cos(phase)))
        g.part("dark_steel", tube(path, 3.6, steps=1104, sides=8), contact=False)
        cap = path + np.column_stack((np.zeros_like(phase), 2.1*np.sin(phase), 2.1*np.cos(phase)))
        g.part("satin_metal", tube(cap, 2.3, steps=1104, sides=8), contact=False)
        for side in (-1, 1):
            g.cyl("zinc_sheet", side*2455, y, 3030, 119, 10, "x", sides=48)
            for angle in np.arange(8)*np.pi/4:
                g.cyl("dark_steel", side*2447, y+108*np.sin(angle), 3030+108*np.cos(angle),
                      5.5, 6, "x", sides=6, contact=False)
        for x in (-1590, 600, 1590):
            clamp = pin(98, 36, 48) - pin(92, 40, 48)
            g.part("dark_steel", clamp.rotate((0, 90, 0)).translate((x, y, 3030)))
            g.box("dark_steel", x, y, 3178, 28, 12, 104)
            g.box("zinc_sheet", x, y, 3223, 73, 49, 14, 1)
            for dy in (-1, 1):
                g.box("zinc_sheet", x, y+101*dy, 3030, 34, 14, 16, 2, contact=False)
                g.cyl("satin_steel", x, y+101*dy, 3030, 6, 25, sides=6, contact=False)


def enclosure(g, y, z, width, height):
    """Surface-mount steel junction box. X=0 is the plaster surface."""
    g.part("Conduit", face(-28, y, z, 56, width, height, 12, 2))
    g.part("zinc_sheet", face(-59, y, z, 6, width+3, height+3, 12, 1))
    for sy in (-1, 1):
        for sz in (-1, 1):
            g.cyl("dark_steel", -63, y+sy*(width/2-11), z+sz*(height/2-11),
                  3.3, 2, "x", sides=12, contact=False)


def conduit(g, y, z0, z1):
    g.cyl("Conduit", -15, y, (z0+z1)/2, 10.5, z1-z0)
    for z in (z0+17, z1-17):
        g.cyl("zinc_sheet", -15, y, z, 14, 34, sides=16)
    if z1-z0 > 360:
        for z in np.linspace(z0+144, z1-144, 2+int((z1-z0)/610)):
            g.box("zinc_sheet", -6, y, z, 12, 54, 17, 1)
            g.cyl("zinc_sheet", -15, y, z, 14, 17, contact=False)
            for dy in (-20, 20):
                g.cyl("dark_steel", -14, y+dy, z, 3, 4, "x", sides=6, contact=False)


def power(room):
    g = room.group("Power", origin=(2460, 0, 0))
    enclosure(g, 111, 3196, 146, 142)
    enclosure(g, 111, 1242, 121, 158)
    conduit(g, 111, 3267, 3450)
    conduit(g, 111, 1321, 3125)
    conduit(g, 111, 94, 1163)
    for z in (1231, 3196):
        g.cyl("Conduit", -15, -1504, z, 10, 3107, "y")
        for y in (-151, -736, -1328, -1916, -2504, -2983):
            g.box("zinc_sheet", -6, y, z, 12, 17, 54, 1)
            g.cyl("zinc_sheet", -15, y, z, 14, 17, "y", contact=False)
    # Socket, plug and loosely hanging lead to the strip behind the tool bench.
    g.cyl("cream_enamel", -67, 111, 1242, 39, 10, "x")
    g.cyl("charcoal_rubber", -94, 111, 1242, 27, 44, "x")
    g.cyl("black_rubber", -129, 111, 1242, 10, 26, "x")
    cable = [(-141, 111, 1242), (-167, 108, 1211), (-194, 89, 939), (-201, 87, 621),
             (-172, 104, 459), (-138, 139, 431), (-142, 151, 536), (-130, 132, 876),
             (-126, 173, 963), (-124, 395, 980), (-126, 512, 959), (-83, 550, 959)]
    g.part("black_rubber", tube(cable, 5.6, steps=96))
    g.cyl("charcoal_rubber", -67, 550, 959, 19, 36, "x")
    # Twin services behind the shelving, terminating at a small isolation valve.
    for y, height in ((2790, 1710), (2862, 1460)):
        conduit(g, y, 94, height)
        enclosure(g, y, height+48, 65, 96)
        conduit(g, y, height+96, 3450)
        g.cyl("dark_steel", -78, y, height+48, 14, 32, "x")
        g.box("Oxblood", -99, y, height+72, 10, 21, 82, 3)
