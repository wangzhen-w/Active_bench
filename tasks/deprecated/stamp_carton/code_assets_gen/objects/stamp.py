"""A direction-marked hand stamp, an ink pad and a lidded mailer."""

from manifold3d import CrossSection
from PIL import Image, ImageDraw

from code_assets_gen.printing import font
from .craft import smooth_turns, text_solid
from .dispatch import ALUMINIUM, BOARD, CONTACT, POLYMERS, SILICONE, feet, silicone, trim
from .model import Model, box, plate, union
from .trim import place, sticker, surround


def stamp():
    m = Model("arrow_stamp", "ArrowStamp")
    m.material("Carmine", (.543, .018, .027), .29, 0, 1040, (.5, .37))
    m.material("Aluminium", (.57, .59, .63), .25, .97, 2700, (.41, .3))
    m.material("Grip", (.029, .026, .031), .58, 0, 1150, (.85, .68))
    m.material("Cushion", (.85, .78, .61), .67, 0, 1150, (.7, .57))
    m.material("InkedRubber", (.015, .027, .062), .54, 0, 1150, (.73, .59), .04)
    m.finish(["Grip", "Carmine", "InkedRubber"], tile_mm=23.)
    m.finish(["Aluminium"], tile_mm=36, pattern="brushed")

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

    # The split lines and grip texture are common to every die angle.
    m.detail("SkirtJoint", surround(44.09, 44.09, 4.045, .28, .68).translate((0, 0, 9.56)), "Grip")
    m.detail("Retainer", surround(33.07, 33.07, 6.035, .24, .61).translate((0, 0, 50.75)), "Aluminium")
    m.coating("Tread", (.011, .013, .016), .76)
    m.detail("RaisedGrip", union(surround(29.24, 29.24, 5.12, .25, .75).translate((0, 0, z))
                                 for z in range(22, 49, 3)), "Tread")
    m.detail("Shoulder", surround(31., 31., 6.8, 1.44, .28).translate((0, 0, 13.8)), "Grip")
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
    m.coating("Nickel", (.47, .48, .50), .38, .86)
    m.detail("BedTrim", surround(61.25, 61.25, 5.625, .78, .25).translate((0, 0, 8.8)), "Nickel")
    m.detail("MouldLine", surround(68.16, 68.16, 7.08, .49, .61).translate((0, 0, 3.9)), "Rubber")
    m.detail("PadSize", place(text_solid("No. 58", 2.71), (-34, 0, 6.32), "-x"), "Nickel")
    smooth_turns(m, "Case", "InkBed")
    m.export([
        "Original 68 x 68 x 10 mm ABS pad. The inked felt sits 1.2 mm above the rim.",
        "Effective saturated felt density estimated at 390 kg/m3. Colliders omit small case fillets.",
        CONTACT,
    ], [POLYMERS, SILICONE])


def consignment():
    """Small adhesive stock ticket with thermal printing, independent of the lid mark."""
    paper, ink = "#e4dfcc", "#2a2a28"
    sheet = Image.new("RGB", (540, 924), paper)
    d = ImageDraw.Draw(sheet)
    d.rectangle((22, 22, 518, 902), outline=ink, width=4)
    d.rectangle((22, 22, 184, 137), fill=ink)
    d.text((103, 78), "PX", paper, font(82, True), anchor="mm")
    d.text((204, 54), "PARCEL", ink, font(44, True), anchor="lm")
    d.text((207, 105), "GROUND  /  48 H", ink, font(27), anchor="lm")
    d.line((22, 137, 518, 137), ink, 4)
    d.text((42, 188), "SUPPLY  706", ink, font(48, True), anchor="lm")
    d.text((42, 235), "COMPONENTS     BATCH 09", ink, font(28), anchor="lm")
    d.line((22, 277, 518, 277), ink, 3)
    for j, label in enumerate(("ACCOUNTS", "ITEM COUNT", "UNIT PACK")):
        y = 315+52*j
        d.text((42, y), label, ink, font(19, True), anchor="lm")
        d.line((210, y+5, 477, y+5), ink, 2)
    d.line((22, 472, 518, 472), ink, 3)
    d.text((42, 543), "R75", ink, font(90, True), anchor="lm")
    d.text((490, 543), "S  /  04", ink, font(46, True), anchor="rm")
    d.line((22, 604, 518, 604), ink, 3)
    x = 49
    for n in range(54):
        width = 2+2*((n*n+7*n+3) % 5)
        if x+width > 493:
            break
        d.rectangle((x, 636, x+width-1, 817), fill=ink)
        x += width+2*(1+n%3)
    d.text((270, 858), "7  21039  850482  73", ink, font(34), anchor="mm")
    return sheet


def finishing(m):
    # The stamp square and the reading band across all four walls are kept clear.
    m.coating("Gum", (.285, .133, .048), .42)
    m.coating("Score", (.179, .086, .031), .89)
    m.finish(["Gum", "Score"], tile_mm=92, pattern="paper")
    m.detail("FoldLines", union(surround(108.08, 178.08, 4.54, .25, .73).translate((0, 0, z))
                                for z in (4.71, 47.54)), "Score")
    m.detail("EndFlaps", union(box(sx*44.75, sy*89.04, 26.5, 1., .08, 41.)
                               for sx in (-1, 1) for sy in (-1, 1)), "Fold")
    m.detail("CornerSeams", union(box(sx*54.045, sy*80.1, 26.5, .09, .93, 42.)
                                 for sx in (-1, 1) for sy in (-1, 1)), "Score")
    # Keep the label and tape below a 55 micron simulated ink impression, even on a missed press.
    sticker(m, "Ticket", (-2., 58, 60), 39., 66.7, consignment(), roll=-89.5, radius=.66, rough=.74, depth=.031)
    # One length of brown paper tape laps under the doubled edge of the lid.
    strip = box(0, -75.5, 60.017, 114.51, 14., .034)
    for sx in (-1, 1):
        strip += box(sx*58.06, -75.5, 55.1, .12, 14, 8.27)
        strip += box(sx*54.07, -75.5, 36.3, .14, 14, 35.)
        strip += box(sx*56., -75.5, 50.94, 4.18, 14, .12)
        strip += box(0, 0, 0, 1.23, 14, .12).rotate((0, sx*45, 0)).translate((sx*57.64, -75.5, 59.64))
    m.detail("Seal", strip, "Gum")
    m.detail("Batch", place(text_solid("K 18    01864", 3.24, .032), (29.56, -51.4, 60), roll=-90), "Print")
    m.detail("Grade", place(text_solid("KRAFT   /   B-3", 3.16, .032), (-45, 0, 60), roll=-90), "Print")
    m.detail("SideCode", union(box(s*54.08, 62.2+1.13*i, 12.46, .16, .34+.16*((i*2) % 3), 8.2)
                               for i in range(14) for s in (-1, 1)), "Print")


def carton():
    m = Model("shipping_carton", "ShippingCarton")
    m.material("Kraft", (.357, .195, .085), .75, 0, 180, (.59, .43))
    m.material("Fold", (.248, .122, .042), .81, 0, 180)
    m.material("Print", (.028, .043, .054), .66, 0, 180)
    m.finish(["Kraft", "Fold"], tile_mm=106., pattern="kraft")

    # A closed telescoping carton, with a folded lip over all four walls.
    base = plate(0, 0, 27, 108, 178, 54, 4.5, .65)
    hollow = plate(0, 0, 29, 102, 172, 52, 2.5)
    m.part("Box", base-hollow, "Kraft")
    # Keep the bearing faces coplanar. A simplified convex hull of the
    # filleted mesh can discard vertices from one edge of a broad flat face.
    m.collider("Box", (0, 0, 27), (107.5, 177.5, 54), "Kraft")
    lid = plate(0, 0, 57, 116, 186, 6, 5, .8)
    mark = trim(0, 0, 59.95, 55, 55, .1, 2.5, 1.5)
    code = union(box(40, -64 + i*1.3, 59.95, 13, .29 + .2*((i*2) % 3), .1)
                 for i in range(20))
    line = trim(0, 0, 59.95, 106, 176, .1, 3.5, .65)
    m.part("Lid", lid-mark-line-code, "Kraft")
    m.part("Artwork", mark+line+code, "Print")
    m.collider("Lid", (0, 0, 57), (115.5, 185.5, 6), "Kraft")
    edge = trim(0, 0, 52.5, 116, 184, 3, 5, 3)
    m.part("Fold", edge, "Fold")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Side{i}", (56.5*sign, 0, 52.5), (3, 180, 3), "Kraft")
        m.collider(f"End{i}", (0, 90.5*sign, 52.5), (110, 3, 3), "Kraft")

    # A single flexographic print sits directly on the corrugate. The local
    # +X normal of this frame is also the required direction on the lid.
    word = text_solid("OPEN", 13.5, .035).rotate((90, 0, 90))
    line = union(box(.0175, i*6, -10, .035, 4.3, 1.55) for i in range(-5, 6))
    m.part("Word", word, "Print", "Mark")
    m.part("Dashes", line, "Print", "Mark")
    finishing(m)
    smooth_turns(m, "Box", "Lid", "Fold")
    m.frame("Print", (0, 0, 60))
    options = {
        "front": {"Mark": (-54, 0, 32, 180)},
        "back": {"Mark": (54, 0, 32, 0)},
        "left": {"Mark": (0, 89, 32, 90)},
        "right": {"Mark": (0, -89, 32, -90)},
    }
    m.export([
        "Closed kraft shipping carton with a 52 mm clear stamp square and OPEN printed on one side.",
        "3 mm corrugated walls at an effective 180 kg/m3. The doubled lid represents a reinforced top.",
        "The closed shell has flat contact faces. Collision boxes omit corner radii and the 35 micron ink film.",
        CONTACT,
    ], [BOARD], options, variant_set="MarkedFace")


def build():
    stamp()
    pad()
    carton()


if __name__ == "__main__":
    build()
