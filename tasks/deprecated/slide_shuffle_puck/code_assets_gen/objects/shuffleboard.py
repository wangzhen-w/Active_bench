"""Two painted lanes, two identical weights and one variable sliding surface."""

from pxr import Usd, UsdShade

from .craft import ESTIMATES, STEEL, disk, lathe, rgb, smooth_turns
from .model import Model, box, plate, union

BOARD_NOTES = [
    ESTIMATES,
    "Both lanes share one flat contact surface. The speed variants approximate changing "
    "amounts of shuffleboard powder with different sliding coefficients on the same board.",
    "Paint lies under the clear finish. The line, guide ticks and rings do not interrupt the playing surface.",
]
SPEEDS = (.049, .081, .119, .163, .212, .270)


def weight(colour, code):
    m = Model("shuffle_puck/"+colour, "Puck")
    m.material("Steel", rgb("b2b9be"), .25, .93, 7800, (.40, .32), .035)
    m.material("Cap", rgb(code), .32, 0., 1040, (.38, .30), .025)
    m.material("Sole", rgb("d6dacd"), .51, 0., 2120, (.046, .035), .01)
    m.finish(["Steel", "Cap", "Sole"], tile_mm=48)
    m.gloss(["Cap"], roughness=.2)
    bottom = lathe([(0., 0.), (16., 0.), (17.5, .7), (17.5, 2.), (0., 2.)])
    rim = lathe([(0., 2.), (18.5, 2.), (20., 3.5), (20., 9.), (19.3, 10.), (0., 10.)])
    cap = lathe([(0., 10.), (19.3, 10.), (20., 11.), (20., 17.), (19., 19.),
                 (16., 20.), (14.5, 20.), (13.5, 19.), (0., 19.)])
    for name, shape, material in (("Runner", bottom, "Sole"), ("Weight", rim, "Steel"), ("Grip", cap, "Cap")):
        m.part(name, shape, material)
    # Keep the underside planar during convex cooking, with a flat facet
    # between the two closed fingertips at the start of each stroke.
    for name, z, radius, height, material in (("Runner", 1., 16., 2., "Sole"),
                                              ("Weight", 6., 20., 8., "Steel"),
                                              ("Grip", 15., 20., 10., "Cap")):
        cylinder = disk(0., 0., z, radius, height, segments=32).rotate((0., 0., 5.625))
        m.convex_collider(name, cylinder, material)
    smooth_turns(m, "Runner", "Weight", "Grip")
    m.coating("Ink", rgb("fff3d7"), .34)
    print_ring = disk(0., 0., 19.02, 10., .04) - disk(0., 0., 19., 8.7, .1)
    m.detail("Ring", print_ring + disk(0., 0., 19.02, 2.4, .04), "Ink")
    m.export([ESTIMATES, "A solid steel middle, moulded plastic grip and low-friction polymer sole.",
              "Convex contact discs preserve the flat sole and omit small bevels and cap recesses."], [STEEL])


def markings(m):
    for name, code in [("Scarlet", "bb3630"), ("Blue", "1769a2"), ("White", "fff3d4"), ("Ink", "253348")]:
        m.coating(name, rgb(code), .41)

    def circle(r):
        return disk(128., -57., 18.02, r, .04, segments=128)

    for i, (a, b, name) in enumerate(((51.5, 42., "Blue"), (42., 30., "White"),
                                      (30., 7., "Scarlet"), (7., 0., "White"))):
        ring = circle(a)
        if b:
            ring -= disk(128., -57., 18., b, .2, segments=128)
        m.detail(f"Band{i}", ring, name)
    for y, colour in ((-57., "Scarlet"), (57., "Blue")):
        m.detail(colour+"Start", disk(-206., y, 18.02, 23., .04) - disk(-206., y, 18., 21., .2), colour)
        arrows = []
        for sign in (-1, 1):
            arrows.append(box(0., 0., 0., 10., 2.4, .04).rotate((0., 0., sign*37.)).translate(
                (-152., y-sign*3.4, 18.02)))
        m.detail(colour+"Arrow", union(arrows), colour)
        m.detail(colour+"Line", box(-74., y, 18.02, 4., 108., .04), "Ink")
    m.detail("Median", box(-3., 0., 18.02, 492., 1.7, .04), "Ink")
    ticks = []
    for i in range(1, 16):
        width = 5. if i % 5 else 12.
        x = -74. + 20.*i
        for y in (8.+width/2., 106.-width/2.):
            ticks.append(box(x, y, 18.02, 1.8, width, .04))
    m.detail("Scale", union(ticks), "Blue")


def board():
    m = Model("lane_shuffleboard", "Board")
    m.material("Maple", rgb("e3be84"), .41, 0., 650, (.24, .18))
    m.material("Edges", rgb("26364c"), .42, 0., 650, (.5, .39))
    m.material("Rubber", rgb("242b35"), .63, 0., 1150, (.93, .72))
    m.finish(["Maple", "Edges"], pattern="wood", tile_mm=305)
    m.gloss(["Maple"], roughness=.27)
    m.part("Field", plate(0., 0., 10.5, 524., 250., 15., 7., 1.5), "Maple")
    m.collider("Field", (0., 0., 10.5), (524., 250., 15.), "Maple")
    for name, center, size in (
        ("LeftRail", (0., 119., 24.), (514., 12., 12.)),
        ("RightRail", (0., -119., 24.), (514., 12., 12.)),
        ("Stop", (255., 0., 26.), (12., 226., 16.)),
    ):
        m.part(name, plate(*center, *size, 3., 1.), "Edges")
        m.collider(name, center, size, "Edges")
    for i, (x, y) in enumerate(((-231., 98.), (-231., -98.), (231., 98.), (231., -98.))):
        name = f"Foot{i}"
        m.part(name, plate(x, y, 1.5, 26., 15., 3., 3., .3), "Rubber")
        m.collider(name, (x, y, 1.5), (26., 15., 3.), "Rubber")
    markings(m)
    m.frame("Line", (-74., 0., 18.))
    m.frame("Button", (128., -57., 18.))
    for i, friction in enumerate(SPEEDS):
        m.material(f"Powder{i}", rgb("e3be84"), .41, 0., 650, (1.25*friction, friction), .01)
    m.export(BOARD_NOTES, [])
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    speed = stage.GetDefaultPrim().GetVariantSets().AddVariantSet("RunningSurface")
    # Override the contact material through the assembly. The visible lacquer,
    # substrate, dimensions, lighting and running heights are common to all speeds.
    field = UsdShade.MaterialBindingAPI(stage.GetPrimAtPath("/Board/Collision/Field"))
    for i in range(len(SPEEDS)):
        key = f"Powder{i}"
        speed.AddVariant(key)
        speed.SetVariantSelection(key)
        with speed.GetVariantEditContext():
            field.Bind(UsdShade.Material(stage.GetPrimAtPath("/Board/Looks/"+key)), materialPurpose="physics")
    speed.SetVariantSelection("Powder2")
    stage.GetRootLayer().Save()


def build():
    board()
    weight("red", "d93127")
    weight("blue", "1763af")


if __name__ == "__main__":
    build()
