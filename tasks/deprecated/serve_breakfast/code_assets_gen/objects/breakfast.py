"""Breakfast counter. Dimensions in mm, lettering and product artwork drawn in local coordinates."""

from itertools import product

from .craft import (ABS, BEECH, ESTIMATES, STEEL, disk, footpads, inlay, lathe, rubber,
                    smooth_turns, text_solid, wrap_grain)
from .model import Model, box, face, plate, union

INK = (.018, .033, .040)
TEAL = (.012, .167, .159)
CREAM = (.93, .851, .667)
FLAVOURS = {"Raspberry": (.76, .035, .119), "Blueberry": (.052, .118, .54),
            "Apple": (.195, .453, .035), "Orange": (.97, .236, .009)}


def badge(flavour):
    """White fruit silhouettes used on both the order and the package. Origin at print centre."""
    def circle(x, y, r):
        return disk(x, y, 0, r, 2, 40)

    leaf = plate(0, 0, 0, 9, 4, 2, 1.95).rotate((0, 0, 36)).translate((2.7, 10, 0))
    if flavour == "Orange":
        wheel = circle(0, -2, 9.7)
        spokes = union(box(0, 0, 0, .95, 16.1, 3).rotate((0, 0, k)).translate((0, -2, 0))
                       for k in (0, 45, 90, 135))
        return leaf + (wheel - spokes)
    if flavour == "Apple":
        return leaf + circle(-3.3, -1, 7.9) + circle(3.3, -1, 7.9)
    if flavour == "Raspberry":
        return leaf + union(circle((j-(n-1)/2)*6.7, 4-i*6, 3.1) for i, n in enumerate((3, 2, 1))
                            for j in range(n))
    return union(circle(x, y, 5.6) - circle(x+1, y+2, 1.5) for x, y in ((-6, -4), (6, -4), (0, 6.5)))


def _food(product, flavour, density):
    m = Model(product, "Portion")
    contact = (.58, .44)
    m.material("Flavour", FLAVOURS[flavour], .34, .0, density, contact)
    m.material("Cream", CREAM, .46, .0, density, contact)
    m.material("Lid", (.89, .825, .712), .40, .0, density, contact)
    m.finish(["Flavour", "Cream", "Lid"], tile_mm=52, pattern="moulded")
    return m


def yogurt(flavour):
    name = "berry_yogurt" if flavour == "Raspberry" else "blueberry_yogurt"
    m = _food(name, flavour, 895)
    # A straight wall at the grip. The rolled rim and foil overhang it by 2.5 mm.
    wall = lathe([(0, 0), (23, 0), (25, 1.5), (27, 10), (27, 56), (0, 56)])
    bands = union(disk(0, 0, z, 28, h) for z, h in ((5, 10), (13, 2), (52, 3)))
    inlay(m, "Cup", wall, "Flavour", "Bands", bands, "Cream")
    # A smaller, symmetric hull keeps the bottom ring planar after PhysX cooking.
    # The side and foot meet at the widest tangent of the cup.
    foot = lathe([(0, 0), (23, 0), (25, 1.5), (27, 10), (0, 10)], segments=20)
    m.convex_collider("Foot", foot, "Flavour")
    m.convex_collider("Cup", disk(0, 0, 33, 27, 46, 32), "Flavour")
    foil = lathe([(0, 56), (28.5, 56), (29.5, 56.8), (29.5, 58), (28.6, 59), (0, 59)])
    printarea = disk(0, 0, 59, 26.5, .6)
    seal, cardboard = foil.split(printarea)
    m.part("Rim", cardboard, "Lid")
    letter = text_solid(flavour.upper(), 3.4, 1.).translate((0, -15, -.5))
    mark = (badge(flavour).translate((0, 1, 0)) + letter).translate((0, 0, 59))
    inlay(m, "Foil", seal, "Flavour", "Fruit", mark, "Cream")
    m.convex_collider("Lid", foil, "Lid")
    smooth_turns(m, "Cup", "Bands", "Rim")
    wrap_grain(m, "Cup", 27)
    m.export([ESTIMATES, "Sealed 120 g serving including the cup. The cup and yogurt move together with effective bulk density.",
              "The foil is bonded to the rim. The foot and wall use 20 and 32 sided hulls, respectively."], [ABS])


def juice(flavour):
    m = _food(flavour.lower()+"_juice", flavour, 925)
    body = lathe([(0, 0), (19, 0), (21, 1), (22, 3), (22, 74), (21.5, 77),
                  (19, 80), (14, 83), (14, 89), (0, 89)])
    # The printed sleeve wraps around the body. The fruit emblem faces the central island.
    bands = union(disk(0, 0, z, 24, h) for z, h in ((15, 2.4), (57, 1.5), (61, 4)))
    emblem = badge(flavour).scale((1.24, 1.24, 5)).rotate((90, 0, 0)).translate((0, -21, 35))
    inlay(m, "Bottle", body, "Flavour", "Sleeve", bands + emblem, "Cream")
    m.convex_collider("Bottle", body, "Flavour")
    cap = lathe([(0, 89), (16, 89), (16, 92), (15.2, 92.5), (15.2, 102.5),
                 (14.4, 103), (0, 103)])
    ribs = union(box(15.28, 0, 97.5, .85, 1.45, 8.3).rotate((0, 0, i*10)) for i in range(36))
    cap += ribs
    points = badge(flavour).scale((.83, .83, 1)).translate((0, 0, 103.8))
    inlay(m, "Closure", cap, "Lid", "Symbol", points, "Flavour")
    m.convex_collider("Cap", cap, "Lid")
    smooth_turns(m, "Closure", "Bottle", "Sleeve")
    wrap_grain(m, "Bottle", 22)
    m.export([ESTIMATES, "Sealed juice portion in a 44 mm round bottle. Wall, contents, label and cap form one load.",
              "The screw cap has grip ribs. Its hull omits the shallow valleys between them."], [ABS])


def _counter(folder, name):
    m = Model(folder, name)
    m.material("Beech", (.456, .22, .09), .44, 0, 700, (.56, .41))
    m.material("Enamel", TEAL, .37, .03, 1080, (.49, .38))
    m.material("Cream", CREAM, .42, .0, 1080)
    m.material("Steel", (.61, .63, .65), .36, .88, 7800, (.46, .37))
    rubber(m)
    m.finish(["Enamel"], tile_mm=63, pattern="powder")
    m.finish(["Beech"], tile_mm=181, pattern="wood")
    return m


def board():
    m = _counter("buffet_plinth", "Counter")
    footpads(m, 95, 40)
    wood = plate(0, 0, 12, 248, 120, 20, 18, 2)
    strip = plate(0, 0, 8, 252, 124, 2.6, 20) - plate(0, 0, 8, 246, 118, 3, 17)
    m.part("ServingBoard", wood - strip, "Beech")
    m.part("Edge", wood ^ strip, "Steel")
    m.convex_collider("Top", wood, "Beech")
    smooth_turns(m, "ServingBoard", "Edge")
    m.export([ESTIMATES, "248 x 120 mm beech serving plinth with a flush metal band and four rubber feet."],
             [BEECH, STEEL])


def tray():
    m = _counter("breakfast_tray", "Tray")
    footpads(m, 38, 113)
    base = plate(0, 0, 6, 126, 286, 8, 28, 1.6)
    rings = []
    for label, y in (("Yogurt", 76), ("Juice", -76)):
        rings.append(disk(0, y, 10, 40, .4) - disk(0, y, 10, 36, .6))
        rings.append(text_solid(label.upper(), 6, .4).rotate((0, 0, -90)).translate((-45, y, 9.8)))
        m.frame(label, (0, y, 10))
    inlay(m, "Base", base, "Enamel", "Rings", union(rings), "Cream")
    m.convex_collider("Deck", base, "Enamel")
    outer = plate(0, 0, 14.5, 122, 282, 9, 26, 1)
    inner = plate(0, 0, 14.5, 114, 274, 13, 22)
    edge = outer-inner
    m.part("Rim", edge, "Enamel")
    # Four straight walls and four curved corners keep both pockets open.
    for i, side in enumerate((-1, 1)):
        m.collider("Side"+str(i), (59*side, 0, 14.5), (4, 230, 9), "Enamel")
        m.collider("End"+str(i), (0, 139*side, 14.5), (70, 4, 9), "Enamel")
    for i, (sx, sy) in enumerate(product((-1, 1), repeat=2)):
        corner = edge ^ box(50*sx, 130*sy, 14, 30, 30, 13)
        m.convex_collider("Corner"+str(i), corner, "Enamel")
    smooth_turns(m, "Base", "Rim")
    m.export([ESTIMATES, "Moulded service tray with two 72 mm target circles. The painted rings are flush.",
              "Separate perimeter colliders leave the serving surface open."], [ABS])


def _face(shape, y, z):
    """Map reader-right to world -Y, up to world +Z. Artwork prints on the front (-X)."""
    return shape.rotate((90, 0, -90)).translate((-16, y, z))


def ticket():
    m = _counter("breakfast_ticket", "Menu")
    m.material("Graphite", INK, .46, 0, 460, (.52, .39))
    m.material("Paper", (.96, .924, .838), .66, 0., 1080)
    for name, colour in FLAVOURS.items():
        m.material(name, colour, .49, 0., 1080)
    footpads(m, 60, 100, (28, 20, 3))
    # Raise the order above the serving surface. A seated observer has
    # to look up at the ticket before turning to the two ends of the counter.
    height = 805
    post = height - 115 - 19
    parts = [
        ("Base", plate(0, 0, 9, 162, 246, 12, 18, 2), "Enamel"),
        ("Ballast", plate(0, 0, 17, 126, 190, 4, 14, 1), "Steel"),
        ("Column", plate(0, 0, 19 + post/2, 30, 42, post, 7, 2), "Beech"),
        ("Display", face(0, 0, height, 30, 364, 230, 17, 2), "Graphite"),
    ]
    for name, shape, mat in parts:
        m.part(name, shape, mat)
        m.convex_collider(name, shape, mat)
    smooth_turns(m, "Column", "Base", "Display")
    # Pigments share one flat print layer. Neither geometry nor mass changes with the order.
    screen = face(-15.5, 0, height, 1, 338, 204, 10)
    m.collider("Ticket", (-15.5, 0, height), (1, 338, 204), "Graphite")
    header = _face(text_solid("BREAKFAST", 17, 3).translate((0, 0, -2)), 0, height+76)
    rule = box(-15.5, 0, height+54, 2, 294, 2) + box(-15.5, 0, height-24, 2, 2, 122)
    variants = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("Order")
    for yogurt_name, juice_name in product(("Raspberry", "Blueberry"), ("Apple", "Orange")):
        option = yogurt_name+juice_name
        variants.AddVariant(option)
        variants.SetVariantSelection(option)
        with variants.GetVariantEditContext():
            chalk, blank = screen.split(header + rule)
            for prefix, y, name in (("Yogurt", 81, yogurt_name), ("Juice", -81, juice_name)):
                mark = disk(0, 0, 0, 39, 3) - badge(name).scale((2.15, 2.15, 2))
                icon = _face(mark.translate((0, 0, -.5)), y, height+3)
                text = _face(text_solid(name.upper(), 13, 3).translate((0, 0, -2)), y, height-55)
                paint, blank = blank.split(icon)
                m.part(prefix+"Print", paint, name)
                title = _face(text_solid(prefix.upper(), 10, 3).translate((0, 0, -2)), y, height-81)
                # Put the two names and the interior of the fruit in white for contrast.
                disc = _face(disk(0, 0, -.5, 36, 3), y, height+3)
                word, blank = blank.split(title + text + disc)
                chalk += word
            m.part("Heading", chalk, "Paper")
            m.part("Background", blank, "Enamel")
    m.frame("OrderCentre", (-16, 0, height))
    m.export([ESTIMATES, "High counter sign on a weighted base and a beech column. Printed order centred 805 mm above the counter.",
              "Display housing uses the bulk density of a hollow sign. All four prints share the same substrate."],
             [STEEL, BEECH, ABS])


def build():
    board()
    tray()
    ticket()
    for flavour in ("Raspberry", "Blueberry"):
        yogurt(flavour)
    for flavour in ("Apple", "Orange"):
        juice(flavour)


if __name__ == "__main__":
    build()
