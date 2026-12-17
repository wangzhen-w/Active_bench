"""A captive locating pin, two fixed cheeks and a transverse sliding lug."""

from math import cos, pi, radians, sin

from manifold3d import CrossSection
from pxr import Gf, UsdGeom, UsdLux

from .craft import disk, lathe, slot_screws, smooth_turns, text_solid
from .instrument_parts import Assembly, STOCK, link, prism
from .model import box, plate, union

FOLDER = "clevis_fixture"
AXIS_MM = 163
SLOPE_DEG = 35
SLOPE = radians(SLOPE_DEG)
REFS = ["https://www.iso.org/standard/7178.html", *STOCK]
NOTES = [
    "Original table fixture with a nominal 12 mm captive locating pin. ISO 2341 is a size reference only.",
    "Two passive linear bearings constrain the slide and pin. The pin and lug have independent contact geometry.",
    "Two recessed 1.4 by 4 mm inspection lights in the fixed cheek illuminate the witness ring and pin end.",
    "A 35-degree inclined crosshead sits on a level base. Both vertical posts are cut flush under its saddle.",
    "The inclined pin has a snug guide with more resistance at very low sliding speeds.",
    "Damping is force-limited to approximate dry sliding drag at normal hand speeds. No snap or seating motor.",
]


def bush(m, name, centre, width, depth, bore, material, offset=0.):
    """A 46 mm high block with a bronze-lined through bore along Y."""
    cx, cy, cz = centre
    x = cx + offset
    block = plate(cx, cy, cz, width, depth, 46, 2, .5)

    def collar(radius):
        return disk(0, 0, 0, radius, depth).rotate((90, 0, 0)).translate((x, cy, cz))

    outer = collar(11)
    m.part(name, block-outer, material)
    m.part(name+"Liner", outer-collar(bore), "Brass")
    smooth_turns(m, name, name+"Liner")
    # Four surrounding slabs and 16 radial wedges fill the corners without sealing the hole.
    for i, sign in enumerate((-1, 1)):
        w = width/2 - sign*offset - 12
        m.collider(name+f"Side{i}", (x + sign*(12+w/2), cy, cz), (w, depth, 46), material)
        m.collider(name+f"Cap{i}", (x, cy, cz+sign*17.5), (24, depth, 11), material)
    for i in range(16):
        rays = [(cos(j*pi/8), sin(j*pi/8)) for j in (i, i+1)]
        rim = [(12*a/max(abs(a), abs(b)), 12*b/max(abs(a), abs(b))) for a, b in rays]
        arc = [(bore*a, bore*b) for a, b in rays]
        wedge = CrossSection([[arc[0], *rim, arc[1]]]).extrude(depth)
        m.convex_collider(name+f"Arc{i}", wedge.rotate((90, 0, 0)).translate((x, cy+depth/2, cz)), "Brass")


def frame():
    m = link(FOLDER, "Frame", ("Iron", "Ultramarine", "Steel", "Alloy", "Brass", "Rubber", "Ink"), brushed=True)

    # Build the feet and posts in the level bench frame, then express them
    # in the crosshead frame shared by the two prismatic guides.
    def upright(shape):
        return shape.translate((0, 0, -AXIS_MM)).rotate((-SLOPE_DEG, 0, 0)).translate((0, 0, AXIS_MM))

    base = upright(plate(0, -20, 7, 200, 206, 10, 8, .9))
    cuts, screws = slot_screws([(x, y, 12) for x in (-88, 88) for y in (-111, 71)], 3)
    m.part("Footplate", base-upright(cuts), "Iron")
    m.part("Hardware", upright(screws), "Steel")
    m.convex_collider("Footplate", base, "Iron")
    for i, (x, y) in enumerate(((-80, -99), (80, -99), (-80, 59), (80, 59))):
        pad = upright(disk(x, y, 1, 11, 2))
        m.part(f"Pad{i}", pad, "Rubber")
        m.convex_collider(f"Pad{i}", pad, "Rubber")
    prism(m, "Saddle", (0, 0, AXIS_MM-60), (148, 60, 10), "Ultramarine", 3, .5)
    for i, sx in enumerate((-1, 1)):
        post = upright(plate(sx*58, 65*sin(SLOPE), 12+AXIS_MM/2, 28, 24, AXIS_MM, 3, .7))
        riser = post ^ box(0, 0, AXIS_MM-215, 180, 260, 300)
        m.part(f"Riser{i}", riser, "Alloy")
        m.convex_collider(f"Riser{i}", riser, "Alloy")
    for i, y in enumerate((-22, 22)):
        prism(m, f"Stand{i}", (0, y, AXIS_MM-39), (54, 16, 32), "Ultramarine", 2, .45)
        bush(m, f"Cheek{i}", (0, y, AXIS_MM), 54, 16, 6.5, "Ultramarine")
    prism(m, "Rail", (0, 0, AXIS_MM-43), (164, 24, 24), "Alloy", 2, .45)
    prism(m, "Runner", (0, 0, AXIS_MM-27), (164, 12, 8), "Steel", 1, .25)
    for i, sign in enumerate((-1, 1)):
        prism(m, f"Stop{i}", (sign*85, 0, AXIS_MM-34), (6, 24, 42), "Ultramarine", 1)
    m.part("Badge", upright(text_solid("12 mm", 6).translate((53, -89, 12))), "Alloy")
    smooth_turns(m, "Footplate", "Hardware", "Rail")
    m.export(NOTES + ["Metal guide bushings use 16 sectors around the open throats."], REFS)


def tongue(dx):
    m = link(FOLDER, "Lug"+str(dx+9), ("Alloy", "Amber", "Brass", "Rubber", "Ink", "Ivory"), brushed=True)
    bush(m, "Tongue", (0, 0, 0), 104, 23, 8., "Alloy", dx)
    # A matte witness ring on the inspection face catches light inside the recess.
    enamel = disk(0, 0, 0, 10.7, .1) - disk(0, 0, 0, 8.05, .3)
    m.part("Witness", enamel.rotate((90, 0, 0)).translate((dx, 11.55, 0)), "Ivory")
    m.frame("Bore", (dx, 0, 0))
    # Narrow shoes straddle the guide. All three bores have the same outer silhouette.
    for i, y in enumerate((-9, 9)):
        prism(m, f"Shoe{i}", (0, y, -26.9), (104, 5.0, 7.8), "Alloy", 1.)
    grip = plate(0, 0, 39, 29, 22, 32, 3, .6)
    m.part("Grip", grip, "Amber")
    m.convex_collider("Grip", grip, "Amber")
    for i, y in enumerate((-11.6, 11.6)):
        prism(m, f"Pad{i}", (0, y, 41), (22, 1.2, 21), "Rubber", .5)
    m.part("Mark", union(box(x, 0, 55.075, 1.4, 13, .15) for x in (-6, 0, 6)), "Ink")
    m.export(NOTES + [f"The 16 mm bore is offset {dx} mm from the lug centre."], REFS)


def pin():
    m = link(FOLDER, "Pin", ("Steel", "Rubber", "Ultramarine", "Alloy", "Ivory"), brushed=True)
    rod = lathe([(0, -89), (6, -89), (6, -1.4), (4.6, 0), (0, 0)]).rotate((-90, 0, 0))
    m.part("Pin", rod, "Steel")
    m.part("Tip", disk(0, 0, 0, 4.25, .1).rotate((90, 0, 0)).translate((0, .05, 0)), "Ivory")
    m.convex_collider("Pin", rod, "Steel")
    knob = plate(0, -101, 0, 27, 24, 30, 4, 1)
    m.part("Knob", knob, "Ultramarine")
    smooth_turns(m, "Knob", "Pin")
    m.convex_collider("Knob", knob, "Ultramarine")
    for i, x in enumerate((-14.2, 14.2)):
        prism(m, f"Grip{i}", (x, -101, 0), (1.4, 16, 22), "Rubber", .5)
    m.part("Label", text_solid("PIN", 6).translate((0, -101, 15)), "Ivory")
    m.export(NOTES + ["Cylindrical steel pin, 1.4 mm end chamfer. The reference origin is its forward tip."], REFS)


def build():
    frame()
    for dx in (-9, 0, 9):
        tongue(dx)
    pin()
    assy = Assembly(FOLDER, "Clevis")

    def tilted(name, y, z, source=None):
        # Rotate the common guide frame around the centre of the sliding lug.
        dz = z - AXIS_MM
        offset = (0, y*cos(SLOPE)-dz*sin(SLOPE), AXIS_MM+y*sin(SLOPE)+dz*cos(SLOPE))
        item = assy.body(name, offset, source)
        UsdGeom.XformCommonAPI(item).SetRotate(Gf.Vec3f(SLOPE_DEG, 0, 0))
        return item

    base = tilted("Frame", 0, 0)
    # Inward-facing lights on the back of the outer bushing. The clear
    # aperture is unchanged. The lights stay on for all poses and variants.
    for index, x in enumerate((-.0075, .0075)):
        led = UsdLux.RectLight.Define(assy.stage, base.GetPath().AppendChild(f"BoreLight{index}"))
        led.AddTranslateOp().Set((x, .0136, AXIS_MM/1000))
        led.AddRotateXOp().Set(-90.)
        led.CreateWidthAttr(.0014)
        led.CreateHeightAttr(.004)
        led.CreateNormalizeAttr(False)
        led.CreateIntensityAttr(68000.)
        led.CreateEnableColorTemperatureAttr(True)
        led.CreateColorTemperatureAttr(4800.)
    rod = tilted("Pin", -14.5, AXIS_MM)
    slots = assy.root.GetVariantSets().AddVariantSet("Bore")
    for offset in (-9, 0, 9):
        slots.AddVariant(str(offset+9))
        slots.SetVariantSelection(str(offset+9))
        with slots.GetVariantEditContext():
            slider = tilted("Lug", 0, AXIS_MM, "Lug"+str(offset+9))
    slots.SetVariantSelection("9")
    assy.bearing("Slide", base, slider, "X", (0, 0, AXIS_MM), (-30, 30), damping=450., max_force=1.1)
    assy.bearing("Travel", base, rod, "Y", (0, -14.5, AXIS_MM), (0, 50.5), damping=1500., max_force=1.3)
    assy.save(NOTES, REFS)


if __name__ == "__main__":
    build()
