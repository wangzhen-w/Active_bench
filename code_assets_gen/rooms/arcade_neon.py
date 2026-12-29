"""Bent LED tubing on powder-coated standoffs, in millimetres."""

from math import cos, pi, sin

from manifold3d import Manifold

from code_assets_gen.objects.model import face


def arc(cx, cy, radius, start, end):
    return [(cx+radius*cos(pi*d/180), cy+radius*sin(pi*d/180))
            for d in (start+i*(end-start)/10 for i in range(11))]


# Single-stroke centre lines in a 7 × 10 letter grid.
LETTERS = {
    "A": [[(0, 0), (3.5, 10), (7, 0)], [(1.4, 4), (5.6, 4)]],
    "C": [[*arc(3.5, 6.5, 3.5, 28, 180), *arc(3.5, 3.5, 3.5, 180, 332)]],
    "D": [[(0, 0), (0, 10), *arc(3.5, 6.5, 3.5, 90, 0), *arc(3.5, 3.5, 3.5, 0, -90), (0, 0)]],
    "E": [[(7, 0), (0, 0), (0, 10), (7, 10)], [(0, 5), (5.5, 5)]],
    "H": [[(0, 0), (0, 10)], [(7, 0), (7, 10)], [(0, 5), (7, 5)]],
    "I": [[(3.5, 0), (3.5, 10)]],
    "K": [[(0, 0), (0, 10)], [(7, 10), (0, 4)], [(2.5, 6), (7, 0)]],
    "L": [[(0, 10), (0, 0), (7, 0)]],
    "P": [[(0, 0), (0, 10), *arc(4, 7.5, 2.5, 90, -90), (0, 5)]],
    "R": [[(0, 0), (0, 10), *arc(4, 7.5, 2.5, 90, -90), (0, 5)], [(3, 5), (7, 0)]],
    "S": [[(6.6, 9), *arc(3, 7.5, 2.5, 65, 245), *arc(4, 2.5, 2.5, 70, -114), (.2, 1)]],
    "T": [[(0, 10), (7, 10)], [(3.5, 10), (3.5, 0)]],
    "U": [[(0, 10), *arc(3.5, 3.5, 3.5, 180, 360), (7, 10)]],
    "W": [[(0, 10), (1.5, 0), (3.5, 6.4), (5.5, 0), (7, 10)]],
    "Y": [[(0, 10), (3.5, 5), (7, 10)], [(3.5, 5), (3.5, 0)]],
}


def stroke(g, finish, points, radius):
    """Round caps and elbows prevent dark gaps at bends."""
    turn = Manifold.sphere(radius, 8)
    for a, b in zip(points, points[1:]):
        g.rod(finish, a, b, radius, sides=8, contact=False)
    for p in points:
        g.part(finish, turn.translate(p), contact=False)


def letters(g, finish, text, y, z, height):
    unit = height/10
    for i, letter in enumerate(text):
        centre = y + unit*9.9*((len(text)-1)/2-i)
        for path in LETTERS[letter]:
            stroke(g, finish, [(-87, centre-unit*(a-3.5), z+unit*(b-5)) for a, b in path], 4.8)


def icon(g, colour, y, z, size, *, heart=False):
    if heart:
        path = [(0, -.94), (-.86, .03), (-.91, .52), (-.69, .83), (-.36, .85), (0, .53),
                (.36, .85), (.69, .83), (.91, .52), (.86, .03), (0, -.94)]
    else:
        path = [((1 if i % 2 == 0 else .56)*sin(i*pi/5),
                 (1 if i % 2 == 0 else .56)*cos(i*pi/5)) for i in range(11)]
    stroke(g, colour, [(-87, y+x*size, z+v*size) for x, v in path], 5.2)


def halo(room, g, name, centre, width, tint):
    """A rear-facing ribbon in a slim mounting rail, hidden behind the lettering."""
    y, z = centre
    g.box("Shell", -75.5, y, z, 15, width, 4, 1)
    for side in (-1, 1):
        g.cyl("satin_metal", -34, y+side*(width/2-14), z, 3, 68, "x", sides=12)
    room.accents[name] = (g.local(-67, y, z).origin, (3, width-52), (0, -90, g.yaw), 19300, tint)


def signs(room):
    g = room.group("PrizeNeon", origin=(3340, 0, 0))
    for i, (word, y, z, height) in enumerate((("LUCKY", 301, 2120, 73), ("CATCH", 301, 2017, 73),
                                              ("CLAW", -377, 2122, 72), ("PARADISE", -401, 2017, 65))):
        pink = i != 1
        letters(g, "PinkTube" if pink else "IceTube", word, y, z, height)
        halo(room, g, f"Neon{i}", (y, z), len(word)*height,
             (1., .16, .43) if pink else (.18, .85, 1.))
    icon(g, "GoldTube", 610, 2076, 87)
    icon(g, "GoldTube", -128, 2127, 58)
    icon(g, "IceTube", -93, 2016, 33, heart=True)
    icon(g, "PinkTube", -608, 2122, 54, heart=True)
    icon(g, "GoldTube", -729, 2022, 42)
    for i, (y, z) in enumerate(((610, 2076), (-128, 2127), (-729, 2022))):
        halo(room, g, f"Star{i}", (y, z), 110, (1., .57, .09))


def cabinet_trim(g, colour, x, y, z, width, height, radius, band):
    """A continuous rounded opal extrusion over a painted machine panel."""
    outer = face(x, y, z, 5, width, height, radius, 1.2)
    core = face(x, y, z, 9, width-2*band, height-2*band, radius-band)
    g.part(colour, outer-core, contact=False)
