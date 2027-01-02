"""An end-grain chopping board, a small offset spatula and a tapered levelling shim."""

from manifold3d import CrossSection, FillRule

from .craft import ABS, BEECH, ESTIMATES, rgb
from .instrument_parts import MATERIALS, STOCK, prism
from .model import Model, box, plate, union
from .trim import screws, surround

NOTES = [
    "Original kitchen board with recessed rubber pads. One front foot sits deeper in its socket.",
    "The pad contact compliance and spatula rigidity are approximations. The stainless blade does not flex.",
    "The shim has a thin lead-in and a 3.2 mm flat. Its tab and the spatula handle clear the board lip.",
    ESTIMATES,
]


def board():
    m = Model("chopping_block", "Board")
    for name, color in (("Beech", "d09c64"), ("Maple", "dcad75"), ("Walnut", "905634")):
        m.material(name, rgb(color), .55, 0., 680., (.52, .42))
    m.material("Heel", rgb("302e2c"), .72, 0., 1150., (.87, .64), .015, spring=(8300., 63.))
    for name in ("Ink", "Steel"):
        m.material(name, *MATERIALS[name])
    m.finish(["Beech", "Maple", "Walnut"], pattern="wood", tile_mm=196)
    m.finish(["Heel", "Ink"], tile_mm=48)
    # Glued strips and a juice groove routed just inside the perimeter.
    blank = plate(0, 0, 42, 194, 274, 26, 14, 2.3)
    track = surround(168, 248, 12, 5., 4.).translate((0, 0, 53))
    blank -= track
    strips = ("Beech", "Maple", "Beech", "Walnut", "Maple", "Beech", "Maple", "Walnut", "Beech", "Maple", "Beech")
    for i, wood in enumerate(strips):
        plank = blank ^ box(0, (i-5)*25, 42, 201, 25., 32.)
        m.part(f"Strip{i}", plank, wood)
    m.collider("Top", (0, 0, 42), (191, 270, 26), "Beech")
    for i, x in enumerate((-69, 46)):
        for j, y in enumerate((-94, 94)):
            name = f"Foot{i}{j}"
            m.frame(name, (x, y, 0.))
            block = plate(x, y, 17.1, 34, 34, 23.8, 5, .9)
            block -= plate(x, y, 9., 27., 27., 15., 3, .4)
            m.part(f"Socket{i}{j}", block, "Ink")
            m.collider(f"Socket{i}{j}", (x, y, 17.1), (33, 33, 23.8), "Ink")
            # Telescoping rubber foot. Only the actual lower pad meets the support.
            p = plate(0, 0, 6., 25., 25., 12., 4., .6)
            group = f"Pad{i}{j}"
            m.part("Rubber", p, "Heel", group)
            m.collider("Rubber", (0, 0, 2.5), (24., 24., 5.), "Heel", group)
            screws(m, f"Screw{i}{j}", [(x-17., y, 22.)], "Steel", "Ink", side="-x", radius=2.2)
    positions = {str(k): {f"Pad{i}{j}": (x, y, 3.2 if i == 0 and j == k else 0.)
                          for i, x in enumerate((-69, 46)) for j, y in enumerate((-94, 94))}
                 for k in range(2)}
    m.export(NOTES, STOCK+[BEECH], positions, variant_set="Feet")


def spatula():
    m = Model("offset_spatula", "Spatula")
    for name in ("Steel", "Ink", "Brass", "Ivory"):
        m.material(name, *MATERIALS[name])
    m.finish(["Steel"], pattern="brushed", tile_mm=92)
    m.finish(["Ink"], tile_mm=64)
    blade = plate(51., 0, .5, 76., 27., 1., 4., .12)
    m.part("Blade", blade, "Steel")
    m.convex_collider("Blade", blade, "Steel")
    prism(m, "Bend", (15., 0, 11.), (4., 22., 20.), "Steel", .9, .4)
    prism(m, "Grip", (-13., 0, 26.), (52., 24., 26.), "Ink", 5., 1.7)
    prism(m, "Heel", (-34., 0, 6.5), (10., 23., 13.), "Ink", 2., .4)
    m.detail("Trim", union(box(x, 0., 39., 1.6, 14., .18) for x in (-26., -20., -14., -8.)), "Ivory")
    screws(m, "Pins", [(-34., 0., 39.), (8., 0., 39.)], "Brass", "Ink", radius=2.4)
    m.frame("Edge", (89., 0., .5))
    m.export(NOTES, STOCK+[ABS])


def shim():
    m = Model("board_shim", "Shim")
    m.material("Orange", rgb("dc6124"), .52, .01, 1040., (.48, .34))
    m.material("Tape", rgb("f7b833"), .58, .0, 1120.)
    m.finish(["Orange"], tile_mm=59)
    outline = [(-15., 0.), (93., 0.), (93., .38), (78., 3.2), (-15., 3.2)]
    solid = CrossSection([outline], FillRule.EvenOdd).extrude(31.).rotate((90, 0, 0)).translate((0., 15.5, 0.))
    m.part("Wedge", solid, "Orange")
    m.convex_collider("Wedge", solid, "Orange")
    prism(m, "Tab", (0., 0., 20.2), (28., 25., 34.), "Orange", 4., .6)
    m.detail("Grip", union(box(0., y, z, 19., .65, 1.) for y in (-12.5, 12.5) for z in (18., 22., 26., 30.)), "Tape")
    m.frame("Flat", (62., 0., 3.2))
    m.export(NOTES, [ABS])


def build():
    board()
    spatula()
    shim()


if __name__ == "__main__":
    build()
