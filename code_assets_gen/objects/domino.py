"""Build an oversized inlaid domino and a two-window tabletop puzzle board."""

from manifold3d import Manifold

from .craft import smooth_turns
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


def _window(m, name, side):
    # The two hoods open outwards along the row. Looking in from one end
    # reveals its number while the opposite back panel blocks the other.
    roof = 66
    z, h = (10+roof)/2, roof-10
    m.part(name+"RearWall", plate(47*side, 0, z, 4, 64, h, .7), "Ivory")
    m.collider(name+"RearWall", (47*side, 0, z), (4, 64, h), "Ivory")
    for key, y in (("Inner", -34), ("Outer", 34)):
        m.part(name+key, plate(66*side, y, z, 42, 4, h, .7), "Ivory")
        m.collider(name+key, (66*side, y, z), (42, 4, h), "Ivory")

    x = 65.5*side
    lid = plate(x, 0, roof+2.5, 45, 74, 5, 2.6, .55)
    ring = _ring(40, 69, 2, roof+4.75, .5, .68).translate((x, 0, 0))
    # Brass chevrons on the lids point to the two viewing slots.
    arrow = union(box(0, 0, roof+4.75, 3, 12, .5).rotate((0, 0, s*side*34))
                  .translate((x+5*side, s*4.6, 0)) for s in (-1, 1))
    screws = union(_disc(51*side, s*28, roof+4.4, 1.7, 1.2) for s in (-1, 1))
    slots = union(box(0, 0, roof+4.9, 2.9, .46, .2).rotate((0, 0, s*33))
                  .translate((51*side, s*28, 0)) for s in (-1, 1))
    m.part(name+"Lid", lid-ring-arrow-screws, "Mulberry")
    m.part(name+"Trim", ring+arrow+(screws-slots), "Brass")
    m.convex_collider(name+"Lid", lid, "Mulberry")


def build_board():
    m = Model("domino_board", "DominoBoard")
    _materials(m)
    m.material("Rubber", (.012, .013, .014), .74, 0, 1150, (.83, .66), .08)
    base = plate(0, 0, 5.5, 292, 82, 9, 11, 1.25)
    rim = _ring(283, 73, 7, 9.75, .5, .8)
    target = _ring(86, 46, 5, 9.75, .5, 1.4)
    m.part("Plinth", base-rim-target, "Mulberry")
    m.part("Marquetry", rim+target, "Brass")
    m.convex_collider("Plinth", base, "Mulberry")
    for i, x in enumerate((-118, 118)):
        foot = plate(x, 0, .5, 22, 62, 1, 3)
        m.part(f"Pad{i}", foot, "Rubber")
        m.convex_collider(f"Pad{i}", foot, "Rubber")

    values = (1, 2, 4, 5)
    _tile(m, "Near", -90, 18, ("Three", (3,)), ("Near", values))
    _tile(m, "Far", 90, 18, ("Far", values), ("Six", (6,)))
    _window(m, "Near", -1)
    _window(m, "Far", 1)
    smooth_turns(m, "Plinth", "NearLid", "FarLid", "Marquetry")
    m.frame("Gap", (0, 0, 18))
    m.export(NOTES + [
        "Original 292 x 82 x 71 mm tabletop puzzle. Fixed end tiles and shrouds bonded to a free base.",
        "Near (-X) opens towards -X, Far (+X) towards +X. Independent flush PMMA number inserts.",
        "88 mm clear span. Convex deck, lids, end tiles and pads. Flat wall contacts omit edge radii.",
        "1 mm silicone strips modelled as rigid 50 Shore A pads with estimated dry contact properties.",
    ], REFERENCES + ["https://www.nationalsilicone.com/wp-content/uploads/2023/02/81-SIL-SS.pdf#page=1"])


def build():
    build_tile()
    build_board()


if __name__ == "__main__":
    build()
