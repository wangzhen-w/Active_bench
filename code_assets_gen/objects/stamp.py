"""A direction-marked hand stamp, an ink pad and a lidded mailer."""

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
    # The index is keyed to the die. One look at the cap gives the print direction.
    icon = (tip + stem).scale((.61, .61, .075)).translate((0, 0, 55.8))
    m.part("Direction", icon, "Cushion", "Die")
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
        "ABS housing, aluminium backer, silicone grip and die. The cap index rotates with the die.",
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


def carton():
    m = Model("shipping_carton", "ShippingCarton")
    m.material("Kraft", (.51, .303, .133), .75, 0, 180, (.59, .43))
    m.material("Fold", (.325, .158, .057), .81, 0, 180)
    m.material("Tape", (.645, .40, .185), .52, 0, 780)
    m.material("Orange", (.995, .142, .007), .49, 0, 780)
    m.material("Print", (.028, .043, .054), .66, 0, 180)
    m.finish(["Kraft", "Fold"], tile_mm=56., pattern="kraft")

    # A closed telescoping carton, with a folded lip above the tear strip.
    base = plate(0, 0, 27, 108, 178, 54, 4.5, .65)
    hollow = plate(0, 0, 29, 102, 172, 52, 2.5)
    m.part("Box", base-hollow, "Kraft")
    m.convex_collider("Box", base, "Kraft")
    lid = plate(0, 0, 57, 124, 186, 6, 5, .8)
    mark = trim(0, 0, 59.95, 55, 55, .1, 2.5, 1.5)
    code = union(box(40, -64 + i*1.3, 59.95, 13, .29 + .2*((i*2) % 3), .1)
                 for i in range(20))
    line = trim(0, 0, 59.95, 114, 176, .1, 3.5, .65)
    m.part("Lid", lid-mark-line-code, "Kraft")
    m.part("Artwork", mark+line+code, "Print")
    m.convex_collider("Lid", lid, "Kraft")
    edge = trim(0, 0, 52.5, 116, 184, 3, 5, 3)
    m.part("Fold", edge, "Fold")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Side{i}", (56.5*sign, 0, 52.5), (3, 180, 3), "Kraft")
        m.collider(f"End{i}", (0, 90.5*sign, 52.5), (110, 3, 3), "Kraft")

    # The orange free end and the bonded kraft end have the same profile
    # and mass. Only the side view reveals which end opens the carton.
    tape = box(-54.1, 0, 39, .2, 97, 12)
    m.part("Strip", tape, "Tape")
    end = plate(0, 0, 0, 16, 29, .4, 2).rotate((0, 90, 0))
    for key, material in (("Pull", "Orange"), ("Seal", "Tape")):
        m.part("EndTape", end, material, key)
    smooth_turns(m, "Box", "Lid", "Fold")
    m.frame("Print", (0, 0, 60))
    options = {
        name: {"Pull": (-54.2, sign*63, 39), "Seal": (-54.2, -sign*63, 39)}
        for name, sign in (("left", 1), ("right", -1))
    }
    m.export([
        "Closed kraft shipping carton with a 52 mm clear print square and an orange tear tab.",
        "3 mm corrugated walls at an effective 180 kg/m3. The doubled lid represents a reinforced top.",
        "Rigid closed shell. The contact hull encloses the cavity, omitting the thin paper tear strip.",
        "The adhesive and paper ends have equal volume and density. Both openings have the same mass.",
        CONTACT,
    ], [BOARD], options, variant_set="Opening")


def build():
    stamp()
    pad()
    carton()


if __name__ == "__main__":
    build()
