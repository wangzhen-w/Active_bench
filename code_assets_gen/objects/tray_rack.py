"""A three-tier cassette rack and removable, open, insulated parts tray."""

from PIL import Image, ImageDraw

from code_assets_gen.printing import font
from .craft import disk, inlay, smooth_turns
from .dispatch import ALUMINIUM, CONTACT, POLYMERS, SILICONE, feet, silicone, trim
from .model import Model, box, face, plate, union
from .trim import data_plate, place, screws, sticker, surround

FLOORS = (80, 127, 174)


def asset_strip():
    paper = Image.new("RGB", (942, 128), "#e8e1cd")
    d = ImageDraw.Draw(paper)
    ink = "#292d33"
    d.rectangle((27, 14, 186, 112), fill="#3c5266")
    d.text((106, 64), "BX", "#f8ebd3", font(72, True), anchor="mm")
    d.text((205, 43), "COMPONENTS", ink, font(42, True), anchor="lm")
    d.text((207, 89), "ANTI-STATIC    /    ABS", ink, font(26), anchor="lm")
    for i in range(36):
        x = 568+9*i
        d.rectangle((x, 24, x+2+(7*i % 5), 104), fill=ink)
    return paper


def hardware(m):
    # Keep all ledges and side fittings identical on the three shelves.
    m.detail("DrawerSeal", place(surround(89, 57, 3., .86, .14), (52, 0, 42), "x"), "Rubber")
    m.detail("PullTrim", place(surround(62.82, 23.82, 8.41, 2.39, .28), (52, 0, 50), "x"), "Alloy")
    m.detail("PullLip", place(surround(59.28, 20.28, 6.64, .62, .36), (52, 0, 50), "x"), "Rubber")
    sticker(m, "Maker", (52, 0, 26), 34, 11.3, data_plate("MX 104", "PARTS CABINET", dark=True), side="x")
    screws(m, "FasciaPins", [(52, y, z) for y in (-39., 39.) for z in (19., 65.)],
           "Alloy", "Rubber", side="x", radius=1.85)
    m.detail("Seams", union(surround(104., 104., 3.5, 1.4, .85).translate((0, 0, z))
                           for z in (9.38, 216.76)), "Rubber")
    for i, sy in enumerate((-1, 1)):
        side = "-y" if sy < 0 else "y"
        screws(m, f"ShelfPins{i}", [(x, 52*sy, h-2) for x in (-41, 41) for h in FLOORS],
               "Alloy", "Rubber", side=side, radius=2.2)
        m.detail(f"CornerFold{i}", box(-45, 52.06*sy, 113., .76, .12, 206), "Rubber")
        m.detail(f"SidePressing{i}", union(place(surround(17, 165, 7., .76, .24), (x, 52*sy, 113.), side)
                                          for x in (-19, 19)), "Alloy")
    m.detail("ShelfEdges", union(box(52.06, 0, h-2, .12, 91.3, 1.43) for h in FLOORS), "Denim")
    m.detail("RearVents", union(place(plate(0, 0, .06, 4., 15., .12, 1.9), (-52, y, 42), "-x")
                                for y in range(-32, 33, 8)), "Rubber")
    sticker(m, "Code", (-33., 0., 221), 44.22, 14.72, data_plate("MX 104", "ALUMINIUM"),
            roll=90, radius=1.1)


def rack():
    m = Model("tray_rack", "TrayRack")
    m.material("Slate", (.351, .309, .259), .44, .04, 2700, (.43, .34))
    m.material("Alloy", (.42, .47, .54), .28, .92, 2700, (.41, .32))
    m.material("Denim", (.064, .103, .179), .42, 0, 1040, (.49, .36))
    m.material("Ivory", (.87, .84, .72), .47, 0, 1040)
    silicone(m)
    m.finish(["Slate"], tile_mm=42., pattern="powder")
    m.finish(["Denim"], tile_mm=36.)
    m.finish(["Alloy"], tile_mm=41., pattern="brushed")
    feet(m, 40, 40, 8)
    deck = plate(0, 0, 6, 104, 104, 8, 3.5, .65)
    m.part("Deck", deck, "Slate")
    m.convex_collider("Deck", deck, "Slate")
    # The lower drawer is closed. Its recessed pull and the open shelving
    # share the same front plane so an inserted tray can sit flush.
    drawer = plate(-3, 0, 41.75, 90, 94, 63.5, 3, .7)
    m.part("Drawer", drawer - box(-3, 0, 45, 85, 89, 65), "Alloy")
    fascia = face(47, 0, 42, 10, 94, 62, 4, 1)
    pull = face(48, 0, 50, 12, 58, 19, 6)
    m.part("DrawerFront", fascia - pull, "Slate")
    m.part("Recess", face(43, 0, 50, 2, 58, 19, 6), "Denim")
    # The recess is only 8 mm deep. The convex front approximates the relief.
    m.convex_collider("DrawerFront", fascia, "Slate")
    for i, sign in enumerate((-1, 1)):
        side = plate(0, 50*sign, 113.5, 104, 4, 207, 1.6)
        m.part(f"Upright{i}", side, "Slate")
        m.collider(f"Upright{i}", (0, 50*sign, 113.5), (104, 4, 207), "Slate")
    m.part("Back", box(-50, 0, 113.5, 4, 96, 207), "Slate")
    m.collider("Back", (-50, 0, 113.5), (4, 96, 207), "Slate")
    for index, h in enumerate(FLOORS):
        m.frame(f"Bay{index}", (-3, 0, h))
        panel = plate(2, 0, h-2, 100, 96, 4, 1.5, .5)
        m.part(f"Shelf{index}", panel, "Alloy")
        # A flat contact face at the bay datum lets the entire tray floor
        # take the load as the wrist releases the projecting handle.
        m.collider(f"Shelf{index}", (2, 0, h-2), (100, 96, 4), "Alloy")
    cover = plate(0, 0, 219, 104, 104, 4, 3.5, .75)
    bosses = union(disk(x, y, 220.5, 2.8, 1) for x in (-43, 43) for y in (-47.5, 47.5))
    slots = union(box(x, y, 220.8, .65, 4.2, .4) for x in (-43, 43) for y in (-47.5, 47.5))
    m.part("Cover", cover - bosses, "Slate")
    m.part("FlushFasteners", bosses - slots, "Alloy")
    m.convex_collider("Cover", cover, "Slate")
    hardware(m)

    # Two closed, locked cassettes recessed 34 mm behind the leading edge.
    label = asset_strip()
    for group in ("LowerLoad", "UpperLoad"):
        outside = plate(0, 0, 16, 64, 86, 32, 4, 1.5)
        cavity = plate(0, 0, 16, 59, 81, 27, 2.4)
        stripe = face(31.6, 0, 17, .8, 73, 10, 3)
        m.part("Cassette", outside - cavity - stripe, "Denim", group)
        rules = union([box(31.6, -25, 17, 1, 9, 5),
                       box(31.6, 6, 18.8, 1, 46, .8), box(31.6, 3, 15.4, 1, 40, .8)])
        inlay(m, "Label", stripe, "Ivory", "Rules", rules, "Denim", group)
        sticker(m, "Batch", (32, 0, 17), 74, 11, label, side="x", radius=3.5, group=group, pigment="Ticket")
        m.detail("Clamshell", surround(64.1, 86.1, 4.05, .47, .88).translate((0, 0, 26)), "Rubber", group)
        m.detail("Catch", union(face(32.16, y, 26, .32, 8, 5, 1.03) for y in (-27., 27.)), "Denim", group)
        m.convex_collider("Cassette", outside, "Denim", group)

    smooth_turns(m, "Deck", "Cover", "DrawerFront", "FlushFasteners", "Shelf0", "Shelf1",
                 "Shelf2", "Cassette", "Label")
    options = {}
    for vacancy in range(3):
        occupied = [z for level, z in enumerate(FLOORS) if level != vacancy]
        options[str(vacancy)] = {"LowerLoad": (-14, 0, occupied[0]), "UpperLoad": (-14, 0, occupied[1])}
    m.export([
        "Original aluminium rack. Clear 96 x 43 mm openings face +X. Shelf pitch 47 mm.",
        "Fixed lower parts drawer with a shallow pull. Its contact hull spans the 8 mm relief.",
        "The two hollow ABS cassettes are docked to their shelves and move with the rack.",
        "Collision panels preserve each opening. Closed cassettes have bevelled contact hulls.",
        CONTACT,
    ], [ALUMINIUM, POLYMERS, SILICONE], options, variant_set="Vacancy")


def tray():
    m = Model("handled_tray", "HandledTray")
    m.material("Orange", (.91, .193, .014), .44, 0, 1040, (.52, .39))
    m.material("Grip", (.052, .068, .085), .65, 0, 1150, (.85, .67))
    m.material("Ivory", (.87, .84, .72), .47, 0, 1040)
    m.finish(["Orange"], tile_mm=26.)
    m.finish(["Grip"], tile_mm=20., pattern="powder")
    wall = plate(0, 0, 10.5, 80, 78, 21, 5, .65)
    pocket = plate(0, 0, 13, 74, 72, 20, 3)
    keyline = trim(0, 0, 20.8, 78, 76, .4, 4, 1.)
    m.part("Tub", wall - pocket - keyline, "Orange")
    m.part("Rim", keyline, "Ivory")
    m.convex_collider("Floor", plate(0, 0, 1.5, 80, 78, 3, 5, .65), "Orange")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"End{i}", (38.5*sign, 0, 12), (3, 76, 18), "Orange")
        m.collider(f"Side{i}", (0, 37.5*sign, 12), (74, 3, 18), "Orange")

    # The thin tongue clears the lip. The pinch faces remain outside even when fully inserted.
    tongue = box(53, 0, 13, 26, 20, 10)
    m.part("Tongue", tongue, "Orange")
    m.collider("Tongue", (53, 0, 13), (26, 20, 10), "Orange")
    handle = plate(86, 0, 21, 40, 30, 32, 5, 1.7)
    void = plate(86, 0, 21, 35, 25, 27, 3.5)
    pockets = union(box(86, sign*14.5, 21, 28, 1, 25) for sign in (-1, 1))
    m.part("Handle", handle - void - pockets, "Orange")
    m.part("Pads", pockets, "Grip")
    m.coating("Recess", (.023, .03, .039), .76)
    m.coating("Ochre", (.52, .082, .013), .53)
    m.detail("Tread", union(box(x, sy*15.04, 21, 1.3, .08, 20.5) for sy in (-1, 1) for x in range(76, 97, 4)),
             "Recess")
    m.detail("HandleJoint", surround(40.13, 30.13, 5.065, .52, .68).translate((86, 0, 34.17)), "Ochre")
    m.detail("RimBand", surround(80.16, 78.16, 5.08, .39, 1.).translate((0, 0, 18.8)), "Ochre")
    ribs = union(box(x, 0, 3.12, 1.82, 57., .24) for x in range(-24, 25, 12))
    m.detail("Stiffeners", surround(68., 66., 4.2, .85, .28).translate((0, 0, 3)) + ribs, "Ochre")
    screws(m, "HandlePins", [(86, y, 37) for y in (-9, 9)], "Grip", "Recess", radius=1.97)
    m.convex_collider("Handle", handle, "Grip")
    smooth_turns(m, "Tub", "Rim", "Handle")
    m.export([
        "Original orange 80 x 78 x 21 mm parts tray with 3 mm walls and an extended pinch handle.",
        "Sealed hollow ABS grip with two flush silicone pads. A single pad-material hull approximates the grip.",
        "The open tub uses separate floor and wall contacts. Small corner radii on walls are omitted.",
        CONTACT,
    ], [POLYMERS, SILICONE])


def build():
    rack()
    tray()


if __name__ == "__main__":
    build()
