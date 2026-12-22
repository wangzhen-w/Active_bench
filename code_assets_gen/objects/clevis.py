"""A captive locating pin, two fixed cheeks and a transverse sliding lug."""

from math import cos, pi, radians, sin

from manifold3d import CrossSection
from pxr import Gf, Sdf, UsdGeom, UsdShade

from .craft import disk, lathe, slot_screws, smooth_turns, text_solid
from .instrument_parts import Assembly, STOCK, link, prism
from .model import box, plate, union
from .trim import place, ring, screws, surround

FOLDER = "clevis_fixture"
AXIS_MM = 163
SLOPE_DEG = 55
SLOPE = radians(SLOPE_DEG)
REFS = ["https://www.iso.org/standard/7178.html", *STOCK]
NOTES = [
    "Original table fixture with a nominal 12 mm captive locating pin. ISO 2341 is a size reference only.",
    "Two passive linear bearings constrain the slide and pin. The pin and lug have independent contact geometry.",
    "A steady cool-white pilot light shines through a frosted acrylic core in the steel locating pin.",
    "A 55-degree inclined crosshead sits on a level base. Both vertical posts are cut flush under its saddle.",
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

    base = upright(plate(0, 0, 7, 200, 206, 10, 8, .9))
    cuts, fasteners = slot_screws([(x, y, 12) for x in (-88, 88) for y in (-91, 91)], 3)
    m.part("Footplate", base-upright(cuts), "Iron")
    m.part("Hardware", upright(fasteners), "Steel")
    m.convex_collider("Footplate", base, "Iron")
    for i, (x, y) in enumerate(((-80, -79), (80, -79), (-80, 79), (80, 79))):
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
    # Stop the shoes at ±30 mm while clearing the upright grip, which
    # dips below the outrigger in this inclined guide frame.
    for i, sign in enumerate((-1, 1)):
        prism(m, f"Stop{i}", (sign*85, 0, AXIS_MM-37), (6, 24, 36), "Ultramarine", 1)
    m.part("Badge", upright(text_solid("12 mm", 6).translate((44, -88, 12))), "Alloy")
    m.detail("DeckLip", upright(surround(193, 199, 5.5, 1., .18).translate((0, 0, 12))), "Steel")
    m.detail("StampLine", upright(surround(47, 14, 3.2, .84, .14).translate((44, -88, 12))), "Alloy")
    m.detail("Stamp", upright(text_solid("CJ 12     /     FIXTURE", 4.8).translate((-45, -88, 12))), "Alloy")
    for i, sign in enumerate((-1, 1)):
        side = "y" if sign == 1 else "-y"
        xyz = (0, 30*sign, AXIS_MM)
        m.detail(f"BushingSeat{i}", place(ring(13.2, 2.19, .35), xyz, side), "Steel")
        m.detail(f"BushingRelief{i}", place(ring(10.45, .46, .13), xyz, side), "Ink")
        screws(m, f"FaceBolts{i}", [(x, 30*sign, AXIS_MM+z)
                                     for x in (-19, 19) for z in (-16, 16)], "Steel", "Ink", side=side)
        joint = surround(31, 27, 4.5, 1.45, .66).translate((sign*58, 65*sin(SLOPE), 12))
        m.detail(f"RiserSeat{i}", upright(joint), "Steel")
    screws(m, "SaddleBolts", [(x, y, AXIS_MM-55) for x in (-57, 57) for y in (-21, 21)],
           "Steel", "Ink", radius=3.4)
    smooth_turns(m, "Footplate", "Hardware", "Rail")
    m.export(NOTES + ["Metal guide bushings use 16 sectors around the open throats."], REFS)


def handle(m, x, y, start, tint, label):
    """A horizontal outrigger lets the operator stay out of the sight line."""
    # The bar follows the bearing. The pull and its pads stand upright.
    edge = x - 13 if x > 0 else x + 13
    prism(m, "Arm", ((start+edge)/2, y, 0), (abs(edge-start), 12, 10), "Alloy", 2., .7)

    def upright(part):
        return part.rotate((-SLOPE_DEG, 0, 0)).translate((x, y, 0))

    grip = upright(plate(0, 0, 12, 26, 28, 46, 3, 1.))
    m.part("Grip", grip, tint)
    m.convex_collider("Grip", grip, tint)
    # Flat adhesive pads. Orient the contact boxes with the handle so that
    # the jaws meet the two 1.4 mm strips on their actual outer planes.
    for i, s in enumerate((-1, 1)):
        size = (1.4, 21, 24)
        centre = (x + s*13.7, y + 20*sin(SLOPE), 20*cos(SLOPE))
        m.part(f"Pad{i}", upright(box(s*13.7, 0, 20, *size)), "Rubber")
        m.collider(f"Pad{i}", centre, size, "Rubber", angles=(-SLOPE_DEG, 0, 0))
    m.part("Label", upright(text_solid(label, 6).rotate((0, 0, 180)).translate((0, 0, 35))), "Ivory")
    m.detail("GripTrim", upright(surround(26.54, 28.54, 3.27, .33, 1.1).translate((0, 0, 4))), "Alloy")
    m.detail("BadgeLip", upright(surround(22.1, 23.7, 2.3, .71).translate((0, 0, 35))), "Rubber")
    m.detail("ThumbRibs", upright(union(box(s*14.4, 0, z, .36, 17., .88)
                                        for s in (-1, 1) for z in range(11, 32, 4))), "Rubber")
    smooth_turns(m, "Grip", "Arm")
    m.frame("Handle", (x, y + 22*sin(SLOPE), 22*cos(SLOPE)))


def tongue(dx):
    m = link(FOLDER, "Lug"+str(dx+9), ("Alloy", "Amber", "Brass", "Rubber", "Charcoal", "Ivory"), brushed=True)
    bush(m, "Tongue", (0, 0, 0), 104, 23, 8., "Charcoal", dx)
    # The dark slide masks the illuminated tip until the bores overlap.
    enamel = disk(0, 0, 0, 10.7, .1) - disk(0, 0, 0, 8.05, .3)
    m.part("Witness", enamel.rotate((90, 0, 0)).translate((dx, 11.55, 0)), "Charcoal")
    m.frame("Bore", (dx, 0, 0))
    # Narrow shoes straddle the guide. All three bores have the same outer silhouette.
    for i, y in enumerate((-9, 9)):
        prism(m, f"Shoe{i}", (0, y, -26.9), (104, 5.0, 7.8), "Alloy", 1.)
    handle(m, 124, 0, 52, "Amber", "EYE")
    m.export(NOTES + [f"The 16 mm bore is offset {dx} mm from the lug centre."], REFS)


def pin():
    m = link(FOLDER, "Pin", ("Steel", "Rubber", "Ultramarine", "Alloy", "Ivory"), brushed=True)
    # A diffusing light guide fills the tube including the front face.
    # The emission stays constant. The sliding lug physically occludes it.
    m.material("Frosted", (.8, .94, 1.), .58, 0, 1180)
    source = UsdShade.Shader.Get(m.looks, "/Looks/Frosted/Surface")
    source.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(.68, 1.4, 1.75))
    # Use the same polygon for the bore and the mating acrylic cylinder.
    segments = 80
    rod = lathe([(4.3, -89), (6, -89), (6, -1.4), (4.6, 0), (4.3, 0)], segments=segments).rotate((-90, 0, 0))
    light = disk(0, 0, 0, 4.3, 89, segments=segments).rotate((-90, 0, 0)).translate((0, -44.5, 0))
    m.part("Pin", rod, "Steel")
    m.part("LightPipe", light, "Frosted")
    m.convex_collider("Pin", rod, "Steel")
    m.material("Blue", (.025, .115, .385), .41, 0, 1040, (.47, .34))
    knob = plate(0, -101, 0, 27, 24, 30, 4, 1)
    m.part("Knob", knob, "Blue")
    smooth_turns(m, "Knob", "Pin")
    m.convex_collider("Knob", knob, "Blue")
    handle(m, -168, -101, -13.5, "Blue", "PIN")
    m.export(NOTES + [
        "Steel pin, 1.4 mm end chamfer. The acrylic infill shares its enclosing contact hull.",
        "PMMA density estimated at 1180 kg/m3. Only the flush end is exposed. The LED and wiring are implicit.",
    ], REFS)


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
    rod = tilted("Pin", -14.5, AXIS_MM)
    slots = assy.root.GetVariantSets().AddVariantSet("Bore")
    for offset in (-9, 0, 9):
        slots.AddVariant(str(offset+9))
        slots.SetVariantSelection(str(offset+9))
        with slots.GetVariantEditContext():
            slider = tilted("Lug", 0, AXIS_MM, "Lug"+str(offset+9))
    slots.SetVariantSelection("9")
    assy.bearing("Slide", base, slider, "X", (0, 0, AXIS_MM), (-30, 30), damping=450., max_force=1.1)
    assy.bearing("Travel", base, rod, "Y", (0, -14.5, AXIS_MM), (0, 50.5), damping=5000., max_force=1.8)
    assy.save(NOTES, REFS)


if __name__ == "__main__":
    build()
