"""Single beam comparator, sealed charge and captive brass poise. Dimensions in mm."""

from itertools import product

from manifold3d import CrossSection
from pxr import Gf, Sdf, UsdLux, UsdPhysics

from .craft import smooth_turns
from .instrument_parts import Assembly, NOTES, STOCK, bolts, disk, footplate, front, label, link, prism
from .model import box, plate, union

FOLDER = "beam_balance"
PIVOT = 113
REFERENCE = ["https://us.ohaus.com/en-us/dial-o-gramandcent-o-gram300series"]
LOADS = (18, 57, 96)


def frame():
    m = link(FOLDER, "Frame", ("Charcoal", "Indigo", "Steel", "Brass", "Rubber", "Ivory", "Ink", "Green"))
    footplate(m, 334, 116, 14, "Charcoal", x=23)
    bolts(m, "DeckScrews", [(x, y, 14) for x, y in product((-133, 179), (-46, 46))])
    prism(m, "YokeFoot", (0, 0, 17), (54, 56, 6), "Indigo", 5, .7)
    bolts(m, "YokeScrews", [(x, y, 20) for x, y in product((-18, 18), (-20, 20))])
    for i, side in enumerate((-1, 1)):
        # Twin cheeks support a journal on each side of the moving beam.
        pin_hole = front(disk(0, 0, 0, 4.6, 20), 0, 15*side, PIVOT)
        upright = front(plate(0, 0, 0, 24, 105, 8, 5, .65), 0, 14*side, 72.5)
        m.part(f"Upright{i}", upright-pin_hole, "Indigo")
        m.collider(f"Upright{i}", (0, 14*side, 72.5), (24, 8, 105), "Indigo")
        bushing = front(disk(0, 0, 0, 8, 2.5), 0, 19.25*side, PIVOT)
        m.part(f"Journal{i}", bushing-pin_hole, "Brass")
        m.convex_collider(f"Journal{i}", bushing, "Brass")

    # The index and the moving needle are 7 mm apart in depth.
    prism(m, "IndexSupport", (161, -28, 43.5), (29, 18, 59), "Indigo", 3, .35)
    # The needle root swings left when the pivot reaches the +3.5 degree stop.
    for name, z in (("Sill", 75), ("Hood", 117)):
        prism(m, name, (152, -32.5, z), (62, 43, 4), "Charcoal", 1.6, .35)
    for name, x in (("Near", 122.5), ("Far", 181.5)):
        prism(m, name + "Cheek", (x, -32.5, 96), (3, 43, 38), "Charcoal", .7)
    prism(m, "Index", (159, -18.5, 96), (42, 3, 38), "Ivory")
    m.part("Neutral", box(159, -20.05, 96, 42, .1, 4), "Green")
    ticks = [box(172, -20.05, z, 10 if z % 10 == 6 else 6, .1, .8)
             for z in (81, 86, 91, 101, 106, 111)]
    m.part("Ticks", union(ticks), "Ink")
    m.part("Zero", front(label("0", 3.2), 175, -20.1, 96), "Ink")
    smooth_turns(m, "Journal0", "Journal1", "Upright0", "Upright1", "Deck")
    m.export(NOTES + ["Free-standing base. Twin oil-impregnated bearings are idealised by one revolute joint."],
             REFERENCE + STOCK)


def beam():
    m = link(FOLDER, "Beam", ("Alloy", "Steel", "Ivory", "Indigo", "Red", "Ink"), brushed=True)
    outer = box(17, 0, -17, 264, 14, 12)
    tube = outer - box(17, 0, -17, 261, 11, 9)
    m.part("Tube", tube, "Alloy")
    m.collider("Tube", (17, 0, -17), (264, 14, 12), "Alloy")
    axle = front(disk(0, 0, 0, 4.35, 42), 0, 0, 0)
    bridge = front(plate(0, 0, 0, 18, 20, 13, 4, .4), 0, 0, -1)
    m.part("Hub", bridge-axle, "Alloy")
    m.part("Axle", axle, "Steel")
    m.convex_collider("Hub", bridge, "Alloy")
    m.convex_collider("Axle", axle, "Steel")

    # A tamper-evident sealed cup keeps its outside dimensions for all charges.
    cup = plate(-92, 0, 4, 58, 50, 30, 8, .7) - plate(-92, 0, 6.2, 54, 46, 30, 6)
    m.part("Cup", cup, "Ivory")
    prism(m, "Gasket", (-92, 0, 19.5), (58, 50, 1), "Ink", 8)
    prism(m, "Cap", (-92, 0, 21.75), (60, 52, 3.5), "Indigo", 9, .8)
    m.part("CapPrint", label("NET", 7).translate((-92, 0, 23.5)), "Ivory")
    m.convex_collider("Cup", plate(-92, 0, 4, 58, 50, 30, 8), "Ivory")
    for side in (-1, 1):
        m.part("RailMarks" + ("A" if side < 0 else "B"),
               union(box(x, side*7.04, -17, .7, .08, 7 if x % 10 == 0 else 4)
                     for x in range(25, 111, 5)), "Ink")
    prism(m, "NeedleArm", (130, -16.5, -17), (6, 19, 4), "Alloy", .7)
    point = CrossSection([[(127, -18.5), (157, -18.5), (165, -17), (157, -15.5), (127, -15.5)]])
    needle = front(point.extrude(2), 0, -26, 0)
    m.part("Needle", needle, "Red")
    m.convex_collider("Needle", needle, "Red")
    smooth_turns(m, "Axle", "Hub", "Cup", "Cap")
    m.export(NOTES + ["Link origin at the axis. Cup contact hull represents the sealed exterior.",
                      "The internal charge is a separate body fixed to the cup."], REFERENCE + STOCK)


def charge(grams):
    m = link(FOLDER, f"Charge{grams}", ("Brass",))
    m.finish(["Brass"], tile_mm=35, pattern="brushed")
    # Match the volume of the actual tessellated solid, including chord error.
    height = grams / (disk(0, 0, 0, 16, 1).volume() * .00853)
    weight = disk(0, 0, height/2, 16, height)
    m.part("Plug", weight, "Brass")
    m.convex_collider("Plug", weight, "Brass")
    m.export(NOTES + [f"Sealed {grams} g brass sample. The flat underside is bonded to the cup floor."], STOCK)


def poise():
    m = link(FOLDER, "Poise", ("Brass", "Amber", "Ink", "Rubber"))
    carriage = plate(0, 0, 0, 24, 32, 24, 3, .7) - box(0, 0, 0, 28, 14.6, 12.6)
    m.part("Sleeve", carriage, "Brass")
    for i, side in enumerate((-1, 1)):
        m.collider(f"Side{i}", (0, 11.65*side, 0), (23, 8.7, 24), "Brass")
        m.collider(f"Bridge{i}", (0, 0, 9.15*side), (24, 14.6, 5.7), "Brass")
    cap = plate(0, 0, 26, 22, 26, 28, 4, .85)
    m.part("Grip", cap, "Amber")
    m.convex_collider("Grip", cap, "Amber")
    pads = []
    for i, side in enumerate((-1, 1)):
        pad = front(plate(0, 0, 0, 13, 20, 1.2, 2, .2), 0, side*13.6, 26)
        pads.append(pad)
        m.collider(f"GripPad{i}", (0, side*13.6, 26), (13, 1.2, 20), "Rubber")
    m.part("GripPads", union(pads), "Rubber")
    m.part("Index", union(box(0, 16.05*s, 0, 1.3, .1, 20) for s in (-1, 1)), "Ink")
    smooth_turns(m, "Sleeve", "Grip")
    m.export(NOTES + ["Captured around the beam with nominal 0.3 mm guide clearance."], STOCK)


def build():
    frame()
    beam()
    poise()
    for grams in LOADS:
        charge(grams)
    assy = Assembly(FOLDER, "Scale")
    base = assy.body("Frame")
    # A 50 x 4 mm indicator light under the hood lights the dial obliquely.
    # It is fixed to the frame, independent of pointer position, load or camera.
    led = UsdLux.RectLight.Define(assy.stage, base.GetPath().AppendChild("IndexLight"))
    led.AddTranslateOp().Set((.152, -.044, .1125))
    led.AddRotateXOp().Set(41.)
    led.CreateWidthAttr(.05)
    led.CreateHeightAttr(.004)
    led.CreateNormalizeAttr(False)
    led.CreateIntensityAttr(11000.)
    led.CreateEnableColorTemperatureAttr(True)
    led.CreateColorTemperatureAttr(4900.)
    led.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(True)
    arm = assy.body("Beam", (0, 0, PIVOT))
    slider = assy.body("Poise", (28, 0, PIVOT-17))
    choices = assy.root.GetVariantSets().AddVariantSet("charge")
    for grams in LOADS:
        choices.AddVariant(str(grams))
        choices.SetVariantSelection(str(grams))
        with choices.GetVariantEditContext():
            load = assy.body("Load", (-92, 0, PIVOT-8.8), f"Charge{grams}")
    choices.SetVariantSelection(str(LOADS[0]))
    # The load and beam form one rigid assembly, the cup hull encloses the plug.
    bonded = UsdPhysics.FixedJoint.Define(assy.stage, "/Scale/Bond")
    bonded.CreateBody0Rel().SetTargets([arm.GetPath()])
    bonded.CreateBody1Rel().SetTargets([load.GetPath()])
    bonded.CreateLocalPos0Attr(Gf.Vec3f(-.092, 0, -.0088))
    bonded.CreateCollisionEnabledAttr(False)
    assy.bearing("Pivot", base, arm, "Y", (0, 0, PIVOT), (-3.5, 3.5), angular=True,
                 stiffness=.13, damping=.039)
    assy.bearing("Guide", arm, slider, "X", (28, 0, -17), (-2, 77), damping=2400, max_force=1.35)
    assy.save([
        "Fixed indicator light on the underside of the hood. The housing mass includes the strip.",
        "Single-beam comparator with an opaque sample cup, interchangeable masses and captive poise.",
        "Magnetic-damping principle and moving pointer inspired by mechanical balances, not a product replica.",
        "Pivot flexure 0.13 N m/rad and damping 0.039 N m s/rad, hard stops at ±3.5 degrees.",
        "Slide resistance is a 2400 N s/m damper capped at 1.35 N. Joints represent bearing contact and stops.",
        "Charge options in grams are part of the USD. Link masses and inertias are in each link directory.",
    ], REFERENCE)


if __name__ == "__main__":
    build()
