"""Taped mailer with a rear address label and a three-pocket sorting station."""

from itertools import permutations

from .craft import print_variants, smooth_turns, text_solid
from .dispatch import BOARD, CONTACT, POLYMERS, SILICONE, feet, silicone
from .model import Model, box, plate, union

LETTERS = "ABC"


def _letter(key, thickness):
    """Original block lettering in the XY plane, upward along +Y."""
    if key == "A":
        legs = [box(0, 0, 0, 4.4, 24, thickness).rotate((0, 0, sign*19))
                .translate((sign*4.8, 0, 0)) for sign in (-1, 1)]
        return union([*legs, box(0, -3.1, 0, 12, 3.9, thickness)])
    if key == "B":
        holes = union(plate(0, y, 0, 9.5, 6.25, thickness+1, 2.45) for y in (-5.15, 5.15))
        lobes = union(plate(0, y, 0, 18.5, 13, thickness, 5.7) for y in (-5.55, 5.55))
        return (lobes + box(-6.5, 0, 0, 5.5, 24, thickness)) - holes
    if key == "C":
        curve = plate(0, 0, 0, 20.5, 24, thickness, 9.8)
        return curve - plate(0, 0, 0, 11, 15.6, thickness+1, 5.35) - box(9, 0, 0, 11, 6, thickness+1)
    raise ValueError(key)


def parcel():
    m = Model("addressed_parcel", "AddressedParcel")
    m.material("Kraft", (.456, .257, .107), .73, 0, 305, (.60, .44))
    m.material("Tape", (.308, .147, .051), .21, 0, 930)
    m.material("Filler", (.67, .61, .44), .7, 0, 110)
    m.material("Sticker", (.92, .885, .75), .71, 0, 740)
    m.material("Ink", (.007, .014, .027), .55, 0, 740)
    m.finish(["Kraft", "Sticker"], tile_mm=48., pattern="kraft")
    m.finish(["Tape"], tile_mm=31., pattern="moulded")

    # Closed E-flute shell with a visible flap joint under the sealing tape.
    shell = plate(0, 0, 26, 70, 52, 52, 1.6, .7)
    core = box(0, 0, 26, 67, 49, 49)
    seam = box(0, 0, 51.7, 70, .65, .7)
    m.part("Mailer", shell - core - seam, "Kraft")
    m.part("Packing", core, "Filler")
    m.convex_collider("Mailer", plate(0, 0, 26, 70, 52, 52, 1.6), "Kraft")
    m.part("Tape", box(0, 0, 52.05, 70.2, 14, .1) +
           union(box(x, 0, 47., .1, 14., 10.) for x in (-35.05, 35.05)), "Tape")

    def on_rear(shape):
        return shape.rotate((90, 0, 90)).translate((35.075, 0, 23.5))

    # The same bars are printed on every parcel. Only the large letter changes.
    bars = union(box(-14 + 1.68*i, -15., 0, .45+.22*(i % 4), 4, .15) for i in range(18))
    label = on_rear(plate(0, 0, 0, 40, 36, .15, 2))
    print_variants(m, "Address", label,
                   {key: on_rear(_letter(key, .15).translate((0, 2.3, 0)) + bars) for key in LETTERS},
                   "Sticker", "Ink")
    # The return label on the top face is common to every address.
    strip = plate(-8., 16., 52.065, 36, 13, .13, 1.25)
    text = text_solid("FROM", 2.7, .3).translate((-18.4, 19.3, 51.93))
    text += box(-1.4, 19.3, 52.065, 17, 1.25, .3)
    text += union(box(-11+i, 12.8+3.25*i, 52.065, 24+3*i, .55, .3) for i in range(2))
    m.part("SenderLabel", strip - text, "Sticker")
    m.part("SenderRules", strip ^ text, "Ink")
    smooth_turns(m, "Mailer")
    m.export([
        "Original 70 x 52 x 52 mm mailer. Effective E-flute shell density corresponds to 458 gsm at 1.5 mm.",
        "Closed shell and an idealised 110 kg/m3 packing block. Sealing tape and labels are bonded layers.",
        "The rear letter changes ink only. The parts list records the default print.",
        "The contact hull omits films and the 0.7 mm bevel.",
        CONTACT,
    ], [BOARD, POLYMERS])


def sorter():
    m = Model("parcel_sorter", "ParcelSorter")
    m.material("Slate", (.049, .059, .075), .42, 0, 1040, (.52, .39))
    m.material("Blue", (.058, .111, .227), .37, 0, 1040, (.52, .39))
    m.material("Ivory", (.91, .875, .745), .52, 0, 1040)
    m.material("Ink", (.009, .017, .033), .56, 0, 1040)
    silicone(m)
    m.finish(["Slate", "Blue"], tile_mm=45.)
    feet(m, 56., 132., 8.)
    base = plate(0, 0, 4, 144, 294, 4, 8, .65)
    m.part("Deck", base, "Slate")
    m.convex_collider("Deck", plate(0, 0, 4, 144, 294, 4, 8), "Slate")
    for i, y in enumerate((-144, -48, 48, 144)):
        divider = plate(18, y, 17, 100, 4, 22, 1.7, .5)
        m.part(f"Rib{i}", divider, "Blue")
        m.convex_collider(f"Rib{i}", divider, "Blue")
    back = plate(70, 0, 17, 4, 292, 22, 1.7, .55)
    m.part("Back", back, "Blue")
    m.convex_collider("Back", back, "Blue")

    front = plate(-52, 0, 16.5, 40, 292, 21, 5, .7) - box(-52, 0, 16.4, 34, 286, 15.2)
    m.part("LabelRail", front, "Slate")
    m.collider("LabelRail", (-52, 0, 17), (40, 292, 22), "Slate")
    offsets = (-96, 0, 96)
    for index, y in enumerate(offsets):
        m.frame(f"Bin{index}", (18, y, 6))
    for key in LETTERS:
        tag = plate(0, 0, .5, 33, 62, 1, 3, .18)
        text = _letter(key, 1).rotate((0, 0, -90)).translate((0, 0, .5))
        m.part("Label", tag - text, "Ivory", "Tag"+key)
        m.part("Letter", text, "Ink", "Tag"+key)
    smooth_turns(m, "Deck", "LabelRail", "Label", "Back", *(f"Rib{i}" for i in range(4)))
    orders = {"".join(keys): {"Tag"+key: (-52, y, 27) for key, y in zip(keys, offsets)}
              for keys in permutations(LETTERS)}
    m.export([
        "Original three-pocket ABS sorting tray. Clear pocket size 100 x 92 mm, floor height 6 mm.",
        "The deck contact surface omits its narrow outside bevel.",
        "A hollow closed front beam carries replaceable two-colour nameplates. The beam collider includes the labels.",
        "The plates have equal dimensions and density. Their positions and inertia are recomputed in all six orders.",
        CONTACT,
    ], [POLYMERS, SILICONE], orders, variant_set="Order")


def build():
    parcel()
    sorter()


if __name__ == "__main__":
    build()
