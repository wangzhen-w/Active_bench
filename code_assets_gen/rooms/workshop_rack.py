"""Bolted longspan shelving, transmission cable and taped shipments for the repair bay."""

from math import cos, pi, sin

from manifold3d import CrossSection
import numpy as np

from code_assets_gen.curves import tube
from code_assets_gen.objects.craft import lathe
from .geometry import blank


def carton(g, depth, width, height, finish, strapped, number):
    """RSC carton with flaps, packing tape, edge crush lines and individual stock labels."""
    g.box(finish, 0, 0, height/2, depth, width, height, 4)
    tape = "BuffTape" if number % 3 else "Tape"
    rng = np.random.default_rng(963 + number)
    g.box(tape, 0, 0, height+.3, depth-8, 48, .6, contact=False)
    g.box("Seal", 0, 0, height+.74, depth-8, 1.7, .28, contact=False)
    x = -depth/2
    for side in (-1, 1):
        for z in (7., height-7.):
            g.box("Crease", x-.22, side*width/4, z, .44, width/2-9, 1.7, contact=False)
            g.box("Crease", 0, side*(width/2+.23), z, depth-8, .46, 1.7, contact=False)
        g.box("Crease", x-.22, side*(width/2-9), height/2, .44, 1.3, height-18, contact=False)
    length = rng.integers(63, min(height//2, 138))
    g.box(tape, x-.33, 0, height-4-length/2, .66, 48, length, contact=False)
    g.box(tape, x-.33, 0, 33, .66, 48, 58, contact=False)
    if number in (1, 3, 7, 10):
        g.box(tape, x-.35, 0, height-29, .7, width-30, 45, contact=False)
        g.box(tape, x+26, 0, height+.53, 44, width-30, 1.06, contact=False)
    if strapped:
        for side in (-1, 1):
            y = side*width*.38
            g.box("Band", 0, y, height+.3, depth-8, 17, .6, contact=False)
            for end in (-1, 1):
                g.box("Band", end*(depth/2+.3), y, height/2, .6, 17, height-8, contact=False)
            g.box("zinc_sheet", -55, y, height+1.5, 33, 19, 1.8, contact=False)
    side = -1 if number in (1, 4, 7, 9) else 1
    label_y = side*min(width*.204, 134)
    label_z = height-rng.integers(60, 109)
    label = g.local(x-.84, label_y, label_z)
    label.box("paper", 0, 0, 0, .81, 109, 73, contact=False)
    label.label("Seal", f"BX {631+number*17}", -.48, 11, 20, 11)
    for z, w in ((8, 44), (3, 71)):
        label.box("Seal", -.6, 46-w/2, z, .4, w, 2, contact=False)
    line = 46
    while line > -42:
        wide = rng.integers(1, 5)
        label.box("Seal", -.6, line-wide/2, -16, .4, wide, 20, contact=False)
        line -= wide+rng.integers(2, 5)
    if number in (0, 5, 7):
        g.box("paper", 0, -width/2-.42, height*.7, 125, .84, 62, contact=False)
        for j in range(14):
            g.box("Seal", 53-7*j, -width/2-1, height*.7, 2+(j%4), .4, 34, contact=False)
    if number in (2, 6, 9):
        return
    # Paired upright arrows on the opposite corner.
    for yy in (-side*115, -side*81):
        g.box("Seal", x-.25, yy, 61, .5, 8, 41, contact=False)
        for sign in (-1, 1):
            bar = blank(.5, 7, 21, 0).rotate((sign*40, 0, 0))
            g.part("Seal", bar.translate((x-.25, yy+sign*6, 76)), contact=False)
    g.box("Seal", x-.25, -side*98, 34, .5, 70, 6, contact=False)


def spool(g, finish):
    """Cable drum standing on a flat flange. A hollow centre and end-grain faces remain visible."""
    body = lathe([(44, 0), (190, 0), (192, 2), (192, 14), (190, 16), (84, 16),
                  (84, 213), (190, 213), (192, 215), (192, 227), (190, 229), (44, 229)], 48)
    for y in (-115, 115):
        grip = blank(84, 28, 40, 6).translate((0, y, 222))
        body -= grip
    g.part("pale_wood_panel", body)
    for i in range(6):
        theta = i*pi/3
        g.cyl("zinc_sheet", 74*cos(theta), 74*sin(theta), 230.4, 9, 2.8, contact=False)
        g.cyl("dark_steel", 74*cos(theta), 74*sin(theta), 233, 6, 3, sides=6, contact=False)
    g.box("paper", -137, 2, 229.6, 48, 114, 1.2, contact=False)
    for j in range(13):
        g.box("Seal", -137, j*7-40, 230.5, 25, 2+j%3, .6, contact=False)
    # Exposed turns on the final course of insulated cable.
    for i in range(12):
        z = 16+i*16.4
        wrap = lathe([(84, z), (156, z), (162, z+3), (164, z+8.2), (162, z+13.4),
                      (156, z+16.4), (84, z+16.4)], 40)
        g.part(finish, wrap)
    lead = [(-166*cos(a), 166*sin(a), 189-34*a) for a in np.linspace(-.43, 1.3, 16)]
    lead.extend([(-12, 171, 122), (-56, 185, 57), (-138, 189, 21)])
    g.part(finish, tube(lead, 7.6, steps=42, sides=10), contact=False)


def rack(g):
    """Punched uprights with two rows of hook slots, pressed shelves and a plywood infill."""
    web = CrossSection.square((54, 1956), center=True)
    slots = [CrossSection.square((10, 22), center=True).translate((dy, z))
             for z in range(-945, 946, 45) for dy in (-12, 12)]
    web = (web-CrossSection.compose(slots)).extrude(3).simplify(.01).rotate((90, 0, -90))
    for x in (2400, 2960):
        for y in (-1730, 0, 1730):
            g.box("MachineBlue", x+4, y, 987, 48, 56, 1958, 2)
            g.box("charcoal_metal", x-21.5, y, 987, 3, 48, 1954)
            g.part("MachineBlue", web.translate((x-23, y, 987)))
            for sign in (-1, 1):
                g.box("MachineBlue", x-22, y+sign*26, 987, 6, 4, 1956)
            g.box("MachineBlue", x, y, 4, 96, 118, 8, 1)
            g.box("dark_steel", x, y, 1968, 57, 59, 4, 1)
            for dy in (-42, 42):
                g.cyl("satin_metal", x, y+dy, 12, 11, 8, sides=6, contact=False)
    rng = np.random.default_rng(4276)
    for i, z in enumerate((115, 680, 1245, 1810)):
        for y in (-865, 865):
            for x in (2408, 2952):
                g.box("Signal", x, y, z, 42, 1674, 74, 3)
                for sign in (-1, 1):
                    g.box("Signal", x-21, y, z+sign*30, 5, 1668, 6, 1, contact=False)
                    # Bent end tab and its two hook-head rivets.
                    dy = y+sign*847
                    g.box("MachineBlue", x-35, dy, z, 5, 29, 89, 1, contact=False)
                    for dz in (-22, 22):
                        g.cyl("zinc_sheet", x-40, dy, z+dz, 7, 6, "x", sides=12, contact=False)
            for dy in (-812, -320, 320, 812):
                g.box("Signal", 2680, y+dy, z-11, 502, 50, 52, 3)
            g.box("pale_wood_panel", 2680, y, z+26, 502, 1670, 22, 2)
            # Patchy abrasion is concentrated on the exposed top lip and near the end tabs.
            for j in range(42):
                dy = rng.integers(-816, 817)
                length = rng.integers(6, 34)
                dz = (29 if j % 4 else -31) + rng.uniform(-3., 3.)
                chip = blank(.7, length, rng.uniform(1., 4.), 0).rotate((rng.uniform(-9., 9.), 0, 0))
                g.part("zinc_sheet" if j % 3 else "Seal", chip.translate((2384.25, y+dy, z+dz)), contact=False)
            tag = g.local(2386.4, y+553, z)
            tag.box("paper", 0, 0, 0, 1.2, 182, 44, contact=False)
            tag.label("Seal", ("B" if y < 0 else "A")+f"-{i+1:02d}", -.65, 45, 0, 19)
            for off in range(0, 70, 6):
                tag.box("Seal", -.94, -75+off, 0, .7, 1+off%5, 22, contact=False)
    for y in (-865, 865):
        for side in (-1, 1):
            g.rod("MachineBlue", (2998, y+side*840, 120), (2998, y-side*840, 1820), 11)
    for y in (-1730, 0, 1730):
        for z in (114, 680, 1245, 1810):
            g.box("MachineBlue", 2680, y, z, 504, 20, 32, 2)


def stores(room):
    # Offset the rack to preserve an aisle alongside the end of the vice bench.
    g = room.group("Stores", 90, (-430, 0, 0))
    rack(g)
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
        carton(g.local(x, y, z, yaw), depth, width, height, card, i in (0, 3, 5, 8), i)
    spool(g.local(2670, -872, 717, 14), "black_rubber")
    spool(g.local(2660, -345, 717, -23), "CopperSleeve")
    spool(g.local(2670, 263, 717, 37), "black_rubber")
