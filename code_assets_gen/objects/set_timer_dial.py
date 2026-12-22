"""Analogue interval controller with interchangeable scales and a balanced pointer."""

from itertools import product
from math import cos, radians, sin

from manifold3d import CrossSection
from pxr import UsdGeom

from .craft import inlay, smooth_turns
from .instrument_parts import Assembly, NOTES, STOCK, bolts, disk, front, label, link
from .model import box, plate, union
from .trim import place, ring

FOLDER = "interval_timer"
TILT_DEG = 35
PIVOT = (0, -22, 105)
REFERENCES = [
    "https://www.ia.omron.com/data_pdf/cat/h3cr_l084-e1_3_6_csm1013792.pdf?id=194#page=17",
    "https://www.ia.omron.com/support/guide/13/classifications.html",
]


def scale(m):
    # The white insert is behind the red pointer. Numbers remain upright.
    ticks = []
    for i in range(-15, 16):
        size = 8.5 if i % 5 == 0 else 5.5
        tick = box(0, 46.5-size/2, .1, 1.45 if size > 6 else .9, size, .2)
        ticks.append(tick.rotate((0, 0, -7.2*i)))
    ticks.append(label("MIN", 7, .2).translate((0, -53, 0)))
    blanks = disk(0, 0, 1.5, 66, 3, 128) - disk(0, 0, 1.5, 6.4, 5)
    units = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("range")
    for full_scale in (30, 60, 120):
        units.AddVariant(str(full_scale))
        units.SetVariantSelection(str(full_scale))
        with units.GetVariantEditContext():
            numbers = []
            for i in range(7):
                theta = radians(36*i-108)
                number = label(i*full_scale//6, 6.6, .2)
                numbers.append(number.translate((57*sin(theta), 57*cos(theta), 0)))
            markers = union(ticks+numbers).translate((0, 0, 2.8))
            m.part("Face", front(blanks-markers, 0, 0, 0), "Ivory")
            m.part("Markings", front(markers, 0, 0, 0), "Ink")
    bezel = disk(0, 0, 2, 70, 4, 128) - disk(0, 0, 2, 66, 5, 128)
    rim = disk(0, 0, 4, 69.4, .4, 128) - disk(0, 0, 4, 68.6, 1, 128)
    inlay(m, "Bezel", front(bezel, 0, 0, 0), "Alloy",
          "BezelLine", front(rim, 0, 0, 0), "Charcoal")
    m.convex_collider("Dial", front(disk(0, 0, 1.7, 70, 3.4), 0, 0, 0), "Ivory")
    m.detail("DialKeyline", front(ring(64.3, .46, .09, 128), 0, -3, 0), "Charcoal")
    m.detail("ScaleRail", front(ring(47., .55, .08, 120), 0, -3, 0), "Oxblood")
    m.detail("ChromedRim", front(ring(67.1, 1.08, .38, 128), 0, -4, 0), "Steel")
    m.detail("DialSeat", front(ring(71.8, 1.76, .38, 128), 0, 0, 0), "Rubber")
    m.detail("Series", front(label("IT  07", 3.1), 0, -3, -35), "Charcoal")


def frame():
    m = link(FOLDER, "Frame", ("Charcoal", "Steel", "Alloy", "Rubber", "Ivory", "Oxblood", "Ink"), brushed=True)

    # Keep the feet level. Local Y is the spindle axis, so this inverse
    # transform places the case and deck in the same frame as the scale.
    def level(solid):
        return solid.translate(tuple(-a for a in PIVOT)).rotate((TILT_DEG, 0, 0))

    deck = level(plate(0, 0, 8.5, 172, 136, 9, 8, .9))
    m.part("Deck", deck, "Charcoal")
    m.convex_collider("Deck", deck, "Charcoal")
    for i, (x, y) in enumerate(product((-71, 71), (-55, 55))):
        pad = level(plate(x, y, 2, 22, 15, 4, 4, .6))
        m.part(f"Pad{i}", pad, "Rubber")
        m.convex_collider(f"Pad{i}", pad, "Rubber")

    # Cut the front of the shell flush with the tilted bezel. Keep three
    # millimetres of wall behind the scale and around the closed case.
    housing = level(plate(0, -2.5, 93, 156, 125, 160, 8, 1.3)) ^ box(0, 100, 0, 180, 200, 300)
    cavity = level(plate(0, -2.5, 93, 150, 119, 154, 5)) ^ box(0, 103, 0, 180, 200, 300)
    bore = front(disk(0, 0, 0, 6.4, 8), 0, 1, 0)
    m.part("Housing", housing-cavity-bore, "Oxblood")
    m.convex_collider("Case", housing, "Oxblood")
    bushing = disk(0, 0, 0, 10, 15)-disk(0, 0, 0, 6.2, 16)
    m.part("Bearing", front(bushing, 0, 10.5, 0), "Steel")
    bolts(m, "FaceScrews", [(x, 0, z) for x, z in product((-67, 67), (-70, 70))], facing=True)
    m.part("Gasket", level(plate(0, 43, 173.6, 154, 33, 1.2, 6)), "Rubber")
    lid = level(plate(0, 43, 175.7, 155, 34, 3, 7.5, .6))
    m.part("Cover", lid, "Charcoal")
    m.convex_collider("Cover", lid, "Charcoal")
    fastener = disk(0, 0, .75, 3.35, 1.5) - disk(0, 0, 1.5, 1.58, 1.9, 6)
    screws = union(fastener.translate((x, y, 177.2)) for x, y in product((-68, 68), (34, 52)))
    m.part("TopScrews", level(screws), "Steel")
    m.part("Identification", level(label("TIMER", 10).translate((0, 43, 177.2))), "Ivory")
    m.detail("PanelReturns", front(union(box(x, 0, .09, .93, 142, .18) for x in (-74, 74)),
                                    0, 0, 0), "Charcoal")
    grating = union(place(plate(0, 0, .1, 32, 2.3, .2, 1.1), (s*78, 32, z),
                          "x" if s == 1 else "-x")
                    for s in (-1, 1) for z in range(45, 104, 7))
    m.detail("Louvers", level(grating), "Ink")
    scale(m)
    smooth_turns(m, "Bezel", "BezelLine", "Cover", "TopScrews", "FaceScrews", "Housing")
    m.export(NOTES + ["Three face plates marked in minutes. Equal-density ABS inlay keeps mass invariant.",
                      "Parts list describes the 120 minute plate. Casing is closed, exterior contact hull only."],
             REFERENCES + STOCK)


def knob():
    m = link(FOLDER, "Knob", ("Ink", "Red", "Ivory", "Steel", "Rubber", "Alloy"), brushed=True)
    shaft = front(disk(0, 0, 0, 6, 24), 0, 4, 0)
    m.part("Spindle", shaft, "Steel")
    m.convex_collider("Spindle", shaft, "Steel")
    rim = disk(0, 0, 0, 22.5, 9, 80)
    cuts = [disk(0, 23, 0, 1.55, 11, 20).rotate((0, 0, 10*i)) for i in range(36)]
    m.part("KnurledRim", front(rim-union(cuts), 0, -12.5, 0), "Ink")
    m.convex_collider("Rim", front(rim, 0, -12.5, 0), "Ink")
    badge = front(disk(0, 0, 0, 20.5, 1.5), 0, -17.75, 0)
    m.part("Trim", badge, "Alloy")
    m.convex_collider("Trim", badge, "Alloy")

    # Identical ABS vanes in contrasting colours balance about the spindle.
    outline = CrossSection([[(-4.5, 19), (4.5, 19), (4.5, 31), (0, 45), (-4.5, 31)]])
    vane = outline.extrude(3)-disk(0, 0, 1.5, 22.5, 5, 80)
    for name, turn, mat in (("Pointer", 0, "Red"), ("Tail", 180, "Ink")):
        shape = front(vane.rotate((0, 0, turn)), 0, -9, 0)
        m.part(name, shape, mat)
        m.convex_collider(name, shape, mat)

    handle = front(plate(0, 0, 0, 18, 36, 26, 4, 1), 0, -31.5, 0)
    m.part("Handle", handle, "Ivory")
    m.convex_collider("Handle", handle, "Ivory")
    for i, side in enumerate((-1, 1)):
        pad = plate(0, 0, 0, 24, 19, 1.4, 2.4, .2).rotate((0, 90, 0)).translate((9.7*side, -32, 0))
        m.part(f"GripPad{i}", pad, "Rubber")
        m.collider(f"GripPad{i}", (9.7*side, -32, 0), (1.4, 19, 24), "Rubber")
    smooth_turns(m, "Handle", "Spindle", "Trim", "KnurledRim")
    m.detail("IndexStripe", front(plate(0, 0, .07, 2.4, 16., .14, 1.), 0, -44.5, 8), "Red")
    m.detail("HandleInsert", front(ring(3.9, .69), 0, -44.5, -9), "Steel")
    m.detail("GripRidges", union(box(10.4*s, y, 0, .46, .81, 19)
                                  for y in range(-39, -23, 3) for s in (-1, 1)), "Rubber")
    m.export(NOTES + ["Red tip points along +Z at the mid-point of the scale. The black vane is a counterbalance.",
                      "The grip has opposing elastomer pads, 20.8 mm across."], REFERENCES + STOCK)


def build():
    frame()
    knob()
    assy = Assembly(FOLDER, "Timer")
    base = assy.body("Frame", PIVOT)
    rotor = assy.body("Knob", PIVOT)
    for part in (base, rotor):
        UsdGeom.Xformable(part).AddRotateXOp().Set(-TILT_DEG)
    UsdGeom.Xformable(rotor).AddRotateXYZOp().Set((0, 0, 0))
    assy.bearing("Spindle", base, rotor, "Y", (0, 0, 0), (-108, 108), angular=True,
                 damping=.7, max_force=.016)
    assy.save([
        "Enlarged bench interval controller with selectable ranges, inspired by analogue timer relays.",
        "The spindle and engraved plate face upward by 35 degrees on a level desk stand.",
        "Only the mechanical set point is evaluated. There is no countdown or electrical circuit.",
        "The rotary control resists motion with a 0.7 N m s/rad damper capped at 0.016 N m.",
        "The red pointer lies ahead of the scale. A positive Y rotation advances the time setting.",
    ], REFERENCES)


if __name__ == "__main__":
    build()
