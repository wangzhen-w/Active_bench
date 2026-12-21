"""Single beam comparator, sealed charge and captive brass poise. Dimensions in mm."""

from itertools import product
from math import cos, radians, sin

from manifold3d import CrossSection
from pxr import Gf, Sdf, UsdLux, UsdPhysics

from .craft import front_print, inlay, smooth_turns
from .instrument_parts import Assembly, NOTES, STOCK, bolts, disk, footplate, front, label, link, prism
from .model import box, plate, union

FOLDER = "beam_balance"
PIVOT = 113
REFERENCE = ["https://us.ohaus.com/en-us/dial-o-gramandcent-o-gram300series"]
LOADS = (18, 31, 44, 57, 70, 83, 96)
PAN_X = -125
ZERO_MM = 37
# The tray and sample move with the beam. The scale plate under the guide
# also moves with it, leaving the entire row of numbers below the poise.
TIP_X = 210
TILT = 35
# Incline only the indicator window. The balance itself stays level.
INDEX_Y, INDEX_Z = -26, 89


def window(body):
    return body.rotate((-TILT, 0, 0)).translate((TIP_X-165, INDEX_Y, INDEX_Z))


def indicator(m):
    def mount(name, shape, material):
        m.part(name, shape, material)
        m.convex_collider(name, shape, material)

    # The upright is cut flush with the lower edge of the tilted housing.
    support = plate(206, -47, 54, 29, 16, 80, 3, .35)
    mount("IndexSupport", support ^ window(box(161, 0, -83, 52, 100, 120)), "Indigo")
    mount("Sill", window(plate(152, -14.5, -21, 62, 35, 4, 1.6, .35)), "Charcoal")
    # Leave the back of the near side open for the swinging needle arm.
    mount("Hood", window(plate(152, -20, 21, 62, 24, 4, 1.6, .35)), "Charcoal")
    mount("Back", window(box(159, -2.5, 21, 42, 11, 4)), "Charcoal")
    for name, x in (("Near", 124), ("Far", 181.5)):
        mount(name + "Cheek", window(plate(x, -14.5, 0, 3, 35, 38, .7)), "Charcoal")
    mount("Index", window(box(159, 1.5, 0, 42, 3, 38)), "Ivory")
    m.part("Neutral", window(box(159, -.05, 0, 42, .1, 4.1)), "Green")
    # A mark every degree of beam angle. The tip travels on an arc and
    # its vertical excursion projects onto the tilted indicator face.
    ticks = []
    for i in (-3, -2, -1, 1, 2, 3):
        z = TIP_X * sin(radians(i)) * cos(radians(TILT))
        ticks.append(box(170.5, -.05, z, 6.5, .1, .65))
        if abs(i) == 3:
            ticks.append(front_print(str(i), 3.6, (143, 0, z)))
    m.part("Ticks", window(union(ticks)), "Ink")
    m.part("Zero", window(front(label("0", 4.6), 175, -.1, 0)), "Ink")


def frame():
    m = link(FOLDER, "Frame", ("Charcoal", "Indigo", "Steel", "Brass", "Rubber", "Ivory", "Ink", "Green"))
    footplate(m, 388, 140, 14, "Charcoal", x=37)
    bolts(m, "DeckScrews", [(x, y, 14) for x, y in product((-145, 219), (-61, 61))])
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

    indicator(m)
    smooth_turns(m, "Journal0", "Journal1", "Upright0", "Upright1", "Deck")
    m.export(NOTES + ["Free-standing base. Twin oil-impregnated bearings are idealised by one revolute joint."],
             REFERENCE + STOCK)


def pan(m):
    """A shallow spun tray, rolled rim and sealed removable standard in a central seat."""
    def mount(name, shape, material):
        solid = shape.translate((PAN_X, 0, 0))
        m.part(name, solid, material)
        m.convex_collider(name, solid, material)

    mount("Pedestal", disk(0, 0, -2, 7.5, 18), "Alloy")
    mount("PanFoot", disk(0, 0, 8, 17, 2), "Indigo")
    section = CrossSection([[
        (0, 9), (38, 9), (42, 9.65), (58, 19), (60, 19),
        (61, 20), (60.5, 21.2), (57.8, 21.2), (41.5, 10.8), (38, 10.2), (0, 10.2)
    ]])
    m.part("Pan", section.revolve(120).translate((PAN_X, 0, 0)), "Alloy")
    # Keep the bowl open. One convex hull for the tray would float a test
    # weight eleven millimetres above its real seat.
    m.convex_collider("PanFloor", disk(PAN_X, 0, 9.6, 38, 1.2), "Alloy")
    edge = CrossSection([[(38, 9), (61, 19), (61, 21.2), (58, 21.2), (38, 10.2)]])
    sector = edge.revolve(5, 15)
    for i in range(24):
        side = sector.rotate((0, 0, 15*i)).translate((PAN_X, 0, 0))
        m.convex_collider(f"PanRim{i}", side, "Alloy")

    # The exterior stays identical for every mass. A 2 mm floor carries the
    # sealed brass plug and the lid clears the tallest (96 g) insert.
    outer = disk(0, 0, 20.2, 20, 20, 80)
    shell = outer - disk(0, 0, 21.7, 17.8, 19, 80)
    m.part("Cup", shell.translate((PAN_X, 0, 0)), "Ivory")
    m.convex_collider("Cup", outer.translate((PAN_X, 0, 0)), "Ivory")
    mount("Gasket", disk(0, 0, 30.7, 20, 1), "Ink")
    mount("Cap", disk(0, 0, 32.95, 21, 3.5, 80), "Indigo")
    m.part("CapPrint", label("NET", 7).translate((PAN_X, 0, 34.7)), "Ivory")
    smooth_turns(m, "Pedestal", "PanFoot", "Pan", "Cup", "Cap")


def graduations(m, poise_g):
    """Engrave the beam in grams using the measured mass of the complete slide."""
    def strip(solid):
        return solid.rotate((-TILT, 0, 0)).translate((0, -21, -30))

    marks = []
    for grams in range(0, 101, 2):
        x = ZERO_MM - grams*PAN_X/poise_g
        major = grams % 20 == 0
        t = 7 if major else 5 if grams % 10 == 0 else 3
        marks.append(box(x, 0, -.5-t/2, 1.05 if major else .58, .35, t))
        if major:
            marks.append(front_print(str(grams), 6.2, (x, .15, -13.5), .3))
    marks.append(front_print("g", 6, (148, .15, -14), .3))
    substrate = front(plate(0, 0, 0, 151, 20, 3, 2, .25), 88.8, 1.5, -10)
    panel = strip(substrate)
    inlay(m, "Rule", panel, "Ivory", "Graduations", strip(union(marks)), "Ink")
    m.convex_collider("Rule", panel, "Ivory")
    # Two brackets run from the underside of the tube to the rear of the
    # scale. Both sit beyond the moving sleeve, even at the mechanical stops.
    for i, x in enumerate((17.2, 162.5)):
        block = box(x, -13, -33, 2.3, 34, 20) ^ strip(box(x, 33, -6, 12, 60, 44))
        m.part(f"Bracket{i}", block, "Indigo")
        m.convex_collider(f"Bracket{i}", block, "Indigo")


def beam(poise_g):
    m = link(FOLDER, "Beam", ("Alloy", "Steel", "Ivory", "Indigo", "Red", "Ink", "Brass"), brushed=True)
    outer = box(20, 0, -17, 326, 14, 12)
    tube = outer - box(20, 0, -17, 323, 11, 9)
    m.part("Tube", tube, "Alloy")
    m.collider("Tube", (20, 0, -17), (326, 14, 12), "Alloy")
    axle = front(disk(0, 0, 0, 4.35, 42), 0, 0, 0)
    bridge = front(plate(0, 0, 0, 18, 20, 13, 4, .4), 0, 0, -1)
    m.part("Hub", bridge-axle, "Alloy")
    m.part("Axle", axle, "Steel")
    m.convex_collider("Hub", bridge, "Alloy")
    m.convex_collider("Axle", axle, "Steel")

    pan(m)
    graduations(m, poise_g)
    prism(m, "NeedleArm", (175, -21, -17), (4.07, 28, 4), "Alloy", .7)
    point = CrossSection([[(173, -18.5), (202, -18.5), (TIP_X, -17), (202, -15.5), (173, -15.5)]])
    needle = front(point.extrude(2), 0, -35, 0)
    m.part("Needle", needle, "Red")
    m.convex_collider("Needle", needle, "Red")
    # Machine one fixed brass trim under the beam. This tares the actual
    # rigid body (including its pan, closed sample cup, markings and needle)
    # with the empty poise at zero. There is no torque drive to any reading.
    moment = sum(body.mass*body.center_mass[0] for body, _, _ in m.parts.values())*1e6
    remainder = -moment - ZERO_MM*poise_g
    x = 174 if remainder > 0 else PAN_X
    mass_per_mm = disk(0, 0, 0, 7, 1).volume()*.00853
    height = remainder / (x * mass_per_mm)
    if not 1 < height < 46:
        raise ValueError(f"Trim height {height} mm outside machining range")
    weight = disk(x, 0, -23-height/2, 7, height)
    m.part("Trim", weight, "Brass")
    m.convex_collider("Trim", weight, "Brass")
    smooth_turns(m, "Axle", "Hub", "Trim")
    m.export(NOTES + [
        "326 mm tube, open spun tray and a sealed standard fixed at a 125 mm radius.",
        "The gram scale is computed from the mass of the complete brass poise and grip.",
        "A machined brass trim tares the empty tray and sample container at the zero graduation.",
        "The inner brass standard is fixed on the cup floor. The tray rim uses 24 collision sectors.",
    ], REFERENCE + STOCK)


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
    m = link(FOLDER, "Poise", ("Brass", "Amber", "Red", "Rubber"))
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
    # Bring the tip down and forward to the same optical plane as the
    # engraved ticks. The brass sleeve cannot hide any of the numbers.
    base = box(0, -17, -4, 7, 2, 9)
    tab = CrossSection([[(-3.5, 0), (0, -9.15), (3.5, 0)]])
    index = front(tab.extrude(1.3), 0, 0, 0).rotate((-24, 0, 0)).translate((0, -17.6, -4))
    m.part("Index", base + index, "Red")
    m.convex_collider("Index", base + index, "Red")
    smooth_turns(m, "Sleeve", "Grip")
    m.export(NOTES + ["Captured around the beam with nominal 0.3 mm guide clearance."], STOCK)
    return sum(body.mass for body, _, _ in m.parts.values()) * 1000


def build():
    frame()
    beam(poise())
    for grams in LOADS:
        charge(grams)
    assy = Assembly(FOLDER, "Scale")
    base = assy.body("Frame")
    # A 50 x 4 mm indicator light under the hood lights the dial obliquely.
    # It is fixed to the frame, independent of pointer position, load or camera.
    led = UsdLux.RectLight.Define(assy.stage, base.GetPath().AppendChild("IndexLight"))
    a = radians(TILT)
    y = INDEX_Y - 24*cos(a) + 16.5*sin(a)
    z = INDEX_Z + 24*sin(a) + 16.5*cos(a)
    led.AddTranslateOp().Set((.197, y/1000, z/1000))
    led.AddRotateXOp().Set(41. - TILT)
    led.CreateWidthAttr(.05)
    led.CreateHeightAttr(.004)
    led.CreateNormalizeAttr(False)
    led.CreateIntensityAttr(11000.)
    led.CreateEnableColorTemperatureAttr(True)
    led.CreateColorTemperatureAttr(4900.)
    led.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(True)
    arm = assy.body("Beam", (0, 0, PIVOT))
    slider = assy.body("Poise", (32, 0, PIVOT-17))
    choices = assy.root.GetVariantSets().AddVariantSet("charge")
    for grams in LOADS:
        choices.AddVariant(str(grams))
        choices.SetVariantSelection(str(grams))
        with choices.GetVariantEditContext():
            load = assy.body("Load", (PAN_X, 0, PIVOT+12.2), f"Charge{grams}")
    choices.SetVariantSelection(str(LOADS[0]))
    # The load and beam form one rigid assembly, the cup hull encloses the plug.
    bonded = UsdPhysics.FixedJoint.Define(assy.stage, "/Scale/Bond")
    bonded.CreateBody0Rel().SetTargets([arm.GetPath()])
    bonded.CreateBody1Rel().SetTargets([load.GetPath()])
    bonded.CreateLocalPos0Attr(Gf.Vec3f(.001*PAN_X, 0, .0122))
    bonded.CreateCollisionEnabledAttr(False)
    assy.bearing("Pivot", base, arm, "Y", (0, 0, PIVOT), (-3.5, 3.5), angular=True,
                 stiffness=.32, damping=.066)
    assy.bearing("Guide", arm, slider, "X", (32, 0, -17), (-1, 116), damping=2400, max_force=1.35)
    assy.save([
        "Fixed indicator light on the underside of the hood. The housing mass includes the strip.",
        "The 35 degree readout faces a standing operator. At balance, the pointer tip projects into the green band.",
        "Single-beam balance. Spun tray, sealed standard, calibrated 0-100 g rule and captive poise.",
        "Magnetic-damping principle and moving pointer inspired by mechanical balances, not a product replica.",
        "Pivot flexure 0.32 N m/rad and damping 0.066 N m s/rad, hard stops at ±3.5 degrees.",
        "Slide resistance is a 2400 N s/m damper capped at 1.35 N. Joints represent bearing contact and stops.",
        "Charge options in grams are part of the USD. Link masses and inertias are in each link directory.",
    ], REFERENCE)


if __name__ == "__main__":
    build()
