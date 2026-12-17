"""A hand stamp with four possible die orientations, an ink pad and a B-flute carton blank."""

import numpy as np
from manifold3d import CrossSection

from .craft import smooth_turns
from .dispatch import ALUMINIUM, BOARD, CONTACT, POLYMERS, SILICONE, feet, silicone, trim
from .model import Model, box, plate, union


def stamp():
    m = Model("arrow_stamp", "ArrowStamp")
    m.material("Carmine", (.543, .018, .027), .29, 0, 1040, (.5, .37))
    m.material("Aluminium", (.57, .59, .63), .25, .97, 2700, (.41, .3))
    m.material("Grip", (.029, .026, .031), .58, 0, 1150, (.85, .68))
    m.material("Cushion", (.85, .78, .61), .67, 0, 1150, (.7, .57))
    m.material("InkedRubber", (.015, .027, .062), .54, 0, 1150, (.73, .59), .04)
    m.finish(["Grip", "Carmine", "InkedRubber"], tile_mm=23.)

    # Die relief starts exactly at the model origin. The housing is invariant under all four choices.
    tip = CrossSection([[(1, -12), (16, 0), (1, 12)]]).extrude(1.6)
    stem = box(-7.5, 0, .8, 17, 9, 1.6)
    m.part("Arrow", tip + stem, "InkedRubber", "Die")
    m.convex_collider("Tip", tip, "InkedRubber", "Die")
    m.collider("Stem", (-7.5, 0, .8), (17, 9, 1.6), "InkedRubber", "Die")
    for name, size, bottom, height, radius, material in (
        ("Pad", 40, 1.6, 3.2, 3, "Cushion"),
        ("Backing", 43, 4.8, 3.0, 3.5, "Aluminium"),
        ("Skirt", 44, 7.8, 6, 4, "Carmine"),
        ("Neck", 25, 13.8, 5, 6, "Aluminium"),
        ("Grip", 29, 18.8, 31, 5, "Grip"),
        ("Cap", 33, 49.8, 6, 6, "Carmine"),
    ):
        shape = plate(0, 0, bottom+height/2, size, size, height, radius, .55)
        if name == "Cap":
            accent = trim(0, 0, 55.6, 27, 27, .4, 4.5, .7)
            m.part("Keyline", accent, "Aluminium")
            m.part(name, shape-accent, material)
        else:
            m.part(name, shape, material)
        m.convex_collider(name, shape, material)

    smooth_turns(m, "Pad", "Backing", "Skirt", "Neck", "Grip", "Cap")
    variants = {str(angle): {"Die": (0, 0, 0, angle)} for angle in (0, 90, 180, 270)}
    m.export([
        "Original 44 mm square hand stamp with a 29 mm grip and a 32 x 24 mm raised arrow.",
        "ABS housing, aluminium backer, silicone grip and die. Only the die rotates between assemblies.",
        "Rigid die and cushion. A planar ink mark records the first press. Pressure and pose determine the score.",
        CONTACT,
    ], [POLYMERS, ALUMINIUM, SILICONE], variants, variant_set="Angle")


def pad():
    m = Model("ink_pad", "InkPad")
    m.material("Charcoal", (.036, .047, .065), .42, 0, 1040, (.52, .39))
    m.material("Felt", (.019, .04, .093), .82, 0, 390, (.66, .50))
    silicone(m)
    m.finish(["Charcoal"], tile_mm=25.)
    m.finish(["Felt"], tile_mm=28., pattern="felt")
    feet(m, 26., 26., 4., 1.5)
    tray = plate(0, 0, 5.15, 68, 68, 7.3, 7, .85)
    insert = plate(0, 0, 7.75, 58, 58, 4.5, 4)
    m.part("Case", tray - insert, "Charcoal")
    m.part("InkBed", insert, "Felt")
    m.collider("Foundation", (0, 0, 3.5), (67, 67, 4), "Charcoal")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"End{i}", (31.5*sign, 0, 7.15), (5, 64, 3.3), "Charcoal")
        m.collider(f"Side{i}", (0, 31.5*sign, 7.15), (58, 5, 3.3), "Charcoal")
    m.convex_collider("InkBed", insert, "Felt")
    smooth_turns(m, "Case", "InkBed")
    m.export([
        "Original 68 x 68 x 10 mm ABS pad. The inked felt sits 1.2 mm above the rim.",
        "Effective saturated felt density estimated at 390 kg/m3. Colliders omit small case fillets.",
        CONTACT,
    ], [POLYMERS, SILICONE])


def _fluting():
    # FEFCO B flute, 150 waves/m excluding facings. Flatten the glue lands at the crests.
    x = np.linspace(-104., 104., 625)
    centre = 1.5 + 1.1 * np.clip(1.06 * np.cos(.3 * np.pi * x), -1., 1.)
    slope = np.gradient(centre, x)
    half = .10 / np.sqrt(1 + slope*slope)
    lower = list(zip(x + slope*half, centre - half))
    upper = list(zip(x - slope*half, centre + half))[::-1]
    return CrossSection([lower+upper]).extrude(144).rotate((90, 0, 0)).translate((0, 72, 0))


def carton():
    m = Model("carton_blank", "CartonBlank")
    m.material("Outer", (.51, .303, .133), .75, 0, 580, (.59, .43))
    m.material("Liner", (.354, .191, .064), .81, 0, 580)
    m.material("Medium", (.38, .207, .091), .82, 0, 620)
    m.material("Print", (.028, .043, .054), .66, 0, 580)
    m.finish(["Outer", "Liner", "Medium"], tile_mm=56., pattern="kraft")

    # A real through-slot and four relief cuts in the folded-end flaps.
    handle = plate(49, 0, 1.5, 20, 58, 6, 9.8)
    cuts = union(box(75*s, 61*t, 1.5, 3, 24, 6) for s in (-1, 1) for t in (-1, 1))
    shape = plate(0, 0, 1.5, 208, 144, 4, 4) - handle - cuts
    lower = box(0, 0, .15, 208, 144, .30) ^ shape
    upper = box(0, 0, 2.85, 208, 144, .30) ^ shape
    score = union([box(75*s, 0, 3, 1.2, 98, .24) for s in (-1, 1)] +
                  [box(0, 49*t, 3, 208, 1.2, .24) for t in (-1, 1)])
    mark = trim(-14, 0, 2.96, 55, 55, .08, 2.5, 1.5)
    rim = trim(49, 0, 2.96, 26, 64, .08, 12.5, 1.1)
    code = union(box(-87, -18 + i*2.4, 2.96, 12, .4 + .4*((i*2) % 3), .08)
                 for i in range(16))
    m.part("Bottom", lower, "Liner")
    m.part("Flutes", _fluting() ^ shape, "Medium")
    m.part("Top", upper - score - mark - rim - code, "Outer")
    m.part("Artwork", mark + rim + code, "Print")
    smooth_turns(m, "Top", "Flutes", "Bottom")
    m.frame("Print", (-14, 0, 3))

    # Full-height contact patches preserve the handle hole. Corner radii and 3 mm slits are omitted.
    m.collider("Left", (-32.5, 0, 1.5), (143, 144, 3), "Outer")
    m.collider("Right", (81.5, 0, 1.5), (45, 144, 3), "Outer")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"End{i}", (49, 50.5*sign, 1.5), (20, 43, 3), "Outer")
    m.export([
        "Original 208 x 144 mm corrugated carton panel with a handhold and 52 mm clear print square.",
        "B flute, 2.4 mm height, 150 waves/m. Two 174 gsm liners, estimated 124 gsm medium before forming.",
        "The die-cut panel lies flat. Rigid laminate omits flexure, glue mass and crush deformation.",
        "Planar contact patches preserve the slot, omitting its fillets, narrow creases and relief cuts.",
        CONTACT,
    ], [BOARD])


def build():
    stamp()
    pad()
    carton()


if __name__ == "__main__":
    build()
