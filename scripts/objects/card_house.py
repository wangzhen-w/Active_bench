"""A wooden construction puzzle with a laminated sample drawing and three loose pieces."""

from itertools import product

from manifold3d import CrossSection, Manifold

from .craft import BEECH, ESTIMATES, STEEL, inlay, slot_screws, smooth_turns
from .model import Model, box, plate, rounded, union

WOOD = 700  # kg/m³, solid beech, including the thin stain and painted details
FRICTION = (.52, .37)
BLUE = (.027, .178, .53)
GOLD = (.87, .377, .037)
RED = (.59, .059, .036)
IVORY = (.86, .78, .60)
INK = (.027, .043, .066)


def _rect(x, y, w, h, r):
    return rounded(w, h, r).translate((x, y))


def _circle(x, y, r):
    return CrossSection.circle(r, circular_segments=40).translate((x, y))


def _wall_art(blue):
    """Front elevation, with the horizontal coordinate increasing to the viewer's right."""
    if blue:
        trim = _rect(0, 19, 22, 21, 2) + _rect(0, 8.5, 26, 3, 1)
        panes = [_rect(x, y, 7.2, 6.7, .6) for x, y in product((-4.75, 4.75), (14.5, 23.5))]
        return trim, CrossSection.compose(panes)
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
    # The shallow paint lines do not change finger contact or mass distribution.
    m.convex_collider("Block", solid, mat)


def _block(folder, name, colour):
    m = Model(folder, name)
    m.material("Stain", colour, .42, 0., WOOD, FRICTION)
    m.material("Ivory", IVORY, .41, 0., WOOD)
    m.material("Ink", INK, .44, 0., WOOD)
    m.finish(["Stain"], tile_mm=72, pattern="wood")
    return m


def wall(blue):
    m = (_block("house_blue_wall", "BlueWall", BLUE) if blue
         else _block("house_gold_wall", "GoldWall", GOLD))
    solid = plate(0, 0, 18.5, 36, 36, 37, 3, 1.2)
    _decorate(m, solid, "Stain", 36, _wall_art(blue))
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

    # Chimney foot is cut to the pitch. Keep the centreline clear for a pinch
    # between the gable ends. From the -X side the chimney is on the left.
    chimney = plate(0, 28, 23.75, 14, 12, 27.5, 2, .55) - gable
    cap = plate(0, 28, 39, 18, 16, 3, 2, .55)
    for part, solid, mat in (("Chimney", chimney, "Brick"), ("Cap", cap, "Pot")):
        m.part(part, solid, mat)
        m.convex_collider(part, solid, mat)
    smooth_turns(m, "Block", "Border", "Detail", "Chimney", "Cap")
    m.export([ESTIMATES, "Single glued beech roof assembly. Its raised chimney points to local +Y. "
              "The circular decoration is a flush print on each gable end."], [BEECH])


def _drawing(left, chimney):
    """Diagram printed in plan, with +X up the card and +Y to its reader's left."""
    # Use the same door and window motifs on the pieces and the card. Squeeze
    # the elevation slightly in X to keep the silhouette legible from -X.
    shapes = {}
    white = _circle(0, 5.8, 2.3)
    ink = _circle(0, 5.8, 1.15)
    for name, u in (("Blue", -10.6 if left == "Blue" else 10.6),
                    ("Gold", 10.6 if left == "Blue" else -10.6)):
        shapes[name] = _rect(u, -6.8, 19.4, 13.4, .8)
        frame, panes = _wall_art(name == "Blue")
        white += frame.scale((.52, .35)).translate((u, -13.35))
        ink += panes.scale((.52, .35)).translate((u, -13.35))

    u = -14 if chimney == "Left" else 14
    shapes["Red"] = CrossSection([[(-25, .85), (25, .85), (0, 14)]])
    white += (_rect(u, 8.7, 6.1, 8.1, .4) - shapes["Red"]) + _rect(u, 13.1, 8.4, 2, .45)
    shapes["White"] = white
    shapes["Ink"] = ink
    return shapes


def _card(m):
    pigments = {"Blue": BLUE, "Gold": GOLD, "Red": RED, "White": IVORY,
                "Ink": (.009, .014, .022), "Card": (.026, .032, .043)}
    m.material("Laminate", (.5, .48, .4), .12, 0., 1250, (.43, .32))
    for name, rgb in pigments.items():
        m.material(name, rgb, .12, 0., 1250)
    m.gloss(["Laminate", *pigments])
    m.part("SealedEdge", plate(50, 0, 74.5, 48, 94, .4, 3.5, .12), "Laminate")
    m.convex_collider("Card", plate(50, 0, 74.65, 48, 94, .7, 3.5), "Laminate")

    # All pigments are perfectly flush. The card stays solid, with one uniform
    # optical finish and one collision shape for all four printed elevations.
    surface = plate(50, 0, 74.85, 46, 92, .3, 2.5)
    variants = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("Design")
    for left, chimney in product(("Blue", "Gold"), ("Left", "Right")):
        name = left + chimney
        variants.AddVariant(name)
        variants.SetVariantSelection(name)
        with variants.GetVariantEditContext():
            blank = surface
            for part, shape in reversed(_drawing(left, chimney).items()):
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
    m.finish(["WalnutStain", "Beech"], tile_mm=156, pattern="wood")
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
    inlay(m, "Deck", deck, "WalnutStain", "Footprints", union(markings), "Paint")
    m.convex_collider("Deck", deck, "WalnutStain")
    m.frame("Gable", (-50, 0, 47))

    # Real supports keep the card horizontal and clear of the building area.
    for i, y in enumerate((-57, 57)):
        leg = plate(50, y, 37.5, 36, 16, 55, 3, .5)
        m.part(f"Leg{i}", leg, "Beech")
        m.convex_collider(f"Leg{i}", leg, "Beech")
    top = plate(50, 0, 69.65, 62, 144, 9.3, 7, 1)
    holes, heads = slot_screws(product((39, 61), (-57, 57), (74.3,)))
    m.part("CardStand", top - holes, "Beech")
    m.part("Screws", heads, "Steel")
    m.convex_collider("CardStand", top, "Beech")
    _card(m)
    smooth_turns(m, "Feet", "Deck", "Footprints", "CardStand", "Leg0", "Leg1")
    m.export([ESTIMATES, "Beech puzzle board with non-slip feet and flush outlines on its flat deck. "
              "The raised laminated plastic card is estimated at 1250 kg/m³. Each design displaces "
              "equal-density print, preserving geometry, mass and contact across variants."], [BEECH, STEEL])


def build():
    board()
    wall(True)
    wall(False)
    roof()


if __name__ == "__main__":
    build()
