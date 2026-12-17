"""Hinged work surface, three pedestal stops and three solid packing blocks."""

from pxr import Gf, UsdGeom

from .craft import ABS, BEECH, ESTIMATES, disk, front_print, rubber, slot_screws, smooth_turns, text_solid
from .instrument_parts import Assembly, STOCK, footplate, link, prism
from .model import Model, box, plate

FOLDER = "tilting_bench"
STEPS = (16, 26, 36)
DOC = [ESTIMATES, "Tilting support, nominal hinge axis 58 mm above the table. The leaf is 12 mm thick.",
       "Stops leave the same 4 degree downward starting angle. The seat height is independent of that angle.",
       "A shoulder pin and two bushed cheek plates are represented by one revolute joint with integral stops."]
REFS = [BEECH, ABS, *STOCK]


def axle(y, r, length):
    return disk(0, 0, 0, r, length).rotate((90, 0, 0)).translate((0, y, 0))


def frame(height):
    m = link(FOLDER, f"Frame{height}", ("Alloy", "Iron", "Steel", "Rubber", "Ink", "Amber"))
    footplate(m, 240, 126, 14, "Iron")
    for i, sign in enumerate((-1, 1)):
        y = sign*48
        support = plate(-80, y, 41, 35, 12, 54, 3, .6)
        bore = axle(y, 5.2, 14).translate((-80, 0, 58))
        m.part(f"Bracket{i}", support-bore, "Alloy")
        m.convex_collider(f"Bracket{i}", support, "Alloy")
        washer = (axle(sign*54.6, 8, 1.2) - axle(sign*54.6, 5.1, 2)).translate((-80, 0, 58))
        m.part(f"Washer{i}", washer, "Steel")
    # The amber target face is always the same size, regardless of the riser under it.
    z = 52 - height
    if z > 16:
        prism(m, "Riser", (65, 0, (12+z)/2), (54, 62, z-16), "Alloy", 4, .4)
    prism(m, "Seat", (65, 0, z-1), (56, 64, 2), "Amber", 4, .25)
    m.frame("SeatCentre", (65, 0, z))
    smooth_turns(m, "Deck", "Seat")
    m.export(DOC + [f"Height of the seat is {z} mm, requiring a {height} mm block at level."], REFS)


def leaf():
    m = link(FOLDER, "Leaf", ("Alloy", "Iron", "Steel", "Amber", "Ink", "Rubber"))
    m.material("Wood", (.577, .34, .168), .47, 0., 710, (.5, .36))
    m.finish(["Wood"], tile_mm=145., pattern="wood")
    panel = plate(97.5, 0, 0, 177, 78, 12, 4, .8)
    cuts, screws = slot_screws([(x, y, 6) for x in (18, 177) for y in (-31, 31)])
    m.part("Panel", panel-cuts, "Wood")
    m.part("Screws", screws, "Steel")
    m.convex_collider("Panel", panel, "Wood")
    pin = axle(0, 5., 112)
    root = box(0, 0, 0, 18, 76, 15)
    m.part("Hub", root-pin, "Iron")
    m.part("Pin", pin, "Steel")
    m.convex_collider("Hub", root, "Iron")
    m.convex_collider("Pin", pin, "Steel")
    for i, sign in enumerate((-1, 1)):
        m.part(f"End{i}", axle(sign*57.5, 7., 3.), "Steel")
        m.convex_collider(f"End{i}", axle(sign*57.5, 7., 3.), "Steel")
    grip = plate(149, 19, 23, 32, 23, 34, 3, .75)
    m.part("LiftTab", grip, "Amber")
    m.convex_collider("LiftTab", grip, "Amber")
    for sign, suffix in ((-1, "Inner"), (1, "Outer")):
        prism(m, suffix, (149, 19+sign*12.2, 24), (24, 1.4, 23), "Rubber", .6)
    m.part("Label", text_solid("LIFT", 7).translate((149, 19, 40)), "Ink")
    m.part("Edge", box(99, -39.04, 0, 149, .08, 2.2), "Iron")
    smooth_turns(m, "Pin", "Hub", "LiftTab", "Panel")
    m.export(DOC, REFS)


def block(height):
    m = Model(f"spacer_{height}", "Block")
    rubber(m)
    m.material("Ink", (.92, .87, .77), .42, 0., 1040)
    # Each packing block is a stiff moulding with two bonded nonslip skins.
    m.material("Polymer", (.233, .044, .050), .38, 0., 1040, (.42, .31))
    m.finish(["Polymer"], tile_mm=35.)
    shell = plate(0, 0, height/2, 38, 42, height-2, 3, .7)
    m.part("Block", shell, "Polymer")
    m.convex_collider("Block", shell, "Polymer")
    for i, z in enumerate((.5, height-.5)):
        skin = plate(0, 0, z, 35, 39, 1, 2.5)
        m.part(f"Shoe{i}", skin, "Rubber")
        m.convex_collider(f"Shoe{i}", skin, "Rubber")
    m.part("Dimension", front_print(str(height), 8, (0, -21, height/2)), "Ink")
    smooth_turns(m, "Block", "Shoe0", "Shoe1")
    m.export([ESTIMATES, f"{height} mm gauge spacer including the two one-millimetre rubber facings."], [ABS])


def build():
    for height in STEPS:
        frame(height)
        block(height)
    leaf()
    assembly = Assembly(FOLDER, "Bench")
    choices = assembly.root.GetVariantSets().AddVariantSet("Clearance")
    for height in STEPS:
        choices.AddVariant(str(height))
        choices.SetVariantSelection(str(height))
        with choices.GetVariantEditContext():
            base = assembly.body("Frame", source=f"Frame{height}")
    choices.SetVariantSelection("26")
    top = assembly.body("Leaf", (-80, 0, 58))
    UsdGeom.XformCommonAPI(top).SetRotate(Gf.Vec3f(0, 4, 0))
    assembly.bearing("Hinge", base, top, "Y", (-80, 0, 58), (-32, 4), angular=True, damping=.078)
    assembly.save(DOC + ["Hinge damping 0.078 N m s/rad, based on a slow-closing friction hinge."], REFS)


if __name__ == "__main__":
    build()
