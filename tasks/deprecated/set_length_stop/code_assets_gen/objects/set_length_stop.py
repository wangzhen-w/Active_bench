"""Build a free-standing T-slot length gauge with a sliding stop and side rule."""

from itertools import product

from manifold3d import CrossSection

from .craft import smooth_turns
from .instrument_parts import Assembly, NOTES, STOCK, bolts, footplate, front, label, link, prism
from .model import box, face, plate, union

FOLDER = "length_gauge"
REFERENCES = [
    "https://incra.com/jig_fixture-build-it_system-t-tracks.html",
    "https://www.kregtool.com/on/demandware.static/-/Library-Sites-RefArchSharedLibrary/default/dw99d307d1/manuals/KMS8000_NA.pdf#page=3",
]


def rule(m):
    # All scales fill exactly the same panel. Equal-density inlays keep the
    # mass and outline independent of the calibrated zero of the side rule.
    panel = front(plate(0, 0, 0, 268, 34, 1.8, 2), 0, -17.9, 34)
    ticks = []
    for mm in range(0, 201, 2):
        size = 10 if mm % 20 == 0 else 7 if mm % 10 == 0 else 4
        ticks.append(box(mm, 48-size/2, .1, .9 if size == 10 else .55, size, .2))
    digits = [label(n, 6.1, .2).translate((n, 28.5, 0)) for n in range(0, 201, 20)]
    marks = union(ticks + digits)
    scales = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("datum")
    for datum in (80, 100, 120):
        scales.AddVariant(str(datum))
        scales.SetVariantSelection(str(datum))
        with scales.GetVariantEditContext():
            inlay = front(marks, -datum, -18.6, 0)
            m.part("Rule", panel-inlay, "Ivory")
            m.part("Graduations", inlay, "Ink")
    m.collider("Rule", (0, -17.9, 34), (268, 1.8, 34), "Ivory")


def frame():
    m = link(FOLDER, "Frame", ("Charcoal", "Alloy", "Cobalt", "Ivory", "Ink", "Steel", "Rubber"), brushed=True)
    footplate(m, 288, 156, 12, "Charcoal", y=23)
    m.part("Lane", union(box(0, y, 12.04, 248, 1.5, .08) for y in (31.25, 86.75)), "Ivory")
    bolts(m, "MountingScrews", [(x, y, 12) for x, y in product((-132, 132), (-42, 88))])
    tube = box(0, 4, 35, 274, 42, 46) - box(0, 4, 30, 265, 37, 31)
    groove = box(0, 4, 51, 244, 22, 6) + box(0, 4, 57, 244, 11, 6)
    m.part("Track", tube-groove, "Cobalt")
    # Contact surfaces respect both shoulders of the undercut T slot.
    m.collider("Bed", (0, 4, 30), (244, 22, 36), "Cobalt")
    for i, side in enumerate((-1, 1)):
        m.collider(f"Wall{i}", (0, 4+16*side, 35), (244, 10, 46), "Cobalt")
        m.collider(f"Lip{i}", (0, 4+8.25*side, 56), (244, 5.5, 4), "Cobalt")
        m.collider(f"End{i}", (129.5*side, 4, 35), (15, 42, 46), "Cobalt")
        prism(m, f"EndCap{i}", (138.5*side, 4, 35), (3, 42, 46), "Charcoal", .9, .25)
    rule(m)
    m.part("Units", label("mm", 4.5).translate((-112, -37, 12)), "Ivory")
    m.part("FrontTrim", box(0, -17.12, 54.5, 268, .24, 1.5), "Alloy")
    smooth_turns(m, "Track", "Deck")
    m.export(NOTES + ["Aluminium extrusion with sealed ends and an undercut slot.",
                      "Replaceable calibrated 0–200 mm scales, 2 mm divisions. Datum is the centre reading in mm.",
                      "Black inlays displace equal-density ivory ABS. Parts list describes the 120 mm datum."],
             REFERENCES + STOCK)


def stop():
    m = link(FOLDER, "Stop", ("Alloy", "Amber", "Rubber", "Steel", "Red"))
    prism(m, "Tenon", (0, 4, -7), (28, 20.6, 5.4), "Steel", 1, .35)
    prism(m, "Neck", (0, 4, -1.65), (23, 10, 5.3), "Steel", .65)
    prism(m, "Shoe", (0, 6.5, 5), (32, 75, 8), "Alloy", 4, .55)
    prism(m, "StopFace", (3.5, 58.25, -22.25), (7, 63.5, 46.5), "Steel", 1.3, .25)
    # A workpiece butts against the X=0 face. The cursor apex has X=0 too.
    shape = CrossSection([[(0, -15.8), (8, -4), (8, 1), (-8, 1), (-8, -4)]])
    pointer = front(shape.extrude(2.2), 0, -28, 0)
    m.part("Cursor", pointer, "Red")
    m.convex_collider("Cursor", pointer, "Red")
    grip = plate(0, 4, 24, 24, 30, 30, 4, 1.2)
    m.part("Handle", grip, "Amber")
    m.convex_collider("Handle", grip, "Amber")
    for i, side in enumerate((-1, 1)):
        pad = front(plate(0, 0, 0, 15, 21, 1.6, 2, .25), 0, 4+15.8*side, 24)
        m.part(f"GripPad{i}", pad, "Rubber")
        m.collider(f"GripPad{i}", (0, 4+15.8*side, 24), (15, 1.6, 21), "Rubber")
    bolts(m, "ShoeBolts", [(0, -20, 9), (0, 33, 9)])
    smooth_turns(m, "Handle", "GripPad0", "GripPad1")
    m.export(NOTES + ["The jaw, shoe, cursor and captured guide move together. "
                      "The red apex is 10.3 mm ahead of the tape."],
             REFERENCES + STOCK)


def stock():
    m = link(FOLDER, "Stock", ("Alloy",), brushed=True)
    shell = face(0, 0, 0, 64, 24, 24, 1.9, .28) - face(0, 0, 0, 66, 20, 20, .85)
    m.part("Tube", shell, "Alloy")
    # An open 20 mm square bore, including at the face contacting the stop.
    for i, s in enumerate((-1, 1)):
        m.collider(f"Side{i}", (0, 11*s, 0), (64, 2, 20), "Alloy")
        m.collider(f"Web{i}", (0, 0, 11*s), (64, 24, 2), "Alloy")
    smooth_turns(m, "Tube")
    m.export(NOTES + ["Loose 64 mm length of brushed square aluminium tubing. 24 mm outside, 2 mm walls."],
             STOCK)


def build():
    frame()
    stop()
    stock()
    assy = Assembly(FOLDER, "Gauge")
    base = assy.body("Frame")
    shoe = assy.body("Stop", (-61, 0, 58))
    assy.body("Stock", (-40, -112, 12))
    assy.bearing("Slide", base, shoe, "X", (-61, 0, 58), (-47, 169), damping=700, max_force=1.45)
    assy.save([
        "Tabletop length stop inspired by adjustable T-track scales and offset cursor indicators.",
        "Stock is a separate free rigid body. The white lines bound the stock lane behind the rule.",
        "The passive prismatic guide represents the slide bearings and physical end stops.",
        "Slide resistance is modelled as a 700 N s/m damper capped at 1.45 N, with no return spring.",
    ], REFERENCES)


if __name__ == "__main__":
    build()
