"""A tea chest with labelled bays, matching unmarked tins and a serving saucer."""

from itertools import permutations

from manifold3d import CrossSection

from .craft import (BEECH, ESTIMATES, STEEL, annular_contacts, disk, front_print, inlay, ink,
                    lathe, smooth_turns, wrap_grain)
from .instrument_parts import Assembly, link, prism
from .model import Model, box, plate, union
from .trim import place, ring, screws, surround

FOLDER = "tea_chest"
BLENDS = ("MINT", "ROSE", "CHAI")
TIN = "https://www.ikea.com/gb/en/p/blomning-tin-with-lid-off-white-for-coffee-tea-80609027/"
NOTES = [ESTIMATES, "Original tea service. Front is local -Y. The drawer has a pair of retained extension runners.",
         "A prismatic bearing represents both rails, end stops and rolling drag. Tins move under contact alone."]


def woodwork(name):
    m = link(FOLDER, name, ("Brass", "Rubber", "Alloy"), brushed=True)
    m.material("Beech", (.279, .112, .049), .41, 0, 710, (.53, .39))
    m.material("Stained", (.103, .034, .019), .38, 0, 710, (.51, .37))
    m.finish(["Beech", "Stained"], tile_mm=197., pattern="wood")
    return m


def _sprig(z):
    """Three leaves and a fine circle. Every flavour uses the same lid artwork."""
    leaf = disk(-6.5, 7, 0, 9, .3) ^ disk(6.5, 7, 0, 9, .3)
    stem = box(0, -6, 0, .85, 8, .3)
    leaves = union(leaf.rotate((0, 0, angle)).translate((0, -3, 0)) for angle in (-61, 0, 61))
    border = disk(0, 0, 0, 14.3, .3) - disk(0, 0, 0, 13.55, 1)
    return (stem+leaves+border).translate((0, 0, z))


def cabinet():
    m = woodwork("Frame")
    for i, (x, y) in enumerate(((-130, -49), (130, -49), (-130, 120), (130, 120))):
        prism(m, f"Pad{i}", (x, y, 1), (24, 20, 2), "Rubber", 5)
    for name, center, size in (
            ("Base", (0, 37, 8), (306, 198, 12)),
            ("Cover", (0, 37, 122), (310, 202, 12)),
            ("Spine", (0, 127, 65), (288, 10, 102)),
            ("Left", (-147, 31, 65), (10, 182, 102)),
            ("Right", (147, 31, 65), (10, 182, 102))):
        board = plate(*center, *size, 3, .55)
        if name == "Cover":
            motif = _sprig(128).scale((1.65, 1.65, 1)).translate((0, 37, 0))
            inlay(m, name, board, "Beech", "Intarsia", motif, "Stained")
        else:
            m.part(name, board, "Beech")
        m.convex_collider(name, board, "Beech")
    for i, sign in enumerate((-1, 1)):
        prism(m, f"Channel{i}", (sign*109, 32, 15), (23, 170, 2), "Alloy", .8)
    border = plate(0, 37, 128.04, 291, 183, .08, 6) - plate(0, 37, 128.04, 288, 180, 1, 5)
    m.part("Trim", border, "Brass")
    m.detail("CoverLine", surround(284., 176., 4., .73).translate((0, 37, 128)), "Stained")
    m.detail("LidMoulding", surround(310.41, 202.41, 3.21, .35, 1.36).translate((0, 37, 117.6)), "Stained")
    m.detail("PlinthMoulding", surround(306.47, 198.47, 3.23, .36, 1.19).translate((0, 37, 10.9)), "Stained")
    for sign in (-1, 1):
        side = "x" if sign > 0 else "-x"
        moulding = surround(167, 89, 4.6, 2.1, .67)
        m.detail("SideTrim"+str(sign+1), place(moulding, (sign*152, 31, 65), side), "Stained")
        m.detail("Engraving"+str(sign+1), place(_sprig(.15), (sign*152, 31, 65), side), "Brass")
    smooth_turns(m, "Base", "Cover", "Left", "Right")
    m.export(NOTES, [BEECH])


def drawer():
    m = woodwork("Drawer")
    prism(m, "Bottom", (0, 33, 21), (278, 166, 6), "Beech", 3, .4)
    # Identify each storage bay on the drawer, independent of the removable tins.
    prism(m, "Front", (0, -54, 56), (280, 8, 76), "Stained", 2, .5)
    ink(m)
    m.finish(["Ivory"], tile_mm=43, pattern="paper")
    for blend in BLENDS:
        card = plate(0, 0, .32, 64, 18, .64, 2).rotate((90, 0, 0))
        rim = plate(0, 0, .4, 68, 21, .8, 3).rotate((90, 0, 0))
        text = front_print(blend, 11, (0, 0, 0), .64)
        group = "Bay" + blend
        m.part("Card", card - text, "Ivory", group)
        m.part("Name", text, "Carbon", group)
        m.part("Bezel", rim - plate(0, 0, 0, 64, 18, 3, 2).rotate((90, 0, 0)), "Brass", group)
        screws(m, "Tacks", [(x, -0.64, 0) for x in (-29, 29)], "Brass", "Stained",
               side="-y", radius=1.55, group=group)
    prism(m, "Back", (0, 43, 35), (278, 8, 22), "Beech", 2, .5)
    for i, x in enumerate((-132, -44, 44, 132)):
        prism(m, f"Wall{i}", (x, -5.5, 32), (6, 89, 16), "Beech", 1.8)
    for i, sign in enumerate((-1, 1)):
        prism(m, f"Glide{i}", (sign*109, 33, 17), (17, 164, 2), "Alloy", .7)
        stem = disk(0, 0, 0, 5, 20).rotate((90, 0, 0)).translate((sign*24, -68, 61))
        m.part(f"Stem{i}", stem, "Brass")
        m.convex_collider(f"Stem{i}", stem, "Brass")
    pull = plate(0, -86, 61, 76, 16, 22, 5, .9)
    m.part("Pull", pull - plate(0, -86, 61, 72, 12, 18, 3), "Brass")
    # Keep both 6 x 20.2 mm end flats intact when the handle is cooked.
    # Two chords per quarter round, with the 0.9 mm top and bottom bevels omitted.
    profile = CrossSection.square((66, 6), True).offset(5, circular_segments=8)
    grip = profile.extrude(20.2).translate((0, -86, 50.9))
    m.convex_collider("Pull", grip, "Brass")
    m.detail("HandleSeats", union(place(ring(8, 2.95, .87), (x, -58, 61), "-y")
                                  for x in (-24, 24)), "Brass")
    m.detail("PullTrim", place(surround(63., 16., 2.2, .71, .11), (0, -94, 61), "-y"), "Stained")
    m.detail("FrontLine", place(surround(273., 70., 2.1, 1.1, .17), (0, -58, 56), "-y"), "Beech")
    smooth_turns(m, "Front", "Stem0", "Stem1", "Pull")
    centres = (-88, 0, 88)
    for i, x in enumerate(centres):
        m.frame(f"Bay{i}", (x, 0, 24))
    orders = {"_".join(order): {"Bay" + key: (x, -58, 82) for key, x in zip(order, centres)}
              for order in permutations(BLENDS)}
    m.export([*NOTES, "Three flush cards sit in brass frames. Contact omits the 0.8 mm trim."],
             [BEECH], orders, variant_set="Order")


def tin():
    m = Model("tea_tin", "TeaTin")
    m.material("Lacquer", (.292, .029, .017), .28, .08, 7850, (.44, .31))
    m.material("Gilt", (.825, .48, .177), .27, .89, 7850, (.39, .26))
    m.material("Tea", (.086, .042, .017), .7, 0, 245.)
    m.finish(["Lacquer"], tile_mm=33., pattern="powder")
    m.finish(["Gilt"], tile_mm=23., pattern="brushed")
    shell = plate(0, 0, 37.5, 58, 48, 75, 6)
    inside = plate(0, 0, 38.25, 57.4, 47.4, 75.9, 5.7)
    m.part("Can", shell-inside, "Lacquer")
    m.part("Contents", plate(0, 0, 31.3, 57.4, 47.4, 62, 5.7), "Tea")
    # Roll-formed lid with a light bead round its rim.
    skirt = plate(0, 0, 77, 59.2, 49.2, 10, 6.6) - plate(0, 0, 76.25, 58.4, 48.4, 10.7, 6.2)
    m.part("Lid", skirt, "Gilt")
    panel = plate(0, 0, 82.2, 53, 43, .4, 6)
    inlay(m, "LidPanel", panel, "Lacquer", "Medallion", _sprig(82.4), "Gilt")
    band = plate(0, 0, 5.5, 58.4, 48.4, 2.5, 6.2) - shell
    m.part("Stripe", band, "Gilt")
    m.detail("TurnedEdge", surround(59.55, 49.55, 6.77, .28, .7).translate((0, 0, 72.3)), "Gilt")
    m.detail("Shoulder", surround(58.25, 48.25, 6.12, .18, .92).translate((0, 0, 66.4)), "Gilt")
    m.detail("LidLine", surround(50, 40, 5.5, .73, .11).translate((0, 0, 82.4)), "Gilt")
    # The same stamped foil and ornamental border face either side on every tin.
    emblem = _sprig(.15).scale((.89, .89, .31)) + surround(38, 49, 5.5, .59, .09)
    emblem += union(box(0, h, .04, 17, .82, .08) for h in (-18, 18))
    m.detail("Crest", union(place(emblem, (0, y, 37), side) for y, side in ((24, "y"), (-24, "-y"))), "Gilt")
    # Keep the pinch surfaces round at the corners. The flat 0.3 mm sheet
    # rests on an inscribed rectangle in both the drawer and the saucer.
    m.convex_collider("Can", plate(0, 0, 37.65, 58, 48, 74.7, 6), "Lacquer")
    m.collider("Foot", (0, 0, .15), (54, 44, .3), "Lacquer", contact_offset_mm=.16)
    m.convex_collider("Lid", plate(0, 0, 77.2, 59.2, 49.2, 10.4, 6.6), "Gilt")
    smooth_turns(m, "Lid", "LidPanel", "Can", "Stripe")
    m.export([ESTIMATES, "Small sealed tin with a 0.3 mm coated steel body and 0.4 mm lid.",
              "Bonded bulk fill approximates packed loose tea. All three tins share this unmarked design."],
             [TIN, STEEL])


def saucer():
    m = Model("tea_saucer", "Saucer")
    m.material("Clay", (.828, .774, .628), .23, 0., 2290, (.45, .31))
    m.material("Trim", (.038, .060, .201), .25, 0., 2290, (.45, .31))
    m.finish(["Clay", "Trim"], tile_mm=51., pattern="glaze")
    body = lathe([(0, 2), (43, 2), (50, 3), (54, 7), (55, 13), (54, 15),
                  (51, 15), (50, 11), (48, 8), (46, 7), (0, 7)])
    strip = disk(0, 0, 15, 57, 3)
    m.part("Body", body-strip, "Clay")
    m.part("Edge", body ^ strip, "Trim")
    m.detail("Pinstripes", union(ring(r, .55, .058, 96) for r in (42, 44.6)).translate((0, 0, 7)), "Trim")
    stamps = union(disk(40, 0, 7.037, .54, .074, 10).rotate((0, 0, a)) for a in range(0, 360, 6))
    m.detail("Brushwork", stamps, "Trim")
    foot = lathe([(29, 0), (33, 0), (34, 2), (28, 2)])
    m.part("Foot", foot, "Clay")
    m.convex_collider("Foot", foot, "Clay")
    # Establish the support contacts as the tin settles onto the glaze.
    # Keep zero rest offset so the tin sits at the actual 7 mm deck height.
    m.convex_collider("Deck", disk(0, 0, 4.5, 51, 5), "Clay", contact_offset_mm=.16)
    annular_contacts(m, "Rim", 48, 54, 7, 15, "Trim", n=24)
    smooth_turns(m, "Body", "Edge", "Foot", angle=36)
    wrap_grain(m, "Edge", 54)
    m.frame("Centre", (0, 0, 7))
    m.export([ESTIMATES, "Glazed serving plate. Segmented rim, flat central seat and a shallow recessed foot."], [])


def build():
    cabinet()
    drawer()
    tin()
    saucer()
    assembly = Assembly(FOLDER, "Chest")
    base = assembly.body("Frame")
    tray = assembly.body("Drawer")
    assembly.bearing("Glides", base, tray, "Y", (0, 0, 0), (-128, 0), damping=115., max_force=1.4)
    assembly.save(NOTES, [BEECH])


if __name__ == "__main__":
    build()
