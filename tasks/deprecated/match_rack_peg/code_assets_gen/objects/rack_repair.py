"""Turned replacement pegs, a blind socket and a graduated depth rule."""

from .craft import BEECH, ESTIMATES, STEEL, annular_contacts, disk, lathe, rgb, smooth_turns, text_solid
from .instrument_parts import MATERIALS, STOCK
from .model import Model, box, plate, union
from .trim import place, screws

NOTES = [
    "Dry fit before gluing. The rail is laid on its back, with one original peg left in place.",
    "The drilled socket stops at the remaining stub. Bore walls use radial sectors, open at the mouth.",
    "Paint, screw details, sub-millimetre roundovers and the rule's engravings do not affect contact.",
    ESTIMATES,
]
SOURCES = [BEECH, STEEL, *STOCK]


def wood(folder, name):
    m = Model(folder, name)
    m.material("Beech", rgb("e6b87c"), .45, 0., 710., (.58, .43), .025)
    m.material("Walnut", rgb("815236"), .52, 0., 645., (.52, .38), .025)
    m.finish(["Beech", "Walnut"], pattern="wood", tile_mm=97)
    for k in ("Ink", "Brass", "Rubber"):
        m.material(k, *MATERIALS[k])
    return m


def pin(height):
    return lathe([(0, 0), (8.2, 0), (10.5, 3), (10.5, height-1.7),
                  (10, height-.6), (9, height), (0, height)], 48)


def rim(m, name, y, half, length, radius, floor, top):
    """Partition solid wood around a circular opening. The shelf under it is continuous."""
    h = top-floor
    z = top-h/2
    for i, s in enumerate((-1, 1)):
        m.collider(name+"Side"+str(i), (s*(half+radius)/2, y, z), (half-radius, length, h), "Walnut")
        m.collider(name+"End"+str(i), (0, y+s*(length/2+radius)/2, z),
                   (2*radius, length/2-radius, h), "Walnut")
    annular_contacts(m, name, radius, 1.45*radius, floor, top, "Walnut", n=24, center=(0, y, 0))


def rail(depth):
    m = wood(f"peg_rail/{depth}", "Rail")
    floor = 75-depth
    block = plate(0, 0, 38.5, 78, 162, 73, 8, 2)
    block -= disk(0, 35, floor+depth, 11.55, depth*2)
    m.part("Block", block, "Walnut")
    m.collider("Bottom", (0, 0, (floor+2)/2), (77, 161, floor-2), "Walnut")
    m.collider("Solid", (0, -45, (75+floor)/2), (77, 72, depth), "Walnut")
    rim(m, "Socket", 35, 38.5, 88, 11.55, floor, 75)
    end = pin(44).translate((0, -35, 71)) ^ box(0, -35, 95, 32, 32, 40)
    m.part("OriginalPeg", end, "Beech")
    m.convex_collider("OriginalPeg", end, "Beech")
    m.part("Backing", plate(0, 0, 1, 72, 156, 2, 7, .4), "Rubber")
    m.collider("Backing", (0, 0, 1), (71, 155, 2), "Rubber")
    screws(m, "Fixings", [(0, -67, 75), (0, 67, 75)], "Brass", "Ink", radius=3.5)
    m.frame("Mouth", (0, 35, 75))
    m.frame("Reference", (0, -35, 115))
    m.frame("Floor", (0, 35, floor))
    smooth_turns(m, "OriginalPeg")
    m.export(NOTES, SOURCES)


def stock():
    for length in (65, 85, 105):
        m = wood(f"beech_pin/{length}", "Pin")
        body = pin(length)
        m.part("Dowel", body, "Beech")
        m.convex_collider("Dowel", body, "Beech", cook_scale=10.)
        m.frame("Top", (0, 0, length))
        smooth_turns(m, "Dowel")
        m.export(NOTES, SOURCES)

    m = wood("pin_caddy", "Caddy")
    block = plate(0, 0, 12, 58, 204, 22, 9, 1.8)
    m.part("Mat", plate(0, 0, .5, 53, 198, 1, 8), "Rubber")
    m.collider("Mat", (0, 0, .5), (52, 197, 1), "Rubber")
    m.collider("Floor", (0, 0, 4), (56, 202, 6), "Walnut")
    for i, y in enumerate((-68, 0, 68)):
        block -= disk(0, y, 17, 12, 20)
        rim(m, f"Slot{i}", y, 28, 68, 12, 7, 23)
        m.frame(f"Seat{i}", (0, y, 7))
    m.part("Block", block, "Walnut")
    m.export(NOTES, SOURCES)


def rule():
    m = Model("depth_rule", "Rule")
    m.material("Satin", rgb("e2e4e2"), .45, .50, 7810., (.38, .29))
    m.material("Grip", rgb("f9b821"), .51, .01, 1040., (.82, .61))
    m.material("Ink", *MATERIALS["Ink"])
    m.finish(["Satin"], pattern="brushed", tile_mm=50)
    m.finish(["Grip"], tile_mm=27)
    m.part("Blade", plate(0, 0, 40, 3, 16, 80, .6, .2), "Satin")
    m.collider("Blade", (0, 0, 40), (3, 16, 80), "Satin")
    m.part("Handle", plate(0, 0, 103, 22, 24, 46, 5, 1.8), "Grip")
    m.collider("Handle", (0, 0, 103), (21, 24, 45), "Grip")
    m.part("End", plate(0, 0, 129, 21, 23, 6, 5, 1.), "Ink")
    m.collider("End", (0, 0, 129), (21, 23, 6), "Ink")
    ticks = []
    for i in range(1, 80):
        length = 7 if i % 10 == 0 else 5 if i % 5 == 0 else 2.6
        ticks.append(box(-1.56, 8-length/2, i, .12, length, .5 if i % 5 == 0 else .22))
        if i % 10 == 0:
            ticks.append(place(text_solid(str(i//10), 5.7, .12), (-1.5, -3.8, i), "-x"))
    m.detail("Graduations", union(ticks), "Ink")
    m.detail("Units", place(text_solid("cm", 4, .12), (-11, 0, 88), "-x"), "Ink")
    m.detail("Flutes", union(box(-11, 0, z, 1, 12, 1.3) for z in range(95, 119, 4)), "Grip")
    m.export(NOTES, SOURCES)

    m = Model("rule_foot", "Stand")
    for k in ("Cobalt", "Rubber", "Alloy"):
        m.material(k, *MATERIALS[k])
    m.finish(["Cobalt", "Alloy"], pattern="brushed", tile_mm=43)
    m.part("Foot", plate(0, 0, 1, 66, 60, 2, 8, .6), "Rubber")
    m.collider("Foot", (0, 0, 1), (65, 59, 2), "Rubber")
    base = plate(0, 0, 15, 68, 62, 26, 9, 2.4)
    m.part("Base", base-box(0, 0, 20, 8, 22, 24), "Cobalt")
    m.collider("Floor", (0, 0, 5), (66, 60, 6), "Cobalt")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Side{i}", (18.5*sign, 0, 18), (29, 60, 20), "Cobalt")
        m.collider(f"End{i}", (0, 20.5*sign, 18), (8, 19, 20), "Cobalt")
    m.frame("Slot", (0, 0, 8))
    m.export(NOTES, SOURCES)


def build():
    for depth in (25, 45, 65):
        rail(depth)
    stock()
    rule()


if __name__ == "__main__":
    build()
