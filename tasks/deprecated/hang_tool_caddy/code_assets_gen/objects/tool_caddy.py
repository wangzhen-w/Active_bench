"""A weighted tool carrier on a passive pivot, an extra battery and a tabletop hanger."""

from manifold3d import CrossSection, FillRule

from .craft import ABS, ESTIMATES, STEEL, disk, rgb
from .dispatch import SILICONE
from .instrument_parts import Assembly
from .model import Model, box, plate, save_product, shaft, union

STOCK = [ABS, STEEL]
NOTES = [
    ESTIMATES,
    "The lower deck encloses one captive pack. Its simplified volume has the same mass "
    "and lever arm as the spare when loaded into an upper pocket.",
    "A light centring spring keeps the loop standing. Viscous damping models the friction "
    "of its pivot. The suspended tray is free to find its angle under gravity.",
]
PIVOT = (0., 0., 88.)
LEVER = 56.25


def battery():
    m = Model("cordless_tool_pack", "Pack")
    m.material("Housing", rgb("353b3d"), .41, 0., 1060, (.49, .35))
    m.material("Trim", rgb("f1b51d"), .35, 0., 1060, (.46, .31))
    m.material("Boot", rgb("222429"), .63, 0., 1180, (.83, .66))
    m.material("Cells", rgb("7b7b7c"), .52, .47, 2570)
    m.material("Terminals", rgb("d7ac5d"), .32, .8, 8440)
    m.finish(["Housing", "Trim", "Boot"], tile_mm=70)
    cells = box(0., 0., 17.5, 43., 26., 23.)
    m.part("Cells", cells, "Cells")
    m.part("Shoe", plate(0., 0., 2.5, 50., 32., 5., 4., 1.2), "Boot")
    m.part("Case", plate(0., 0., 18., 50., 32., 26., 4., 1.)-cells, "Housing")
    m.part("Collar", plate(0., 0., 33., 50., 32., 4., 4., .75), "Trim")
    m.part("Slide", plate(0., 0., 38., 43., 25., 6., 2., 1.), "Housing")
    m.part("Catch", plate(-14., 0., 42., 9., 15., 2., 2., .45), "Trim")
    m.part("Pads", union(plate(12., y, 41.22, 8., 3.2, .44, .6) for y in (-6., 0., 6.)), "Terminals")
    m.collider("Boot", (0., 0., 2.5), (49.8, 31.8, 5.), "Boot")
    m.collider("Case", (0., 0., 20.), (50., 32., 30.), "Housing")
    m.collider("Slide", (0., 0., 38.), (43., 25., 6.), "Housing")
    m.collider("Catch", (-14., 0., 42.), (9., 15., 2.), "Trim")
    m.coating("Ivory", rgb("fff3d2"), .42)
    bolt = CrossSection([[(-2., -8.), (1., -1.), (-4., -1.), (0., 8.), (4., 8.),
                         (1.5, 2.), (6., 2.)]], FillRule.EvenOdd).extrude(.06)
    m.detail("Flash", bolt.rotate((90., 0., -90.)).translate((-25., 0., 17.)), "Ivory")
    m.detail("GripRibs", union(box(-25.22, y, 17., .44, .8, 14.) for y in (-10., -8., 8., 10.)), "Boot")
    m.export([ESTIMATES, "A compact removable power-tool pack. The cells use an estimated bulk density.",
              "The small contact tabs, corner radii and surface ribs are omitted from collision."], STOCK)
    return sum(solid.mass for solid, _, _ in m.parts.values())


def basket(pack_mass):
    m = Model("swing_tool_caddy/Basket", "Basket")
    m.material("Teal", rgb("15706f"), .44, 0., 1060, (.43, .33))
    m.material("Liner", rgb("254349"), .59, 0., 1110, (.61, .47))
    m.material("Brass", rgb("be923d"), .35, .8, 8400)
    m.material("Cells", rgb("555b5e"), .49, .33, 2570)
    m.finish(["Teal", "Liner"], tile_mm=134)
    # The underside, deck and ribs are separate measured solids. Bodies in
    # either pocket bear directly on the deck and its four confining walls.
    m.part("Base", plate(0., 0., 1.5, 78., 160., 3., 3., .9), "Teal")
    m.part("Shelf", plate(0., 0., 28.5, 78., 160., 3., 2.), "Liner")
    m.collider("Floor", (0., 0., 15.), (78., 160., 30.), "Liner")
    for i, sign in enumerate((-1, 1)):
        face = (40.5*sign, 0., 33.)
        size = (3., 160., 66.)
        m.part(f"Side{i}", plate(*face, *size, 1.3, .6), "Teal")
        m.collider(f"Side{i}", face, size, "Teal")
        end = (0., 81.5*sign, 33.)
        size = (84., 3., 66.)
        m.part(f"End{i}", plate(*end, *size, 1.3, .6), "Teal")
        m.collider(f"End{i}", end, size, "Teal")
        divider = (0., 31.*sign, 48.)
        size = (78., 3., 36.)
        m.part(f"Divider{i}", plate(*divider, *size, 1.3, .5), "Teal")
        m.collider(f"Divider{i}", divider, size, "Teal")
        cx = sign*35.
        post = plate(cx, 0., 64., 7., 23., 68., 2., .8) - shaft(cx, 0., 88., 6.2, 9.)
        m.part(f"Cheek{i}", post, "Teal")
        collar = shaft(cx, 0., 88., 6.2, 7.5) - shaft(cx, 0., 88., 4.3, 9.)
        m.part(f"Bushing{i}", collar, "Brass")
        m.collider(f"Cheek{i}", (cx, 0., 64.), (7., 23., 68.), "Teal")
        for j, y in enumerate((-69., -43., 43., 69.)):
            rib = plate(sign*42.8, y, 35., 1.6, 4., 52., .7, .3)
            m.detail(f"Rib{i}_{j}", rib, "Teal")
    m.coating("Sand", rgb("ffe9b8"), .4)
    for i, side in enumerate((-1., 1.)):
        m.detail(f"Rule{i}", box(side*42.04, 0., 59., .08, 154., 2.6), "Sand")
    # The enclosed load cannot be reached or seen from either side.
    height = pack_mass*1.e9/(2570.*65.*34.)
    if height > 23.8:
        raise ValueError("The battery no longer fits below the shelf")
    m.part("Packed", box(0., 0., 0., 65., 34., height), "Cells", group="Load")
    m.frame("Left", (0., LEVER, 30.))
    m.frame("Right", (0., -LEVER, 30.))
    m.export(NOTES, STOCK, {"Left": {"Load": (0., LEVER, 15.)},
                            "Right": {"Load": (0., -LEVER, 15.)}}, variant_set="PackedAt")


def loop():
    m = Model("swing_tool_caddy/Grip", "Grip")
    m.material("Grip", rgb("e77828"), .45, 0., 1100, (.74, .55))
    m.material("Axle", rgb("939d9d"), .28, .89, 7800, (.34, .27))
    m.finish(["Grip", "Axle"], tile_mm=65)
    m.part("Axle", shaft(0., 0., 0., 3.9, 80.), "Axle")
    m.part("Heel", plate(0., 0., 0., 20., 54., 19., 3., 1.5) - shaft(0., 0., 0., 3.95, 24.), "Grip")
    m.collider("Heel", (0., 0., 0.), (20., 54., 19.), "Grip")
    m.collider("Axle", (0., 0., 0.), (7.8, 7.8, 80.), "Axle", angles=(0., 90., 0.))
    for i, y in enumerate((-23., 23.)):
        m.part(f"Side{i}", plate(0., y, 30.75, 19., 8., 42.5, 2.5, 1.), "Grip")
        m.collider(f"Side{i}", (0., y, 30.75), (19., 8., 42.5), "Grip")
    m.part("Bar", plate(0., 0., 61., 22., 54., 18., 3., 1.4), "Grip")
    m.collider("Bar", (0., 0., 61.), (22., 54., 18.), "Grip")
    m.coating("GripTread", rgb("cd5c1a"), .67)
    m.detail("Tread", union(box(0., y, 70.18, 13., 1.3, .36) for y in range(-16, 17, 4)), "GripTread")
    m.frame("Hold", (0., 0., 61.))
    m.frame("HangingFace", (0., 0., 52.))
    m.export(NOTES, STOCK)


def carrier():
    m = Assembly("swing_tool_caddy", "Carrier")
    box_body = m.body("Basket")
    grip = m.body("Grip", PIVOT)
    m.bearing("Swing", box_body, grip, "X", PIVOT, (-29., 29.), angular=True,
              stiffness=.045, damping=.017)
    save_product(m.stage, m.directory, NOTES, STOCK, {"links": ["Basket", "Grip"]})


def stand():
    m = Model("bench_peg_stand", "Stand")
    m.material("Slate", rgb("364855"), .4, .24, 7300, (.45, .34))
    m.material("Steel", rgb("b7bbbd"), .32, .85, 7800, (.49, .34))
    m.material("Boot", rgb("20272b"), .56, 0., 1150, (.87, .69))
    m.material("Pad", rgb("344950"), .72, 0., 1120, (.62, .47), 0., spring=(18000., 120.))
    m.finish(["Slate", "Steel"], tile_mm=157)
    base = (-8., 0., 7.)
    size = (134., 154., 8.)
    m.part("Plinth", plate(*base, *size, 14., 2.), "Slate")
    m.collider("Plinth", base, size, "Slate")
    for i, (x, y) in enumerate(((-54., -58.), (-54., 58.), (42., -58.), (42., 58.))):
        m.part(f"Foot{i}", disk(x, y, 1.5, 8., 3.), "Boot")
        m.collider(f"Foot{i}", (x, y, 1.5), (12., 12., 3.), "Boot")
    # Hollow upright with a solid peg boss. The lip arrests any fore-aft slip.
    shell = plate(0., 0., 107., 32., 65., 192., 4., 1.4)
    hollow = box(0., 0., 107., 27., 60., 185.)
    m.part("Post", shell-hollow, "Slate")
    m.collider("Post", (0., 0., 107.), (32., 65., 192.), "Slate")
    m.part("Boss", plate(-19., 0., 159., 6., 46., 48., 1.8, .55), "Steel")
    m.collider("Boss", (-19., 0., 159.), (6., 46., 48.), "Steel")
    m.part("Peg", plate(-61., 0., 157.5, 78., 19., 11., 2.3, .9), "Steel")
    m.collider("Peg", (-61., 0., 157.5), (78., 19., 11.), "Steel")
    m.part("Rest", plate(-56., 0., 164.5, 68., 19., 3., 1.2, .4), "Pad")
    m.collider("Rest", (-56., 0., 164.5), (68., 19., 3.), "Pad")
    m.part("Stop", plate(-95., 0., 164.5, 10., 19., 3., 1.2, .4), "Steel")
    m.collider("Stop", (-95., 0., 164.5), (10., 19., 3.), "Steel")
    m.part("Lip", plate(-95., 0., 170., 10., 19., 8., 2.3, .9), "Steel")
    m.collider("Lip", (-95., 0., 170.), (10., 19., 8.), "Steel")
    m.frame("Peg", (-69., 0., 166.))
    m.detail("Bolts", union(shaft(-22.5, y, z, 2.8, 1.) for y in (-15., 15.) for z in (143., 175.)), "Slate")
    m.export([ESTIMATES, "A hollow painted upright on a cast base with a solid storage peg.",
              "The silicone strip cushions the loop as it settles. Local compression is approximated "
              "with a damped contact spring at each contact point. Coefficients are estimates.",
              "Contact boxes preserve the ledge and its retaining lip."], [STEEL, SILICONE])


def build():
    mass = battery()
    basket(mass)
    loop()
    carrier()
    stand()


if __name__ == "__main__":
    build()
