"""A kitchen drainboard, a chopping board and matching upright side plates."""

from math import sqrt

from manifold3d import CrossSection, FillRule

from .craft import ABS, BEECH, ESTIMATES, disk, footpads, lathe, rubber, smooth_turns
from .model import Model, box, plate, union

# Plate edges rest between two round non-slip ribs. Both the drying rack and
# single rest use the same groove so a plate can stand freely in either.
RADIUS = 60
RAIL_X = 24
RAIL_Z = 19
RAIL_R = 4
CENTRE_Z = RAIL_Z + sqrt((RADIUS + RAIL_R)**2 - RAIL_X**2)
SLOTS = (24, 65, 106)


def build_plate():
    m = Model("side_plate", "SidePlate")
    for name, colour in (("Ivory", (.92, .86, .72)), ("Cobalt", (.023, .116, .354)), ("Ochre", (.85, .44, .075))):
        m.material(name, colour, .28, 0, 1040, (.44, .31), .13)
    m.finish(["Ivory", "Cobalt", "Ochre"], tile_mm=54)
    m.gloss(["Ivory", "Cobalt", "Ochre"], roughness=.17)

    # Radial sections in the plane of the lathe. The plate opens towards -Y,
    # leaving a flat lip broad enough to lift without entering the well.
    well = [(0, -6.5), (36, -6.5), (39, -6.3), (45, -4.5), (47, -4),
            (47, 4), (45, 3.6), (43, 2.6), (39, -.8), (37, -1.8), (34, -2.1), (0, -2.1)]
    lip = [(47, -4), (58, -4), (59.4, -3.6), (60, -2.6),
           (60, 2.6), (59.4, 3.6), (58, 4), (47, 4)]
    stripe = lathe([(55, 3.5), (56.6, 3.5), (56.6, 4.5), (55, 4.5)], 96)
    detail, rim = lathe(lip, 96).split(stripe)
    m.part("Well", lathe(well, 96).rotate((90, 0, 0)), "Ivory")
    m.part("Rim", rim.rotate((90, 0, 0)), "Cobalt")
    m.part("Pinstripe", detail.rotate((90, 0, 0)), "Ochre")
    smooth_turns(m, "Well", "Rim", "Pinstripe", angle=45)

    # Keep the dish open and the lip round, including the underside contacted by the fingers.
    m.convex_collider("Base", disk(0, 0, -4.3, 34, 4.4).rotate((90, 0, 0)), "Ivory")
    section = [(34, -6.5), (38, -6.5), (47, -4), (60, -4), (60, 4), (47, 4), (34, -2.1)]
    arc = CrossSection([section], FillRule.EvenOdd).revolve(8, 30)
    for i in range(12):
        shell = arc.rotate((0, 0, i*30)).rotate((90, 0, 0))
        m.convex_collider(f"Flange{i}", shell, "Cobalt")
    m.export([
        "Original 120 mm reusable picnic plate. Through-coloured ABS with a moulded contrasting rim.",
        "A flat base and twelve convex rim sectors retain the well. The outer bevel is square in contact.",
        ESTIMATES,
    ], [ABS])


def build_board():
    m = Model("chopping_board", "ChoppingBoard")
    m.material("Beech", (.489, .26, .099), .45, 0, 710, (.53, .39), .10)
    m.finish(["Beech"], tile_mm=195, pattern="wood")
    blank = plate(0, 184, 0, 274, 368, 16, 17, 2)
    handle = plate(75, 333, 0, 72, 24, 22, 11)
    groove = plate(0, 184, 8, 256, 350, 4, 16) - plate(0, 184, 8, 246, 340, 6, 11)
    m.part("Board", (blank - handle - groove).rotate((90, 0, 0)), "Beech")
    smooth_turns(m, "Board")
    # Slabs on either side of the through-slot preserve the handle opening.
    for name, x, z, w, h in (("Lower", 0, 160.5, 280, 321), ("Upper", 0, 356.5, 280, 23),
                              ("Left", -49, 333, 176, 24), ("Right", 124, 333, 26, 24)):
        m.convex_collider(name, (blank ^ box(x, z, 0, w, h, 20)).rotate((90, 0, 0)), "Beech")
    m.export([
        "Original solid beech chopping board with a through handle. Contact omits the shallow juice groove",
        "and squares the ends of the carry slot. The bottom edge rests on a pair of rubber seats.",
        ESTIMATES,
    ], [BEECH])


def _materials(m):
    m.material("Mist", (.57, .76, .75), .38, 0, 1040, (.43, .32), .11)
    m.material("Lagoon", (.033, .21, .22), .4, 0, 1040, (.43, .32), .11)
    rubber(m)
    m.finish(["Mist", "Lagoon", "Rubber"], tile_mm=46)


def _fit(m, name, solid, material):
    m.part(name, solid, material)
    m.convex_collider(name, solid, material)


def _supports(m, x, rows, height):
    length = rows[-1] - rows[0] + 42
    mid = (rows[-1] + rows[0]) / 2
    for s, side in ((-1, "Left"), (1, "Right")):
        xx = x + RAIL_X*s
        stem = plate(xx, mid, 11.5, 8, length, 7, 2)
        _fit(m, side+"Stem", stem, "Lagoon")
        rail = disk(0, 0, 0, RAIL_R, length, 40).rotate((90, 0, 0)).translate((xx, mid, RAIL_Z))
        _fit(m, side+"Runner", rail, "Rubber")
        for index, y in enumerate(rows):
            for direction, label in ((-1, "Front"), (1, "Back")):
                post = lathe([(0, 8), (4, 8), (4, height-7), (3.5, height-2),
                              (2, height-.4), (0, height)], 24)
                name = f"{side}{label}Peg{index}"
                _fit(m, name, post.translate((x+50*s, y+10*direction, 0)), "Lagoon")
                smooth_turns(m, name)
    for index, y in enumerate(rows):
        m.frame(f"Slot{index}", (x, y, CENTRE_Z))


def build_rest():
    m = Model("plate_rest", "PlateRest")
    _materials(m)
    _fit(m, "Mat", plate(0, 0, 4, 142, 76, 8, 11, 1), "Mist")
    _supports(m, 0, (0,), 84)
    for i, y in enumerate((-29, 29)):
        _fit(m, f"Edge{i}", plate(0, y, 10, 125, 4, 4, 1.8), "Lagoon")
    m.export([
        "A moulded single-plate rest with anti-slip ribs. Rubber ribs are modelled as rigid.",
        ESTIMATES,
    ], [ABS])


def _cutlery_cup(m):
    # Open at the top with a divider, a rolled lip and low drain notches
    # on the long sides. The notches lead out onto the drainboard.
    x, y = -70, 35
    outside = plate(x, y, 92, 78, 168, 168, 11)
    inside = plate(x, y, 92, 70, 160, 172, 7)
    slots = union(box(x, y+dy, 25, 82, 8, 36) for dy in (-60, -42, -24, 24, 42, 60))
    m.part("CutleryCup", outside-inside-slots, "Lagoon")
    rim = plate(x, y, 172, 82, 172, 8, 13, 1) - outside
    m.part("Cuff", rim, "Mist")
    smooth_turns(m, "CutleryCup", "Cuff")
    for s, side in ((-1, "Left"), (1, "Right")):
        m.collider(side+"Side", (x+s*37, y, 109.5), (4, 160, 133), "Lagoon")
        m.collider(side+"End", (x, y+s*82, 92), (70, 4, 168), "Lagoon")
        for i, (dy, d) in enumerate(((-72, 16), (-51, 10), (-33, 10), (0, 40),
                                      (33, 10), (51, 10), (72, 16))):
            m.collider(f"{side}Notch{i}", (x+s*37, y+dy, 25.5), (4, d, 35), "Lagoon")
    _fit(m, "Divider", plate(x, y, 84, 70, 4, 152, 1.5), "Lagoon")


def build_drainer():
    m = Model("dish_drainer", "DishDrainer")
    _materials(m)
    _fit(m, "Basin", plate(0, 0, 5.5, 288, 280, 5, 17, .8), "Mist")
    footpads(m, 120, 118, size=(23, 22, 3))
    edge = plate(0, 0, 13, 288, 280, 10, 17, 1) - plate(0, 0, 13, 278, 270, 14, 12)
    m.part("Lip", edge, "Lagoon")
    for s, side in ((-1, "Left"), (1, "Right")):
        m.collider(side+"Rim", (s*141.5, 0, 13), (5, 260, 10), "Lagoon")
        m.collider(side+"EndRim", (0, s*137.5, 13), (264, 5, 10), "Lagoon")
        _fit(m, side+"Pad", plate(94*s, -87, 12, 48, 18, 8, 4), "Rubber")
        for dy, label in ((-14, "Front"), (14, "Back")):
            post = lathe([(0, 8), (5, 8), (5, 112), (4, 118), (3, 119.6), (0, 120)], 24)
            name = side+label+"BoardStop"
            _fit(m, name, post.translate((94*s, -87+dy, 0)), "Lagoon")
            smooth_turns(m, name)
    for index, x in enumerate((-128, -12, 4, 19, 51, 62, 73, 105, 120)):
        _fit(m, f"Rib{index}", plate(x, 35, 9, 4, 188, 2, 1.5, .5), "Mist")
    _cutlery_cup(m)
    _supports(m, 62, SLOTS, 86)
    m.frame("BoardSeat", (0, -87, 16))
    m.export([
        "Original kitchen ABS drainer with a divided utensil cup, a board stand and three plate bays.",
        "Rubber feet, cushions and rounded runners use rigid contact. The tray rim and cup have square",
        "contact corners. The cup's 2 mm outer cuff uses the wall contact. Its six side drains remain open.",
        ESTIMATES,
    ], [ABS])


def build():
    build_plate()
    build_board()
    build_rest()
    build_drainer()


if __name__ == "__main__":
    build()
