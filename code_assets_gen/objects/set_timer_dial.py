"""Analogue interval controller with interchangeable scales and a balanced pointer."""

from itertools import product
from math import cos, radians, sin

from manifold3d import CrossSection

from .craft import inlay, smooth_turns
from .instrument_parts import Assembly, NOTES, STOCK, bolts, disk, footplate, front, label, link
from .model import box, plate, union

FOLDER = "interval_timer"
AXIS_Z = 93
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
            m.part("Face", front(blanks-markers, 0, -45, AXIS_Z), "Ivory")
            m.part("Markings", front(markers, 0, -45, AXIS_Z), "Ink")
    bezel = disk(0, 0, 2, 70, 4, 128) - disk(0, 0, 2, 66, 5, 128)
    rim = disk(0, 0, 4, 69.4, .4, 128) - disk(0, 0, 4, 68.6, 1, 128)
    inlay(m, "Bezel", front(bezel, 0, -45, AXIS_Z), "Alloy",
          "BezelLine", front(rim, 0, -45, AXIS_Z), "Charcoal")
    m.convex_collider("Dial", front(disk(0, 0, 1.7, 70, 3.4), 0, -45, AXIS_Z), "Ivory")


def frame():
    m = link(FOLDER, "Frame", ("Charcoal", "Steel", "Alloy", "Rubber", "Ivory", "Oxblood", "Ink"), brushed=True)
    footplate(m, 172, 136, 13, "Charcoal")
    housing = plate(0, 2, 93, 156, 94, 160, 8, 1.3)
    cavity = plate(0, 2, 93, 150, 88, 154, 5)
    bore = front(disk(0, 0, 0, 6.4, 8), 0, -44, AXIS_Z)
    m.part("Housing", housing-cavity-bore, "Oxblood")
    m.convex_collider("Case", housing, "Oxblood")
    bushing = disk(0, 0, 0, 10, 15)-disk(0, 0, 0, 6.2, 16)
    m.part("Bearing", front(bushing, 0, -34.5, AXIS_Z), "Steel")
    bolts(m, "FaceScrews", [(x, -45, AXIS_Z+dz) for x, dz in product((-67, 67), (-70, 70))], facing=True)
    # Cover seam, top identification and detent screws.
    m.part("Gasket", plate(0, 2, 173.6, 154, 92, 1.2, 7), "Rubber")
    lid = plate(0, 2, 175.7, 155, 93, 3, 7.5, .6)
    m.part("Cover", lid, "Charcoal")
    m.convex_collider("Cover", plate(0, 2, 175.1, 155, 93, 4.2, 7), "Charcoal")
    bolts(m, "TopScrews", [(x, y, 177.2) for x, y in product((-68, 68), (-35, 39))])
    m.part("Identification", label("TIMER", 10).translate((0, 2, 177.2)), "Ivory")
    scale(m)
    smooth_turns(m, "Bezel", "BezelLine", "Cover", "TopScrews", "FaceScrews", "Housing")
    m.export(NOTES + ["Three face plates marked in minutes. Equal-density ABS inlay keeps mass invariant.",
                      "Parts list describes the 120 minute plate. Casing is closed, exterior contact hull only."],
             REFERENCES + STOCK)


def knob():
    m = link(FOLDER, "Knob", ("Ink", "Red", "Ivory", "Steel", "Rubber", "Alloy"))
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
    m.export(NOTES + ["Red tip points along +Z at the mid-point of the scale. The black vane is a counterbalance.",
                      "The grip has opposing elastomer pads, 20.8 mm across."], REFERENCES + STOCK)


def build():
    frame()
    knob()
    assy = Assembly(FOLDER, "Timer")
    base = assy.body("Frame")
    rotor = assy.body("Knob", (0, -45, AXIS_Z))
    assy.bearing("Spindle", base, rotor, "Y", (0, -45, AXIS_Z), (-108, 108), angular=True,
                 damping=.7, max_force=.016)
    assy.save([
        "Enlarged bench interval controller with selectable ranges, inspired by analogue timer relays.",
        "Only the mechanical set point is evaluated. There is no countdown or electrical circuit.",
        "The rotary control resists motion with a 0.7 N m s/rad damper capped at 0.016 N m.",
        "The red pointer lies ahead of the scale. A positive Y rotation advances the time setting.",
    ], REFERENCES)


if __name__ == "__main__":
    build()
