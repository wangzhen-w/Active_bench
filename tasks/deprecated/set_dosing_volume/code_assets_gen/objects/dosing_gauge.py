"""Bench-mounted adjustable dry measure with a sliding piston and a recessed pointer."""

from math import pi

from manifold3d import CrossSection

from .craft import ABS, annular_contacts, front_print, slot_screws, smooth_turns, text_solid
from .instrument_parts import Assembly, footplate, link, prism
from .model import box, plate, shaft, union
from .trim import data_plate, place, ring, sticker, surround

FOLDER = "dosing_gauge"
REFERENCES = [
    "https://www.pamperedchef.com/shop/kitchen-tools/mixing-measuring/measure-all-cup/2225",
    "https://www.oxo.com/2-cup-adjustable-measuring-cup.html",
    ABS,
]
# The stroke, in mm, per millilitre of a nominal 34 mm bore.
MM_PER_ML = 1000 / (pi * 17**2)
NOTES = [
    "Original benchtop variant of an adjustable plunger measure, with an empty 34 mm bore.",
    "The recessed pointer and its inclined scale face the operator. The cylinder and piston stay horizontal.",
    "A captive calibration insert sets the blind end. Its matched scale moves by the same offset.",
    "Volume is the nominal swept cylinder between the insert and piston. No fluid or food is simulated.",
    "Guide contact and seal drag are approximated by a damped joint with finite resistance.",
]


def window(body):
    """Incline the face by 38 degrees around the top edge of the graduated strip."""
    return body.rotate((-38, 0, 0)).translate((0, -57, 42))


def readout(m):
    def mount(name, shape, material):
        m.part(name, shape, material)
        m.convex_collider(name, shape, material)

    # Cut the underside of the housing flush with the deck. The horizontal
    # slot behind the pointer leaves clearance for its travelling steel stem.
    above_deck = box(60, -50, 61, 150, 100, 100)
    mount("Sill", window(box(60, 7.5, -38, 140, 15, 14)) ^ above_deck, "Stone")
    mount("Dial", window(plate(60, 2, -15.5, 140, 4, 31, 1.6)), "Ivory")
    mount("BackLower", window(box(60, 14, -9.5, 140, 2, 43)) ^ above_deck, "Ink")
    mount("BackUpper", window(box(60, 14, 23, 140, 2, 6)), "Ink")
    mount("Eave", window(plate(60, 4, 27, 142, 20, 2, .8)), "Stone")
    for name, x in (("WindowEndA", -8), ("WindowEndB", 128)):
        mount(name, window(plate(x, 6.5, 13, 4, 13, 26, 1)), "Stone")
    m.part("Units", window(front_print("mL", 6, (119, 0, -21))), "Ink")
    m.part("Capacity", window(front_print("VOL", 4, (-2, 0, -21))), "Ink")
    ticks = []
    for ml in range(10, 81, 2):
        length = 7 if ml % 10 == 0 else 3
        x = ml * MM_PER_ML
        ticks.append(box(x, -.04, -length/2, 1.1 if length == 7 else .52, .08, length))
        if ml % 10 == 0:
            ticks.append(front_print(str(ml), 4.9, (x, 0, -12)))
    m.part("Ticks", window(union(ticks)), "Ink", "Graduation")
    m.detail("RuleEdge", window(place(surround(137, 29, 1.7, .39), (60, 0, -15.5), "-y")), "Stone")
    m.detail("DialRivets", window(union(place(ring(1.7, 1.1, .26), (x, 0, -10), "-y")
                                       for x in (-5, 125))), "Steel")
    m.detail("SillLine", window(box(60, -.04, -32, 139, .08, .66)), "Ink")


def frame():
    m = link(FOLDER, "Frame", ("Iron", "Stone", "Alloy", "Steel", "Ivory", "Ink", "Rubber"), brushed=True)
    footplate(m, 280, 146, 11, "Iron", y=-10)
    # The closed outer sleeve hides the replaceable internal stop. The right cap guides the rod.
    tube = shaft(-56, 0, 64, 22, 128) - shaft(-56, 0, 64, 17, 130)
    m.part("Sleeve", tube, "Alloy")
    annular_contacts(m, "Wall", 17, 22, -120, 8, "Alloy", center=(0, 0, 64), angles=(0, 90, 0))
    lid = shaft(-122, 0, 64, 23, 4)
    m.part("Cap", lid, "Stone")
    m.convex_collider("Cap", lid, "Stone")
    m.part("Guide", shaft(11, 0, 64, 23, 6) - shaft(11, 0, 64, 6.3, 7), "Stone")
    annular_contacts(m, "Bush", 6.3, 23, 8, 14, "Stone", center=(0, 0, 64), angles=(0, 90, 0))
    for i, x in enumerate((-101, -7)):
        clamp = (plate(x, 0, 37.5, 14, 56, 53, 3, .6) - shaft(x, 0, 64, 22, 16))
        cuts, screws = slot_screws([(x, -25, 64), (x, 25, 64)], 1.9)
        m.part(f"Saddle{i}", clamp-cuts, "Stone")
        m.part(f"Bolts{i}", screws, "Steel")
        m.convex_collider(f"Clamp{i}", clamp, "Stone")

    readout(m)
    m.part("Insert", shaft(-3.5, 0, 0, 17, 7), "Alloy", "Datum")
    m.convex_collider("Insert", shaft(-3.5, 0, 0, 17, 7), "Alloy", "Datum")
    m.part("Badge", text_solid("VOLUME", 5).translate((-63, 42, 11)), "Ivory")
    m.detail("DeckReturn", surround(280.56, 146.56, 8.28, .36, 1.5).translate((0, -10, 5.6)), "Stone")
    m.detail("Border", surround(273, 139, 4.5, .7).translate((0, -10, 11)), "Ink")
    sticker(m, "Maker", (-77, -60, 11), 51, 17, data_plate("DM 80", "DRY MEASURE", dark=True))
    m.detail("Gland", place(ring(11., 4.45, .81), (14, 0, 64), "x"), "Steel")
    m.detail("Wiper", place(ring(8., 1.6, .26), (14.81, 0, 64), "x"), "Rubber")
    seals = union(shaft(x, 0, 64, 22.24, 1.4) - shaft(x, 0, 64, 22, 2.1) for x in (-119, 6.8))
    m.detail("BarrelSeals", seals, "Rubber")
    collars = union(shaft(x, 0, 64, 22.32, 1.3) - shaft(x, 0, 64, 22, 1.8) for x in (-92, -16))
    m.detail("Retainers", collars, "Steel")
    m.detail("EndCap", place(ring(19., 1.8, .4), (-124, 0, 64), "-x"), "Steel")
    smooth_turns(m, "Sleeve", "Cap", "Guide", "Deck", "Saddle0", "Saddle1", "Insert")
    variants = {str(zero): {"Datum": (-113+zero, 0, 64), "Graduation": (zero, 0, 0)}
                for zero in (0, 13, 26)}
    m.export(NOTES + ["The barrel and rod guide are open annular colliders. The piston is retained."],
             REFERENCES, variants, variant_set="Zero")


def slider():
    m = link(FOLDER, "Plunger", ("Stone", "Amber", "Steel", "Rubber", "Ivory", "Ink"), brushed=True)
    piston = shaft(-110, 0, 0, 16.82, 6)
    seal = shaft(-111, 0, 0, 16.95, 2) - shaft(-111, 0, 0, 16.82, 3)
    m.part("Piston", piston, "Stone")
    m.part("Seal", seal, "Rubber")
    m.convex_collider("Piston", shaft(-110, 0, 0, 16.95, 6), "Rubber")
    rod = shaft(-59, 0, 0, 6, 96) - shaft(-59, 0, 0, 4, 97)
    m.part("Stem", rod, "Steel")
    m.convex_collider("Stem", rod, "Steel")
    grip = plate(0, 0, 14, 22, 29, 48, 3, .9)
    m.part("Thumb", grip, "Amber")
    smooth_turns(m, "Piston", "Stem", "Seal", "Thumb")
    # The two opposing flats are the load-bearing faces. Keep the radius of
    # the surrounding moulding off the sliding finger's contact manifold.
    m.convex_collider("Thumb", grip ^ box(0, 0, 14, 21, 30, 50), "Amber")
    for sign, key in ((1, "A"), (-1, "B")):
        m.collider(f"Push{key}", (sign*10.75, 0, 14), (.5, 23, 46.2), "Amber")
        prism(m, f"Grip{key}", (0, sign*15.25, 22), (16, 1.5, 22), "Rubber", .5)
    bars = [box(x, 0, 38.1, 1, 14, .2) for x in (-5, 0, 5)]
    m.part("GripRibs", union(bars), "Ink")
    m.detail("Seam", surround(22.36, 29.36, 3.18, .23, .47).translate((0, 0, 6)), "Stone")
    m.detail("GripFlutes", union(box(0, s*16, h, 12., .46, .85)
                                  for s in (-1, 1) for h in range(14, 31, 3)), "Rubber")
    # The pointer is recessed 10 mm behind the graduation. Its carrier bends
    # up behind the bezel to reach the lower end of the thumb piece.
    stem = window(box(0, 24.8, 17, 4, 26, 4)) ^ box(0, -55, 45, 8, 60, 50)
    stem = stem.translate((0, 0, -64))
    m.part("Strut", stem, "Steel")
    m.convex_collider("Strut", stem, "Steel")
    prism(m, "Riser", (0, -23, -14.5), (4, 4, 23), "Steel")
    prism(m, "Elbow", (0, -17.75, -5), (4, 6.5, 4), "Steel")
    point = CrossSection([[(-3, 20), (-3, 8), (0, .5), (3, 8), (3, 20)]])
    arrow = window(point.extrude(1.8).rotate((90, 0, 0)).translate((0, 11.8, 0)))
    arrow = arrow.translate((0, 0, -64))
    m.part("Pointer", arrow, "Amber")
    m.convex_collider("Pointer", arrow, "Amber")
    m.export(NOTES + ["Piston face is 113 mm behind the thumb centre. Steel stem is a closed-end tube."],
             REFERENCES)


def build():
    frame()
    slider()
    assembly = Assembly(FOLDER, "Measure")
    base = assembly.body("Frame")
    plunger = assembly.body("Plunger", (38, 0, 64))
    assembly.bearing("Slide", base, plunger, "X", (0, 0, 64), (34, 109), damping=850, max_force=1.45)
    assembly.save(NOTES, REFERENCES)


if __name__ == "__main__":
    build()
