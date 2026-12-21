"""A three-tier cassette rack and removable, open, insulated parts tray."""

from .craft import disk, inlay, smooth_turns
from .dispatch import ALUMINIUM, CONTACT, POLYMERS, SILICONE, feet, silicone, trim
from .model import Model, box, face, plate, union

FLOORS = (80, 127, 174)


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

    # Two closed, locked cassettes recessed 34 mm behind the leading edge.
    for group in ("LowerLoad", "UpperLoad"):
        outside = plate(0, 0, 16, 64, 86, 32, 4, 1.5)
        cavity = plate(0, 0, 16, 59, 81, 27, 2.4)
        stripe = face(31.6, 0, 17, .8, 73, 10, 3)
        m.part("Cassette", outside - cavity - stripe, "Denim", group)
        rules = union([box(31.6, -25, 17, 1, 9, 5),
                       box(31.6, 6, 18.8, 1, 46, .8), box(31.6, 3, 15.4, 1, 40, .8)])
        inlay(m, "Label", stripe, "Ivory", "Rules", rules, "Denim", group)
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
    m.finish(["Orange", "Grip"], tile_mm=26.)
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
