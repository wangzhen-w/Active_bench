"""Build a wooden travelling puzzle, two tilted tile racks and inlaid dominoes."""

from math import cos, radians, sin

from manifold3d import CrossSection, Manifold

from .craft import BEECH, ESTIMATES, slot_screws, smooth_turns
from .model import Model, box, plate, union

REFERENCES = [
    "https://alexcramer.com/pages/domino-buying-guide",
    "https://www.plexiglas.de/files/plexiglas-content/pdf/technische-informationen/222-7-PLEXIGLAS-Resist-EN.pdf#page=2",
    "https://alloys.copper.org/alloy/C26000",
]
NOTES = [
    "Original design. Classic 2:1 domino proportions enlarged to 80 x 40 x 16 mm for the robot.",
    "Cast PMMA, flush contrasting PMMA inlays and C260 brass. Pigments do not change nominal density.",
    "Inlay and pocket volumes cancel for every value. The parts list describes the default values.",
    "Dry friction, restitution and damping are estimates. Rigid bonded layers, no adhesive film.",
]
DOTS = {
    1: [(0, 0)],
    2: [(-1, -1), (1, 1)],
    3: [(-1, -1), (0, 0), (1, 1)],
    4: [(-1, -1), (-1, 1), (1, -1), (1, 1)],
    5: [(-1, -1), (-1, 1), (0, 0), (1, -1), (1, 1)],
    6: [(x, y) for x in (-1, 1) for y in (-1, 0, 1)],
}


def _materials(m):
    m.material("Ivory", (.787, .688, .511), .30, 0, 1190, (.43, .31), .18)
    m.material("Mulberry", (.119, .023, .051), .27, 0, 1190, (.43, .31), .18)
    m.material("Ebony", (.004, .005, .008), .36, 0, 1190)
    m.material("Brass", (.82, .495, .16), .27, 1, 8530)
    m.finish(["Ivory", "Mulberry", "Ebony"], tile_mm=31., seed=917)


def _disc(x, y, z, r, h):
    return Manifold.cylinder(h, r, circular_segments=48, center=True).translate((x, y, z))


def _ring(w, d, r, z, thickness, width):
    return (plate(0, 0, z, w, d, thickness, r)
            - plate(0, 0, z, w-2*width, d-2*width, thickness+1, r-width))


def _inlay(m, name, x, z, values):
    panel = plate(x, 0, z-.5, 32, 33, 1, 2)

    def insert(value):
        dots = union(_disc(x+9.6*a, 9.8*b, z-.5, 4.32, 1) for a, b in DOTS[value])
        m.part(name+"Face", panel-dots, "Ivory")
        m.part(name+"Pips", dots, "Ebony")

    if len(values) == 1:
        insert(values[0])
    else:
        variants = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet(name)
        for value in reversed(values):
            variants.AddVariant(str(value))
            variants.SetVariantSelection(str(value))
            with variants.GetVariantEditContext():
                insert(value)
    return panel


def _tile(m, prefix, x, z, first, second):
    m.part(prefix+"Back", plate(x, 0, z-6.5, 80, 40, 3, 3.5, .55), "Mulberry")
    m.part(prefix+"Band", plate(x, 0, z-4.75, 79.9, 39.9, .5, 3.45), "Brass")
    cap = plate(x, 0, z+1.75, 80, 40, 12.5, 3.5, .8)
    pin_cut = _disc(x, 0, z+8, 2.25, 3.2)
    line_cut = plate(x, 0, z+8, 1.4, 36, 1.6, .65)
    m.part(prefix+"Pin", _disc(x, 0, z+7.2, 2.25, 1.6), "Brass")
    m.part(prefix+"Divider", plate(x, 0, z+7.6, 1.4, 36, .8, .65)-pin_cut, "Ebony")
    left = _inlay(m, first[0], x-20, z+8, first[1])
    right = _inlay(m, second[0], x+20, z+8, second[1])
    m.part(prefix+"Body", cap-pin_cut-line_cut-left-right, "Ivory")
    smooth_turns(m, prefix+"Body", prefix+"Back", prefix+"Band", prefix+"Pin")
    m.convex_collider(prefix+"Tile", plate(x, 0, z, 80, 40, 16, 3.5, .8), "Ivory")


def build_tile():
    m = Model("domino_tile", "DominoTile")
    _materials(m)
    _tile(m, "", 0, 0, ("First", (1, 4)), ("Second", (2, 5)))
    m.export(NOTES + [
        "First and Second are the -X and +X halves. Numbers may be changed independently.",
        "One bevelled convex contact hull. The narrow central seam and brass trim are flush.",
    ], REFERENCES)


def _woodwork(m):
    m.material("Beech", (.244, .104, .042), .42, 0, 710, (.52, .38), .14)
    m.material("Rubber", (.012, .013, .014), .74, 0, 1150, (.83, .66), .08)
    m.finish(["Beech"], tile_mm=144, pattern="wood", seed=592)


def _pads(m, points, w, d):
    for i, (x, y) in enumerate(points):
        foot = plate(x, y, .5, w, d, 1, 3)
        m.part(f"Pad{i}", foot, "Rubber")
        m.convex_collider(f"Pad{i}", foot, "Rubber")


def _window(m, name, start, end, sill):
    # Both sleeves open towards the player (-X). The far back panel bridges
    # the complete tile, the near one sits in the space just beyond its end.
    x = (start + end) / 2
    length = end - start
    roof = 55
    for sign, edge in ((-1, "Right"), (1, "Left")):
        leg = plate(x, 34*sign, 32.5, length, 5, 45, 1.4)
        m.part(name+edge, leg, "Beech")
        m.convex_collider(name+edge, leg, "Beech")
    # A low stop retains the tile while letting room light into the sleeve.
    back = plate(end-2, 0, (sill+31)/2, 4, 63, 31-sill, .7)
    m.part(name+"BackPanel", back, "Beech")
    m.convex_collider(name+"BackPanel", back, "Beech")

    # A rounded cap, with a brass lip around the viewing opening. Screws
    # seat in recesses in the wood, leaving the entire centre slot free.
    lid = plate(x, 0, roof+2.5, length, 76, 5, 4.5, .8)
    holes, heads = slot_screws([(xx, yy, roof+5) for xx in (start+7, end-7) for yy in (-34, 34)])
    lip = box(start+1.8, 0, roof+2.5, 1.6, 80, 8) ^ lid
    m.part(name+"Cap", lid-lip-holes, "Beech")
    m.part(name+"Trim", lip+heads, "Brass")
    m.convex_collider(name+"Cap", lid, "Beech")


def build_board():
    m = Model("domino_board", "DominoBoard")
    _materials(m)
    _woodwork(m)
    m.material("Baize", (.018, .143, .098), .81, 0, 340, (.57, .43), .07)
    m.finish(["Baize"], tile_mm=32, pattern="felt")
    deck = plate(0, 0, 5.5, 300, 96, 9, 13, 1.25)
    cloth = plate(0, 0, 9.4, 279, 78, 1.2, 7)
    rim = _ring(287, 86, 9, 9.75, .5, 1.)
    target = _ring(86, 46, 5, 9.6, .8, 1.6)
    m.part("Plinth", deck-rim-cloth, "Beech")
    m.part("Field", cloth-target, "Baize")
    m.part("Outline", target, "Ivory")
    m.part("Marquetry", rim, "Brass")
    m.convex_collider("Deck", deck, "Baize")
    _pads(m, [(-118, 0), (118, 0)], 22, 72)
    values = (1, 2, 4, 5)
    _tile(m, "Near", -90, 18, ("Three", (3,)), ("Near", values))
    _tile(m, "Far", 90, 18, ("Far", values), ("Six", (6,)))
    _window(m, "Near", -89, -44, 10)
    _window(m, "Far", 43, 89, 26)
    smooth_turns(m, "Plinth", "Field", "Marquetry", "NearCap", "FarCap")
    m.frame("Gap", (0, 0, 18))
    m.export(NOTES + [
        "Original 300 x 96 x 60 mm travelling domino puzzle with two captive clues.",
        "Two brass-edged sleeves face -X. Independent flush PMMA number inserts.",
        "Baize is a rigid contact layer on the deck. Flush piping and screw heads share the parent hulls.",
        "Estimated felt density. 1 mm silicone strips treated as rigid pads.",
        ESTIMATES,
    ], REFERENCES + [BEECH, "https://www.nationalsilicone.com/wp-content/uploads/2023/02/81-SIL-SS.pdf#page=1"])


def build_rack():
    m = Model("domino_rack", "DominoRack")
    _woodwork(m)
    m.material("Brass", (.82, .495, .16), .27, 1, 8530)
    plinth = plate(0, 0, 5.5, 70, 176, 9, 8, 1.2)
    rim = _ring(62, 168, 5.5, 9.6, .8, 1.)
    m.part("Plinth", plinth-rim, "Beech")
    m.part("Piping", rim, "Brass")
    m.convex_collider("Plinth", plinth, "Beech")
    _pads(m, [(0, -66), (0, 66)], 54, 16)

    # Mill a V seat into the rail. The back supports the broad face, the
    # shorter front lip supports the bottom edge. Leave both sides open.
    a = radians(65)

    def seat(u, v):
        return u*cos(a) - v*sin(a), 53 + u*sin(a) + v*cos(a)

    x, z = seat(-40, -8)
    profiles = {
        "Lip": [(-29, 10), (x, 10), (x, z), seat(-40, 7), (-27, 19), (-29, 17)],
        "Backrest": [(x, 10), (29, 10), (29, 17), (20, 62), seat(17, -8), (x, z)],
    }
    for name, profile in profiles.items():
        rail = CrossSection([profile]).extrude(158).rotate((90, 0, 0)).translate((0, 79, 0))
        m.part(name, rail, "Beech")
        m.convex_collider(name, rail, "Beech")
    smooth_turns(m, "Plinth", "Piping")
    m.export([
        "Original 176 mm two-tile rack. Stained beech rail, brass piping and two rigid silicone pads.",
        "65 degree V seat for 80 x 40 x 16 mm tiles. No clamps or locking forces.",
        ESTIMATES,
    ], [BEECH, REFERENCES[2]])


def build():
    build_tile()
    build_board()
    build_rack()


if __name__ == "__main__":
    build()
