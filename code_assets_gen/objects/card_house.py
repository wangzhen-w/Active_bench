"""Five beech building blocks and a laminated elevation of a two-storey house."""

from itertools import product
from math import atan2, degrees

from manifold3d import CrossSection, Manifold

from .craft import BEECH, ESTIMATES, STEEL, disk, inlay, slot_screws, smooth_turns
from .model import Model, box, plate, rounded, union
from .trim import place, ring, surround

WOOD = 700  # kg/m³, solid beech, including the thin stain and painted details
FRICTION = (.52, .37)
BLUE = (.027, .178, .53)
GOLD = (.87, .377, .037)
JADE = (.017, .372, .176)
LILAC = (.457, .174, .63)
WALL_COLOURS = {"Blue": BLUE, "Gold": GOLD, "Jade": JADE, "Lilac": LILAC}
RED = (.59, .059, .036)
IVORY = (.86, .78, .60)
INK = (.027, .043, .066)


def _rect(x, y, w, h, r):
    return rounded(w, h, r).translate((x, y))


def _circle(x, y, r):
    return CrossSection.circle(r, circular_segments=40).translate((x, y))


def _wall_art(name):
    """Front elevation, with the horizontal coordinate increasing to the viewer's right."""
    if name == "Blue":
        trim = _rect(0, 19, 22, 21, 2) + _rect(0, 8.5, 26, 3, 1)
        panes = [_rect(x, y, 7.2, 6.7, .6) for x, y in product((-4.75, 4.75), (14.5, 23.5))]
        return trim, CrossSection.compose(panes)
    if name == "Jade":
        trim = _rect(0, 8.4, 29, 3, 1)
        glass = CrossSection()
        for x in (-6.4, 6.4):
            trim += _rect(x, 16, 11.8, 15, .6) + _circle(x, 23.1, 5.9)
            glass += _rect(x, 16.8, 7.3, 12.6, .4) + _circle(x, 23.1, 3.65)
        return trim, glass
    if name == "Lilac":
        glass = _circle(0, 18.5, 9.8)
        bars = _rect(0, 18.5, 2.2, 23, .4) + _rect(0, 18.5, 23, 2.2, .4)
        return _circle(0, 18.5, 12.4), glass - bars
    assert name == "Gold"
    surround = _rect(0, 13, 21, 21, .5) + _circle(0, 22, 10.5)
    door = _rect(0, 14, 15.5, 18, .5) + _circle(0, 22, 7.75)
    return surround, door - _circle(4.1, 15, 1.55)


def _decorate(m, solid, mat, depth, artwork):
    # The front and back carry the same painted detail. A half turn of a wall
    # therefore gives the very same completed house.
    def stencil(shape):
        front = shape.extrude(.4).rotate((90, 0, -90)).translate((.18-depth/2, 0, 0))
        return front + front.rotate((0, 0, 180))

    trim, wood = solid.split(stencil(artwork[0]))
    m.part("Block", wood, mat)
    inlay(m, "Border", trim, "Ivory", "Detail", stencil(artwork[1]), "Ink")
    # A thin second pass of warm ink picks out the edge of the screen print.
    line = (artwork[0].offset(.49) - artwork[0]).extrude(.055)
    m.detail("Keyline", union(place(line, (sx*depth/2, 0, 0), side)
                               for side, sx in (("-x", -1), ("x", 1))), "Umber")


def _bearing(m, name, z, size, material="Stain"):
    """Keep a separate, planar contact patch inside the bevel at the real face height."""
    m.collider(name, (0, 0, z), size, material, contact_offset_mm=.16)


def _block(folder, name, colour):
    m = Model(folder, name)
    m.material("Stain", colour, .42, 0., WOOD, FRICTION)
    m.material("Ivory", IVORY, .41, 0., WOOD)
    m.material("Ink", INK, .44, 0., WOOD)
    m.coating("Umber", (.142, .051, .022), .54)
    m.finish(["Stain", "Ivory", "Ink", "Umber"], tile_mm=84, pattern="wood")
    return m


def wall(name):
    m = _block(f"house_wall/{name.lower()}", name + "Wall", WALL_COLOURS[name])
    solid = plate(0, 0, 18.5, 36, 36, 37, 3, 1.2)
    _decorate(m, solid, "Stain", 36, _wall_art(name))
    m.detail("PrintedCourses", union(surround(36.08, 36.08, 3.04, .23, w).translate((0, 0, z))
                                     for z, w in ((2.41, .56), (33.7, .45), (34.68, .23))), "Umber")
    # Leave the rounded sides for the fingers. The cut planes at 0.9 and
    # 36.1 mm meet the inset bearing boxes without overlapping them.
    m.convex_collider("Block", solid ^ box(0, 0, 18.5, 40, 40, 35.2), "Stain")
    _bearing(m, "Foot", .45, (32, 32, .9))
    _bearing(m, "Top", 36.55, (32, 32, .9))
    smooth_turns(m, "Block", "Border", "Detail")
    m.export([ESTIMATES, "Rounded beech block, stained and printed on opposite faces. "
              "The parallel grain faces are 36 mm apart."], [BEECH])


def roof():
    m = _block("house_roof", "Roof", RED)
    m.material("Brick", IVORY, .39, 0., WOOD, FRICTION)
    m.material("Pot", INK, .43, 0., WOOD, FRICTION)
    # A bevel along the end faces protects the edges while leaving the gable
    # vertical for the fingers. The flat underside rests across both walls.
    section = CrossSection([[(-54, 0), (54, 0), (0, 35)]]).offset(-1.).offset(1., circular_segments=48)
    rim = section.offset(-.9).extrude(44).translate((0, 0, -22))
    core = section.extrude(42.2).translate((0, 0, -21.1))
    gable = Manifold.batch_hull([rim, core]).rotate((90, 0, -90))
    _decorate(m, gable, "Stain", 44, (_circle(0, 13.8, 7), _circle(0, 13.8, 4.2)))
    m.convex_collider("Block", gable ^ box(0, 0, 20.9, 48, 110, 40), "Stain")
    _bearing(m, "Underside", .45, (42.2, 100, .9))

    # Chimney foot is cut to the pitch. Keep the centreline clear for a pinch
    # between the gable ends. From the -X side the chimney is on the left.
    chimney = plate(0, 28, 23.75, 14, 12, 27.5, 2, .55) - gable
    cap = plate(0, 28, 39, 18, 16, 3, 2, .55)
    for part, solid, mat in (("Chimney", chimney, "Brick"), ("Cap", cap, "Pot")):
        m.part(part, solid, mat)
        m.convex_collider(part, solid, mat)
    # Lay the fine shingle pattern out along the two slopes, clipping it at
    # the glued chimney foot. Keep both gables and the bearing face flat.
    pitch = degrees(atan2(35., 54.))
    rows = []
    for sy in (-1, 1):
        for j in range(7):
            course = 3.6 + 8*j
            seams = [box(0, sy*course, .033, 41, .46, .066)]
            for x in range(-16 + 5*(j % 2), 20, 10):
                seams.append(box(x, sy*(course+3.99), .032, .32, 8, .064))
            rows.append(place(union(seams), (0, 0, 35), (-sy*pitch, 0, 0)))
    m.detail("Shingles", union(rows) - chimney, "Umber")
    m.detail("ChimneyBands", union(surround(14.1, 12.1, 2.05, .32, .43).translate((0, 28, z))
                                   for z in (23.3, 28.7, 34.1)), "Umber")
    smooth_turns(m, "Block", "Border", "Detail", "Chimney", "Cap")
    m.export([ESTIMATES, "Single glued beech roof assembly. Its raised chimney points to local +Y. "
              "The circular decoration is a flush print on each gable end."], [BEECH])


def _drawing(lower, upper, chimney):
    """Diagram printed in plan, with +X up the card and +Y to its reader's left."""
    # Use the same door and window motifs on the pieces and the card. Squeeze
    # the elevation slightly in X to keep the silhouette legible from -X.
    shapes = {}
    white = _circle(0, 11.1, 2.4)
    ink = _circle(0, 11.1, 1.25)
    for name in WALL_COLOURS:
        u = -11.5 if name in (lower, upper) else 11.5
        base = -18.9 if name in ("Blue", "Gold") else -6.15
        shapes[name] = _rect(u, base + 6, 18, 12, .8)
        frame, panes = _wall_art(name)
        white += frame.scale((.5, .324)).translate((u, base))
        ink += panes.scale((.5, .324)).translate((u, base))

    u = -14 if chimney == "Left" else 14
    shapes["Red"] = CrossSection([[(-27, 6.6), (27, 6.6), (0, 18)]])
    white += (_rect(u, 15.3, 6, 7.3, .4) - shapes["Red"]) + _rect(u, 19.1, 8, 2, .45)
    shapes["White"] = white
    shapes["Ink"] = ink
    return shapes


def _card(m):
    pigments = {**WALL_COLOURS, "Red": RED, "White": IVORY,
                "Ink": (.009, .014, .022), "Card": (.026, .032, .043)}
    m.material("Laminate", (.5, .48, .4), .12, 0., 1250, (.43, .32))
    for name, rgb in pigments.items():
        m.material(name, rgb, .12, 0., 1250)
    m.gloss(["Laminate", *pigments])
    m.part("SealedEdge", plate(50, 0, 74.5, 48, 94, .4, 3.5, .12), "Laminate")
    # A native box keeps the thin laminate solid over the entire print.
    m.collider("Card", (50, 0, 74.65), (46, 92, .7), "Laminate")

    # All pigments are perfectly flush. The card stays solid, with one uniform
    # optical finish and one collision shape for all eight printed elevations.
    surface = plate(50, 0, 74.85, 46, 92, .3, 2.5)
    variants = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("Design")
    for lower, upper, chimney in product(("Blue", "Gold"), ("Jade", "Lilac"), ("Left", "Right")):
        name = lower + upper + chimney
        variants.AddVariant(name)
        variants.SetVariantSelection(name)
        with variants.GetVariantEditContext():
            blank = surface
            for part, shape in reversed(_drawing(lower, upper, chimney).items()):
                stencil = shape.extrude(.5).rotate((0, 0, -90)).translate((50, 0, 74.6))
                colour, blank = blank.split(stencil)
                m.part(part + "Print", colour, part)
            m.part("CardFace", blank, "Card")
    m.frame("Card", (50, 0, 75))


def board():
    m = Model("house_board", "HouseBoard")
    m.material("WalnutStain", (.235, .098, .046), .49, 0., WOOD, FRICTION)
    m.material("Beech", (.56, .30, .137), .47, 0., WOOD, FRICTION)
    m.material("Paint", (.87, .83, .73), .46, 0., WOOD)
    m.material("Rubber", (.019, .016, .015), .74, 0., 1120, (.92, .72))
    m.material("Steel", (.49, .50, .52), .34, .94, 7850)
    m.coating("Brass", (.69, .402, .135), .36, .88)
    m.coating("Veneer", (.402, .217, .086), .51)
    m.finish(["WalnutStain", "Beech", "Veneer"], tile_mm=188, pattern="wood")
    m.finish(["Steel", "Brass"], tile_mm=50, pattern="brushed")
    feet = []
    for i, (x, y) in enumerate(product((-86, 86), (-79, 79))):
        pad = plate(x, y, 1, 20, 18, 2, 4, .3)
        feet.append(pad)
        m.convex_collider(f"Foot{i}", pad, "Rubber")
    m.part("Feet", union(feet), "Rubber")
    deck = plate(0, 0, 6, 204, 188, 8, 9, 1.2)
    markings = []
    for side, y in (("Left", 23), ("Right", -23)):
        boundary = plate(-50, y, 10, 42, 42, .35, 6)
        markings.append(boundary - plate(-50, y, 10, 38, 38, 1, 4))
        m.frame(side, (-50, y, 10))
        m.frame("Upper" + side, (-50, y, 47))
    inlay(m, "Deck", deck, "WalnutStain", "Footprints", union(markings), "Paint")
    m.detail("Laminations", union(surround(204.13, 188.13, 9.065, .62, .82).translate((0, 0, z))
                                 for z in (3.78, 6.54)), "Veneer")
    m.detail("Stringing", surround(195.6, 179.6, 6.2, .75, .07).translate((0, 0, 10)), "Beech")
    m.convex_collider("Deck", deck ^ box(0, 0, 4.5, 210, 200, 9), "WalnutStain")
    _bearing(m, "Floor", 9.5, (196, 180, 1), "WalnutStain")
    m.frame("Gable", (-50, 0, 84))

    # Real supports keep the card horizontal and clear of the building area.
    for i, y in enumerate((-57, 57)):
        leg = plate(50, y, 37.5, 36, 16, 55, 3, .5)
        m.part(f"Leg{i}", leg, "Beech")
        m.detail(f"Dowel{i}", union(place(disk(0, 0, .05, 3.06, .1), (32, y, z), "-x")
                                    for z in (19, 56)), "WalnutStain")
        m.detail(f"Collar{i}", union(place(ring(2.53, .41, .06), (32-.1, y, z), "-x")
                                     for z in (19, 56)), "Brass")
        m.convex_collider(f"Leg{i}", leg, "Beech")
    top = plate(50, 0, 69.65, 62, 144, 9.3, 7, 1)
    holes, heads = slot_screws(product((39, 61), (-57, 57), (74.3,)))
    m.part("CardStand", top - holes, "Beech")
    m.detail("StandEdge", surround(62.11, 144.11, 7.055, .42, 1.36).translate((50, 0, 66.9)), "WalnutStain")
    m.detail("CardBorder", surround(52.22, 98.22, 5.61, 2.3, .30).translate((50, 0, 74.3)), "WalnutStain")
    m.detail("Liner", surround(51.28, 97.28, 5.14, .52, .09).translate((50, 0, 74.60)), "Brass")
    m.part("Screws", heads, "Steel")
    m.convex_collider("CardStand", top, "Beech")
    _card(m)
    smooth_turns(m, "Feet", "Deck", "Footprints", "CardStand", "Leg0", "Leg1")
    m.export([ESTIMATES, "Beech puzzle board with non-slip feet and flush outlines on its flat deck. "
              "The raised laminated plastic card is estimated at 1250 kg/m³. Each design displaces "
              "equal-density print, preserving geometry, mass and contact across variants."], [BEECH, STEEL])


def build():
    board()
    for name in WALL_COLOURS:
        wall(name)
    roof()


if __name__ == "__main__":
    build()
