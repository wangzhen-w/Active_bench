"""Desktop label printer, hinged cover, buckled stock and scrap tray, in mm."""

from manifold3d import CrossSection, FillRule
from pxr import Usd

from .craft import (ABS, ALUMINIUM, ESTIMATES, STEEL, disk, footpads, inlay, metal, rubber,
                    slot_screws, smooth_turns, text_solid)
from .model import Model, _physx, box, face, plate, shaft, union
from .trim import data_plate, place, ring, sticker, surround

PIVOT = (65, 0, 44)
SOURCES = [ABS, ALUMINIUM, STEEL]
NOTES = [
    ESTIMATES,
    "Original 212 mm wide, 120 mm deep label printer. Front faces -X.",
    "Offline service state. Roller drums are parked, with the pressure mechanism released.",
    "A passive through pin and hinge stops are represented by a revolute joint during assembly.",
]


def _casing(m):
    m.material("Graphite", (.042, .056, .072), .45, 0., 1040, (.4, .31))
    m.material("Linen", (.75, .76, .73), .42, 0., 1040, (.4, .31))
    m.material("Teal", (.019, .224, .242), .37, 0., 1040, (.55, .4))
    m.material("Slate", (.132, .159, .189), .52, 0., 1040, (.45, .31))
    rubber(m)
    metal(m)
    m.finish(["Linen", "Graphite", "Teal", "Slate"], tile_mm=41)
    m.finish(["Aluminium", "Steel"], tile_mm=60, pattern="brushed")


def _axle(x, y, z, r, length):
    return shaft(0, 0, 0, r, length).rotate((0, 0, 90)).translate((x, y, z))


def _hinge(m, cover):
    m.frame("Pivot", PIVOT)
    pin = _axle(*PIVOT, 2.05 if cover else 2., 188)
    if not cover:
        m.part("Pin", pin, "Steel")
    for i, sign in enumerate((-1, 1)):
        y = sign*(24 if cover else 70)
        joint = _axle(65, y, 44, 4.6, 44)
        joint += box(62.5, y, 46.3 if cover else 41.7, 5, 44, 4.6)
        m.part(f"Knuckle{i}", joint-pin, "Steel")
        m.convex_collider(f"Knuckle{i}", joint, "Steel")


def _assembly_part(m, notes):
    m.export(NOTES + notes + [
        "Low sleep threshold (1e-7 J/kg) to let the lid settle under gravity after release."
    ], SOURCES)
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", sleepThreshold=1e-7)
    stage.GetRootLayer().Save()


def printer():
    m = Model("label_printer", "Printer")
    _casing(m)
    footpads(m, 44, 81, size=(22., 23., 2.))
    base = plate(0, 0, 6, 120, 212, 8, 11, .75)
    shell = plate(0, 0, 25, 120, 212, 30, 11, .45)
    shell -= plate(0, 0, 25, 112, 204, 32, 7)
    deck = plate(0, 0, 42, 120, 212, 4, 11, .45)
    holes, screws = slot_screws([(x, y, 44) for x in (-20, 20) for y in (-97, 97)])
    m.part("Base", base, "Aluminium")
    m.part("Shell", shell, "Graphite")
    m.part("Platen", deck-holes, "Slate")
    m.part("Screws", screws, "Steel")
    m.frame("Deck", (0, 0, 44))
    m.convex_collider("Chassis", base+shell, "Graphite")
    m.collider("Platen", (0, 0, 42), (120, 212, 4), "Slate")
    # Flush service graphics are clear of the active tape path.
    vent = plate(0, 0, 0, 1.6, 15, .09, .62).rotate((90, 0, 0))
    m.part("Vents", union(vent.translate((-20+5*i, side*106.045, 25))
                          for side in (-1, 1) for i in range(9)), "Rubber")
    m.part("Type", text_solid("LABEL", 8, .12).rotate((90, 0, -90)).translate((-60, 60, 25)), "Linen")
    m.part("Trim", face(-60.25, -56, 25, .5, 57, 3, 1.3), "Teal")
    m.detail("CaseSeal", surround(120.44, 212.44, 11.2, .38, 1.17).translate((0, 0, 12)), "Rubber")
    m.detail("FeedLights", union(shaft(-60.12, y, 25, 1.7, .24) for y in (-39, -35, -31)), "Linen")
    for i, side in enumerate(("-y", "y")):
        m.detail(f"VentRim{i}", place(surround(50, 20, 4, .77, .22), (0, (2*i-1)*106, 25), side), "Slate")
    sticker(m, "Input", (60, -48, 25), 52, 17, data_plate("LP 210", "THERMAL", dark=True), side="x")
    _hinge(m, False)
    # Independent contact shapes keep the 9 mm retreat passage beneath each roller open.
    for i, x in enumerate((-40, 40)):
        axle = _axle(x, 0, 64, 4, 189)
        m.part(f"Axle{i}", axle, "Steel")
        m.convex_collider(f"Axle{i}", axle, "Steel")
        drum = _axle(x, 0, 64, 11, 166)
        m.part(f"Roller{i}", drum-axle, "Rubber")
        m.convex_collider(f"Roller{i}", drum, "Rubber")
        for j, side in enumerate((-1, 1)):
            end = _axle(x, side*85, 64, 11.35, 4)
            m.part(f"End{i}{j}", end-axle, "Teal")
            m.convex_collider(f"End{i}{j}", end, "Teal")
            seat = plate(x, side*91, 55, 19, 7, 22, 2)
            seat += _axle(x, side*91, 64, 9.5, 7)
            m.part(f"Bearing{i}{j}", seat-axle, "Graphite")
            m.convex_collider(f"Bearing{i}{j}", seat, "Graphite")
            m.detail(f"BearingRing{i}{j}", place(ring(7, 2., .31), (x, side*94.5, 64),
                                                   "y" if side == 1 else "-y"), "Steel")
        m.detail(f"IdlerBands{i}", union(_axle(x, y, 64, 11.6, .97) - _axle(x, y, 64, 11.32, 1.5)
                                         for y in (-85, 85)), "Steel")
    smooth_turns(m, "Base", "Shell", "Platen", "Knuckle0", "Knuckle1", "Roller0", "Roller1")
    _assembly_part(m, ["Chassis mass includes its 8 mm alloy bed. Internal electronics omitted."])


def cover():
    m = Model("label_printer_cover", "Cover")
    _casing(m)
    _hinge(m, True)
    # The stock can leave the machine through a real opening in the front wall.
    # The hinge stop carries the closed lid. Leave a 0.2 mm seam above
    # the platen for bearing play, keeping the slot and cap at their original heights.
    rim = PIVOT[2] + .2
    wall_z, height = (94 + rim)/2, 94 - rim
    body = plate(0, 0, wall_z, 120, 212, height, 11) - plate(0, 0, 69, 114, 206, 52, 8)
    slot = face(-58.5, 0, 51, 7., 153, 5, 2.2)
    m.part("Housing", body-slot, "Linen")
    for i, side in enumerate((-1, 1)):
        m.collider(f"Wall{i}", (0, side*104.5, wall_z), (114, 3, height), "Linen")
        m.collider(f"SlotEnd{i}", (-58.5, side*89.75, 51), (3, 26.5, 5), "Linen")
    m.collider("Back", (58.5, 0, wall_z), (3, 206, height), "Linen")
    m.collider("Chin", (-58.5, 0, (rim+48.5)/2), (3, 206, 48.5-rim), "Linen")
    m.collider("Face", (-58.5, 0, 73.75), (3, 206, 40.5), "Linen")
    cap = plate(0, 0, 95.6, 120, 212, 3.2, 11, 1.)
    m.part("Cap", cap, "Linen")
    m.convex_collider("Cap", cap, "Linen")
    console = plate(-10, -62, 97.85, 54, 64, 1.3, 8, .3)
    m.part("Console", console, "Graphite")
    m.convex_collider("Console", console, "Graphite")
    m.material("Alert", (.97, .18, .032), .37, 0., 1040)
    m.part("Screen", plate(0, -62, 98.7, 20, 48, .4, 2), "Rubber")
    m.part("Message", text_solid("PAUSE", 7, .08).rotate((0, 0, -90)).translate((0, -62, 98.9)), "Alert")
    for i, color in enumerate(("Linen", "Teal", "Linen")):
        key = disk(-22, -81+19*i, 99.4, 6, 1.8)
        m.part(f"Key{i}", key, color)
        m.convex_collider(f"Key{i}", key, color)
    for i in range(7):
        m.part(f"Grille{i}", plate(22+i*3.8, 29, 97.25, 1.6, 120, .1, .7), "Slate")
    logo = text_solid("LP  210", 7, .08).rotate((0, 0, -90)).translate((-27, 61, 97.2))
    m.part("Model", logo, "Slate")
    tab = plate(-76, 0, 70, 32, 34, 30, 4, 1)
    m.frame("Tab", (-76, 0, 70))
    m.part("LiftTab", tab, "Teal")
    # Opposing pads turn on these parallel flats. A cooked hull of the
    # rounded bevels can produce ridges across the two gripping surfaces.
    m.collider("LiftTab", (-76, 0, 70), (32, 34, 30), "Teal")
    grip = union(plate(-86+i*5, 0, 85.38, 1.8, 22, .76, .8) for i in range(5))
    m.part("Grip", grip, "Graphite")
    m.detail("CoverJoint", surround(120.4, 212.4, 11.2, .39, .85).translate((0, 0, 92.25)), "Slate")
    m.detail("FeedSlot", place(surround(158., 8., 3.7, 1.37, .31), (-60, 0, 51), "-x"), "Graphite")
    m.detail("ConsoleLip", surround(55, 65, 8.5, .62, .29).translate((-10, -62, 97.2)), "Steel")
    m.detail("KeyCaps", union(place(text_solid(symbol, 4.6), (-22, y, 100.3), roll=-90)
                              for symbol, y in (("+", -81), ("Ⅱ", -62), ("–", -43))), "Graphite")
    m.detail("KeySeals", union(ring(6.81, .78, .28).translate((-22, y, 98.5))
                               for y in (-81, -62, -43)), "Rubber")
    m.detail("TopKeyline", surround(29., 132., 4., .72, .08).translate((33.4, 29, 97.2)), "Slate")
    m.detail("Badge", place(text_solid("THERMAL   /   DIRECT", 3.36), (-36, 61, 97.2), roll=-90), "Graphite")
    m.detail("TabLine", surround(32.49, 34.49, 4.24, .28, .83).translate((-76, 0, 59)), "Graphite")
    sticker(m, "Service", (8, -106, 69), 63, 21, data_plate("LP 210", "LABEL PRINTER"), side="-y")
    smooth_turns(m, "Housing", "Cap", "LiftTab", "Knuckle0", "Knuckle1", "Key0", "Key1", "Key2")
    _assembly_part(m, [
        "Printing is paused for maintenance. Power and electronics are not simulated.",
        "The hinge stop sets a nominal 0.2 mm clearance between the cover rim and the platen.",
    ])


def _profile(points, width):
    return CrossSection([points], FillRule.EvenOdd).extrude(width).rotate((90, 0, 0)).translate((0, width/2, 0))


def _accordion():
    # Leave the air gaps open at both edges so the alternating folds can be
    # identified in profile. The compressed bands share one rigid envelope.
    crease = [(-8, 3), (7.8, 8), (-7.4, 13), (8, 18), (-8, 23), (7.3, 28), (-8, 32)]
    parts = []
    for (x, z), (u, v) in zip(crease, crease[1:]):
        parts.append(_profile([(x, z), (u, v), (u, v+2), (x, z+2)], 38))
    for x, z in crease[1:-1]:
        parts.append(_axle(x, 0, z+1, 1., 38))
    parts.append(box(0, 0, 3.7, 16, 38, 1.4))
    parts.append(box(0, 0, 33, 16, 38, 2))
    return union(parts)


def paper():
    m = Model("jammed_labels", "Paper")
    m.material("Paper", (.95, .94, .85), .66, 0., 770, (.58, .39))
    m.material("Liner", (.99, .64, .16), .58, 0., 820, (.51, .34))
    m.material("Ink", (.011, .016, .02), .51, 0., 1120)
    m.finish(["Paper", "Liner"], tile_mm=23, pattern="kraft")
    # The tangent of the actual buckle is visible from the side. The crest and
    # printed folds are symmetric, irrespective of which end is still trapped.
    folds = [(-44, 37), (-27, 34), (-14, 36), (-8, 36), (8, 36), (14, 36),
             (27, 34), (44, 37), (44, 40), (27, 37), (14, 39), (8, 44),
             (-8, 44), (-14, 39), (-27, 37), (-44, 40)]
    labels = _profile(folds, 38) + box(0, 0, 35, 16, 38, 2)
    gap = _profile([(-44, 38), (-27, 35), (-14, 37), (-8, 37), (8, 37), (14, 37),
                    (27, 35), (44, 38), (44, 39), (27, 36), (14, 38), (8, 42),
                    (-8, 42), (-14, 38), (-27, 36), (-44, 39)], 40)
    # The two compressed layers meet at their folded ends.
    gap = gap ^ box(0, 0, 38, 84, 42, 12)
    m.part("Buckle", _accordion(), "Paper")
    m.part("Labels", labels-gap, "Paper")
    m.collider("Buckle", (0, 0, 18.5), (18, 38, 31), "Paper")
    m.collider("Labels", (0, 0, 37), (88, 38, 6), "Paper")
    m.collider("Crest", (0, 0, 42), (16, 38, 4), "Paper")
    # Tapered torn margin. Use a distinct low collider so the upper folds can ride over the roller.
    tail = plate(17.5, 0, 1.5, 51, 31, 3, 2.6, .18)
    m.part("Tail", tail, "Liner", group="Backing")
    # Keep the thin lower face coplanar with the platen during the draw.
    m.collider("Tail", (17.5, 0, 1.5), (51, 31, 3), "Liner", group="Backing")
    m.frame("End", (43, 0, 1.5))
    strokes = union(box(i, 0, 44.035, width, 29, .07) for i, width in
                    ((-6, .7), (-4, 1.6), (-2, .6), (0, 1), (2, .6), (4, 1.6), (6, .7)))
    m.part("Barcode", strokes, "Ink")
    # Matching perforations across both edges reveal nothing about the trapped end.
    m.detail("Perforations", union(box(x, s*17., 44.04, .86, .68, .08)
                                    for s in (-1, 1) for x in range(-6, 7, 2)), "Ink")
    m.export([ESTIMATES, "Scrap of self-adhesive label tape, already jammed and compressed in folds.",
              "The stiff laminated stack and exposed gold release liner move as one free rigid body.",
              "Thicknesses describe the stack, not a single sheet. No tearing, elastic bending or adhesion.",
              "The side finger contacts span the surface creases. The projecting tail is separate in collision."],
             [], {"infeed": {"Backing": (0, 0, 0, 0)}, "outfeed": {"Backing": (0, 0, 0, 180)}},
             variant_set="roller")


def tray():
    m = Model("paper_scrap_tray", "Tray")
    m.material("Blue", (.035, .133, .34), .48, 0., 1040, (.43, .35))
    m.material("White", (.81, .88, .97), .52, 0., 1040)
    m.finish(["Blue"], tile_mm=35)
    floor = plate(0, 0, 2, 144, 126, 4, 9., .6)
    walls = plate(0, 0, 14, 144, 126, 20, 9, .5) - plate(0, 0, 14, 138, 120, 22, 6)
    # Split the same solid so the 0.06 mm lettering is flush with the
    # support plane, even where the yellow paper lies across the word.
    stencil = text_solid("SCRAPS", 9, .12).rotate((0, 0, -90)).translate((-44, 0, 3.94))
    inlay(m, "Tray", floor+walls, "Blue", "Scraps", stencil, "White")
    # The far edge can descend 0.20 mm in one 4 ms step as the liner
    # rocks flat. Predict contact across that step. The resting gap is zero.
    m.collider("Floor", (0, 0, 2), (144, 126, 4), "Blue", contact_offset_mm=.24)
    for i, s in enumerate((-1, 1)):
        m.collider(f"Front{i}", (s*70.5, 0, 14), (3, 120, 20), "Blue")
        m.collider(f"Side{i}", (0, s*61.5, 14), (144, 3, 20), "Blue")
    m.frame("Floor", (0, 0, 4))
    m.detail("Rim", surround(144.55, 126.55, 9.26, .42, 1.52).translate((0, 0, 20)), "Blue")
    m.detail("Moulding", surround(144.43, 126.43, 9.2, .32, .85).translate((0, 0, 5)), "Blue")
    smooth_turns(m, "Tray")
    m.export([ESTIMATES, "Moulded ABS scrap tray. 138 x 120 mm usable pocket. The flush white inlay shares the ABS floor contact."],
             [ABS])


def build():
    printer()
    cover()
    paper()
    tray()


if __name__ == "__main__":
    build()
