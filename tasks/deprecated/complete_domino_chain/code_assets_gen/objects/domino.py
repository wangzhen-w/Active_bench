"""Build a wooden travelling puzzle, two tilted tile racks and inlaid dominoes."""

from math import cos, radians, sin, tan

from manifold3d import CrossSection, Manifold

from .craft import BEECH, ESTIMATES, slot_screws, smooth_turns
from .model import Model, box, plate, union
from .trim import place, screws, surround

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
    # Match the stock and the texture origin across the flush pip inserts.
    m.finish(["Ivory", "Mulberry", "Ebony"], tile_mm=67., pattern="acrylic", seed=917)
    m.finish(["Brass"], tile_mm=61., pattern="brushed", seed=429)


def _disc(x, y, z, r, h):
    return Manifold.cylinder(h, r, circular_segments=48, center=True).translate((x, y, z))


def _ring(w, d, r, z, thickness, width):
    return (plate(0, 0, z, w, d, thickness, r)
            - plate(0, 0, z, w-2*width, d-2*width, thickness+1, r-width))


def _inlay(m, name, x, y, z, values):
    panel = plate(x, y, z-.5, 32, 33, 1, 2)

    def insert(value):
        dots = union(_disc(x+9.6*a, y+9.8*b, z-.5, 4.32, 1) for a, b in DOTS[value])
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


def _loose_tile_contact():
    # Keep the long grip faces and the short faces resting on the rack planar.
    # The visible corner has eight facets per quadrant. Sample the same
    # offsets on its inset faces so the contact stays inside the rounded edge.
    half_step = radians(90 / 16)
    points = []
    for height, inset in ((-8, .55), (-7.45, 0), (7.2, 0), (8, .8)):
        cut = inset*tan(half_step / 2)
        radius = (3.5*cos(half_step) - inset) / cos(half_step)
        diagonal = radius*cos(radians(45))
        for sx in (-1, 1):
            for sy in (-1, 1):
                points.append((sx*(36.5-cut), sy*(20-inset), height))
                points.append((sx*(40-inset), sy*(16.5-cut), height))
                points.append((sx*(36.5+diagonal), sy*(16.5+diagonal), height))
    return Manifold.hull_points(points)


def _tile(m, prefix, y, z, first, second):
    m.part(prefix+"Back", plate(0, y, z-6.5, 80, 40, 3, 3.5, .55), "Mulberry")
    m.part(prefix+"Band", plate(0, y, z-4.75, 79.9, 39.9, .5, 3.45), "Brass")
    cap = plate(0, y, z+1.75, 80, 40, 12.5, 3.5, .8)
    pin_cut = _disc(0, y, z+8, 2.25, 3.2)
    # Leave a narrow ivory border around the brass centre pin so the
    # divider never cuts through its circular pocket.
    def divider(height, thickness):
        return union(plate(0, y+dy, z+height, 1.4, 15, thickness, .65) for dy in (-10.5, 10.5))

    # Extend the cutter above the top face to avoid a coplanar skin.
    line_cut = divider(8, 1.6)
    m.part(prefix+"Pin", _disc(0, y, z+7.2, 2.25, 1.6), "Brass")
    m.part(prefix+"Divider", divider(7.6, .8), "Ebony")
    near = _inlay(m, first[0], -20, y, z+8, first[1])
    far = _inlay(m, second[0], 20, y, z+8, second[1])
    m.part(prefix+"Body", cap-pin_cut-line_cut-near-far, "Ivory")
    smooth_turns(m, prefix+"Body", prefix+"Back", prefix+"Band", prefix+"Pin")
    if prefix:
        m.convex_collider(prefix+"Tile", plate(0, y, z, 80, 40, 16, 3.5, .8), "Ivory")
    else:
        # Cook in local centimetres so the 0.55 mm bevel survives mesh simplification.
        # The rigid-body transform and every contact distance stay in metres.
        m.convex_collider("Tile", _loose_tile_contact(), "Ivory", cook_scale=100.)


def build_tile():
    m = Model("domino_tile", "DominoTile")
    _materials(m)
    _tile(m, "", 0, 0, ("First", tuple(DOTS)), ("Second", tuple(DOTS)))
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


def _window(m, name, y, start, end, sill):
    # The openings face the player (-X). The left window covers the near
    # half of its tile and the right window covers the far half of its tile.
    x = (start + end) / 2
    length = end - start
    roof = 55
    # Cantilever the first 16 mm of the cap. Its side posts otherwise hide
    # a corner pip from a player looking into both openings at once.
    overhang = 16
    for sign, edge in ((-1, "Right"), (1, "Left")):
        leg = plate(x+overhang/2, y+34*sign, 32.5, length-overhang, 5, 45, 1.4)
        m.part(name+edge, leg, "Beech")
        m.convex_collider(name+edge, leg, "Beech")
        # Riveted brass shoes join the sleeve to the board outside the opening.
        style = "y" if sign > 0 else "-y"
        bottom = (x+overhang/2, y+36.5*sign, 15.6)
        m.detail(name+edge+"Ferrule", place(plate(0, 0, .18, length-overhang-4, 7., .36, 1.2),
                                          bottom, style), "Brass")
        screws(m, name+edge+"Rivets", [(bottom[0]+dx, y+36.86*sign, bottom[2]) for dx in (-9, 9)],
               "Brass", "Mulberry", side=style, radius=1.24)
        m.detail(name+edge+"Cuff", surround(length-overhang+.16, 5.16, 1.48, .21, 1.68)
                 .translate((bottom[0], y+34*sign, 51.95)), "Brass")
    # A low stop retains the tile while letting room light into the sleeve.
    back = plate(end-2, y, (sill+31)/2, 4, 63, 31-sill, .7)
    m.part(name+"BackPanel", back, "Beech")
    m.convex_collider(name+"BackPanel", back, "Beech")

    # A rounded cap, with a brass lip around the viewing opening. Screws
    # seat in recesses in the wood, leaving the entire centre slot free.
    lid = plate(x, y, roof+2.5, length, 76, 5, 4.5, .8)
    holes, heads = slot_screws([(xx, y+yy, roof+5) for xx in (start+overhang+6, end-6) for yy in (-34, 34)])
    lip = box(start+1.8, y, roof+2.5, 1.6, 80, 8) ^ lid
    m.part(name+"Cap", lid-lip-holes, "Beech")
    m.part(name+"Trim", lip+heads, "Brass")
    m.detail(name+"Bullnose", place(surround(68., 3.38, 1.47, .44), (start, y, 57.5), "-x"), "Brass")
    m.convex_collider(name+"Cap", lid, "Beech")


def build_board():
    m = Model("domino_board", "DominoBoard")
    _materials(m)
    _woodwork(m)
    m.material("Baize", (.018, .143, .098), .81, 0, 340, (.57, .43), .07)
    m.finish(["Baize"], tile_mm=32, pattern="felt")
    deck = plate(0, 0, 5.5, 118, 272, 9, 13, 1.25)
    cloth = plate(0, 0, 9.4, 100, 254, 1.2, 7)
    rim = _ring(108, 262, 9, 9.75, .5, 1.)
    target = _ring(86, 46, 5, 9.6, .8, 1.6)
    m.part("Plinth", deck-rim-cloth, "Beech")
    # A short rule links each hidden half to the matching row in the middle.
    guides = union(plate(x, y, 9.6, 1.8, 35, .8, .8) for x, y in ((-20, 43), (20, -43)))
    m.part("Field", cloth-target-guides, "Baize")
    m.part("Guides", guides, "Ivory")
    m.part("Outline", target, "Ivory")
    m.part("Marquetry", rim, "Brass")
    # A single flat contact patch under the gap keeps the landing face planar
    # at the full 10 mm height. Retain the rounded edge around the cloth.
    m.convex_collider("Deck", deck ^ box(0, 0, 4.9, 120, 274, 7.8), "Beech")
    m.collider("Field", (0, 0, 9.4), (94, 244, 1.2), "Baize", contact_offset_mm=.16)
    for i, sign in enumerate((-1, 1)):
        m.convex_collider(f"Side{i}", deck ^ box(sign*53, 0, 9.4, 12, 272, 1.2), "Beech")
        m.convex_collider(f"End{i}", deck ^ box(0, sign*129, 9.4, 94, 14, 1.2), "Beech")
    _pads(m, [(0, -111), (0, 111)], 92, 20)
    values = tuple(DOTS)
    _tile(m, "Near", 84, 18, ("Near", values), ("LeftOuter", values))
    _tile(m, "Far", -84, 18, ("RightOuter", values), ("Far", values))
    _window(m, "Near", 84, -46, 4, 26)
    _window(m, "Far", -84, -6, 46, 10)
    smooth_turns(m, "Plinth", "Field", "Marquetry", "NearCap", "FarCap")
    m.frame("Gap", (0, 0, 18))
    m.export(NOTES + [
        "Original 118 x 272 x 60 mm domino puzzle. Three parallel tiles in one left-to-right row.",
        "Two brass-edged sleeves face -X. Independent flush PMMA number inserts.",
        "Baize is a rigid contact layer on the deck. Flush piping and screw heads share the parent hulls.",
        "Estimated felt density. 1 mm silicone strips treated as rigid pads.",
        ESTIMATES,
    ], REFERENCES + [BEECH, "https://www.nationalsilicone.com/wp-content/uploads/2023/02/81-SIL-SS.pdf#page=1"])


def build_rack():
    m = Model("domino_rack", "DominoRack")
    _woodwork(m)
    m.material("Brass", (.82, .495, .16), .27, 1, 8530)
    m.finish(["Brass"], tile_mm=61., pattern="brushed", seed=429)
    plinth = plate(0, 0, 5.5, 70, 236, 9, 8, 1.2)
    rim = _ring(62, 228, 5.5, 9.6, .8, 1.)
    m.part("Plinth", plinth-rim, "Beech")
    m.part("Piping", rim, "Brass")
    m.convex_collider("Plinth", plinth, "Beech")
    _pads(m, [(0, -96), (0, 96)], 54, 16)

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
        rail = CrossSection([profile]).extrude(218).rotate((90, 0, 0)).translate((0, 109, 0))
        m.part(name, rail, "Beech")
        m.convex_collider(name, rail, "Beech")
    m.detail("LipInlay", place(surround(211, 4.81, 2.36, .69), (-29, 0, 13.46), "-x"), "Brass")
    screws(m, "Pins", [(-29, y, 13.46) for y in (-99, 99)], "Brass", "Rubber", side="-x", radius=1.46)
    for sy, side in ((-1, "-y"), (1, "y")):
        screws(m, "EndPins"+("R" if sy < 0 else "L"), [(x, sy*109, z) for x, z in ((12, 20), (18, 49))],
               "Brass", "Rubber", side=side)
    smooth_turns(m, "Plinth", "Piping")
    m.export([
        "Original 236 mm three-tile rack. Stained beech rail, brass piping and two rigid silicone pads.",
        "65 degree V seat for 80 x 40 x 16 mm tiles. No clamps or locking forces.",
        ESTIMATES,
    ], [BEECH, REFERENCES[2]])


def build():
    build_tile()
    build_board()
    build_rack()


if __name__ == "__main__":
    build()
