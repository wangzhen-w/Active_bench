"""Bench-mounted adjustable dry measure with a sliding piston and a recessed pointer."""

from math import pi

from manifold3d import CrossSection

from .craft import ABS, annular_contacts, front_print, slot_screws, smooth_turns, text_solid
from .instrument_parts import Assembly, footplate, link, prism
from .model import box, plate, shaft, union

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
    "A captive calibration insert sets the blind end. Its matched scale moves by the same offset.",
    "Volume is the nominal swept cylinder between the insert and piston. No fluid or food is simulated.",
    "Guide contact and seal drag are approximated by a damped joint with finite resistance.",
]


def frame():
    m = link(FOLDER, "Frame", ("Iron", "Stone", "Alloy", "Steel", "Ivory", "Ink", "Rubber"), brushed=True)
    footplate(m, 280, 118, 11, "Iron")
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

    # The metering edge is behind the outer ruler. Looking along the scale introduces parallax.
    prism(m, "Dial", (60, -45, 26.5), (140, 4, 31), "Ivory", 1.6)
    prism(m, "BackLower", (60, -33, 33), (140, 2, 44), "Ink", .7)
    prism(m, "BackUpper", (60, -33, 67), (140, 2, 8), "Ink", .7)
    prism(m, "Eave", (60, -42, 72), (142, 20, 2), "Stone", .8)
    prism(m, "WindowEndA", (-8, -41, 56.5), (4, 10, 29), "Stone", 1.)
    prism(m, "WindowEndB", (128, -41, 56.5), (4, 10, 29), "Stone", 1.)
    # The pointer runs in front of this panel, with a cutout for its stem.
    m.part("Units", front_print("mL", 6, (119, -47, 21)), "Ink")
    m.part("Capacity", front_print("VOL", 4, (-2, -47, 21)), "Ink")
    ticks = []
    for ml in range(10, 81, 2):
        length = 7 if ml % 10 == 0 else 3
        x = ml * MM_PER_ML
        ticks.append(box(x, -47.04, 42-length/2, 1.1 if length == 7 else .52, .08, length))
        if ml % 10 == 0:
            ticks.append(front_print(str(ml), 4.9, (x, -47, 30)))
    m.part("Ticks", union(ticks), "Ink", "Graduation")
    m.part("Insert", shaft(-3.5, 0, 0, 17, 7), "Alloy", "Datum")
    m.convex_collider("Insert", shaft(-3.5, 0, 0, 17, 7), "Alloy", "Datum")
    m.part("Badge", text_solid("VOLUME", 5).translate((-63, 42, 11)), "Ivory")
    smooth_turns(m, "Sleeve", "Cap", "Guide", "Deck", "Saddle0", "Saddle1", "Insert")
    variants = {str(zero): {"Datum": (-113+zero, 0, 64), "Graduation": (zero, 0, 0)}
                for zero in (0, 13, 26)}
    m.export(NOTES + ["The barrel and rod guide are open annular colliders. The piston is retained."],
             REFERENCES, variants, variant_set="Zero")


def slider():
    m = link(FOLDER, "Plunger", ("Stone", "Amber", "Steel", "Rubber", "Ivory", "Ink"))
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
    m.convex_collider("Thumb", grip, "Amber")
    for sign, key in ((1, "A"), (-1, "B")):
        prism(m, f"Grip{key}", (0, sign*15.25, 22), (16, 1.5, 22), "Rubber", .5)
    bars = [box(x, 0, 38.1, 1, 14, .2) for x in (-5, 0, 5)]
    m.part("GripRibs", union(bars), "Ink")
    prism(m, "Strut", (0, -24.75, -5), (4, 20.5, 4), "Steel")
    point = CrossSection([[(-3, -2), (-3, -14), (0, -21.5), (3, -14), (3, -2)]])
    arrow = point.extrude(1.8).rotate((90, 0, 0)).translate((0, -35, 0))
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
