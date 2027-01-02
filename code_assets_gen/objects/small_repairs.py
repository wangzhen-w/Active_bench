"""Tailoring shears, a loose hex nut, folded wool and a switched pocket torch."""

from math import cos, pi, sin

from manifold3d import CrossSection, FillRule, Manifold, Mesh64
import numpy as np
from pxr import Gf, Sdf, UsdLux

from code_assets_gen.lighting import radiance
from .craft import ALUMINIUM, ESTIMATES, STEEL, annular_contacts, disk, lathe, rgb, smooth_turns, text_solid
from .instrument_parts import Assembly
from .model import Model, box, plate, shaft, union
from .sewing_machine import sewing_machine
from . import tailoring

SHEARS = ("https://www.cutexsewingsupplies.com/products/"
          "dragonfly-11-1-2-tailoring-scissors-dressmaker-shears-a-280")
HEX_NUT = "https://www.metric-threaded.com/details/item?itemID=9349008100"
THREAD = ("M8 x 1 right-hand fine thread. Truncated flanks and running clearance approximate the thread. "
          "The collision surface follows the helix in short convex sections. No joint attaches the nut to the stud.")
THICKNESS = 4.2
SEAT = 2 * THICKNESS


def spiral(profile, start, turns, segments):
    """Sweep an axial profile one millimetre per revolution about local Z."""
    t = np.linspace(0., turns, segments * turns + 1)[:, None]
    radius, height = np.asarray(profile).T
    return np.stack([np.cos(2*pi*t)*radius, np.sin(2*pi*t)*radius, start+t+height], -1)


def thread(m, start, turns, *, female=False):
    if female:
        profile = [(-.44, -.071), (.10, -.38), (.10, .38), (-.44, .071)]
        contact = [(-.38, -.058), (.08, -.30), (.08, .30), (-.38, .058)]
    else:
        profile = [(-.66, -.414), (0., -.05), (0., .05), (-.66, .414)]
        contact = [(-.67, -.344), (-.02, -.052), (-.02, .052), (-.67, .344)]
    # Standard truncated V profiles measured radially from the nominal 4 mm radius.
    profile = [(4. + dr, z) for dr, z in profile]
    contact = [(4. + dr, z) for dr, z in contact]
    points = spiral(profile, start, turns, 64).reshape(-1, 3)
    i = np.arange(len(points)-4)
    j = i+1-4*(i%4 == 3)
    caps = np.array([[0, 1, 2], [0, 2, 3]])
    faces = np.vstack([np.c_[i, i+4, j], np.c_[j, i+4, j+4], caps, caps[:, ::-1]+len(points)-4])
    m.part("Thread", Manifold(Mesh64(points, faces.astype(np.uint64))), "Steel")
    segments = spiral(contact, start, turns, 20)
    for k in range(len(segments)-1):
        section = Manifold.hull_points(segments[k:k+2].reshape(-1, 3))
        m.convex_collider(f"Flight{k}", section, "Steel", cook_scale=32., contact_offset_mm=.012)


def pivot_nut():
    m = Model("pivot_nut", "PivotNut")
    m.material("Steel", rgb("76787b"), .42, .66, 7830., (.24, .17), .015)
    m.material("Oxide", rgb("22252a"), .68, .33, 7830., (.63, .46), .015)
    m.finish(["Steel", "Oxide"], tile_mm=29, pattern="brushed")
    # The end chamfers are turned after the hexagon is formed. Their intersections
    # with the faces are curved. The flats are parallel to X at zero yaw.
    angles = np.arange(6) * pi / 3
    corners = 6.5/cos(pi/6) * np.c_[np.cos(angles), np.sin(angles)]
    stock = CrossSection([corners]).extrude(6.5)
    blank = lathe([(4.51, 0.), (6.17, 0.), (7.64, .85), (7.64, 5.65), (6.17, 6.5),
                   (4.51, 6.5), (4.10, 6.09), (4.10, .41)], 120)
    m.part("Hex", stock ^ blank.rotate((0., 0., 1.5)), "Oxide")
    thread(m, .46, 5, female=True)
    smooth_turns(m, "Hex", "Thread")
    # Keep the uninterrupted middle of each flat available to the fingertip.
    for i, (a, b) in enumerate(zip(corners, np.roll(corners, -1, axis=0))):
        u, v = 4.105/6.5 * np.array((a, b))
        band = CrossSection([[u, a, b, v]]).extrude(5.0).translate((0, 0, .75))
        end = CrossSection([[u, a*.82, b*.82, v]]).extrude(6.5)
        m.convex_collider(f"Flat{i}", Manifold.batch_hull([band, end]), "Oxide")
    m.export(["13 mm across flats, 6.5 mm thick. The satin black oxide finish has negligible thickness.",
              THREAD, ESTIMATES], [HEX_NUT, STEEL])


def eye(m, upper, blade):
    """An oval moulded finger bow surrounding the steel tang, with a soft liner."""
    if upper:
        centre, angle, a, b = (-80, -21), 2, 46, 24
        root = [(-31, -6), (-48, -7), (-39, -30), (-29, -21), (-23, -14), (-20, -11)]
    else:
        centre, angle, a, b = (-62, 41), -30, 31, 25
        root = [(-34, 9), (-65, 22), (-43, 43), (-24, 20), (-18, 17), (-17, 12)]
    m.material("Grip", rgb("8e2532"), .29, .09, 1270, (.88, .63), .03)
    m.material("Liner", rgb("211d21"), .64, 0., 1070, (.97, .69), .03)
    m.finish(["Grip", "Liner"], tile_mm=29)
    m.gloss(["Grip"], roughness=.23)
    z = .10 if upper else 0.
    outer = CrossSection.circle(1., 96).scale((a, b))
    outer = outer.rotate(angle).translate(centre)
    outer = (outer + CrossSection([root], FillRule.EvenOdd)).offset(3.).offset(-3.)
    inner = CrossSection.circle(1., 96).scale((a-10., b-9.)).rotate(angle).translate(centre)
    middle = inner.offset(2.2)
    bow = ((outer.offset(-2.3).extrude(12.) + outer.offset(-.75).extrude(10.).translate((0, 0, 1.)))
           + outer.extrude(7.).translate((0, 0, 2.5)))
    bow = bow.translate((0, 0, z))
    clip = middle.extrude(16.).translate((0, 0, -1.))
    m.part("Bow", (bow-clip)-blade, "Grip")
    lining = (middle-inner).extrude(12.).translate((0, 0, z))
    m.part("Insert", lining, "Liner")
    # A hollow grip with an unobstructed eye. Short segments follow the outline.
    t = np.arange(21)*pi/10
    for i, (ta, tb) in enumerate(zip(t, t[1:])):
        points = [(u*cos(v), w*sin(v)) for u, w, v in
                  [(a-10, b-9, ta), (a-1.2, b-1.2, ta), (a-1.2, b-1.2, tb), (a-10, b-9, tb)]]
        sector = CrossSection([points]).rotate(angle).translate(centre)
        m.convex_collider(f"Grip{i}", sector.extrude(12.).translate((0, 0, z)), "Grip")
    m.convex_collider("Heel", CrossSection([root], FillRule.EvenOdd).extrude(10.).translate((0, 0, 1.+z)), "Grip")


def half(upper):
    """Two free blades with a lapped joint. Their cutting faces meet at z=4.2 mm."""
    m = Model("shear_blade" if upper else "shear_pivot", "TopBlade" if upper else "PivotBlade")
    m.material("Steel", rgb("b5bbc0"), .34, .84, 7780., (.24, .17), .015)
    m.material("Stock", rgb("bbc2c7"), .31, .93, 7780., (.39, .26), .015)
    m.finish(["Steel", "Stock"], tile_mm=108, pattern="brushed")
    m.coating("Edge", rgb("e1e4e6"), .16, .98)
    m.coating("Etch", rgb("434648"), .48)
    low = THICKNESS if upper else 0.
    top = low + THICKNESS
    tang = [(-39, -23), (-19, -16), (0, -13), (12, -4), (5, 10),
            (-13, 4), (-29, -5), (-42, -10)]
    outline = [(0, -13), (24, -7), (152, 18), (153, 19), (145, 22),
               (105, 25), (48, 21), (0, 14)]
    if not upper:
        tang = [(x, -y) for x, y in tang[::-1]]
        outline = [(x, -y) for x, y in outline[::-1]]
    # Drill the top blade for the shoulder, preserving flat bearing lands both sides.
    blank = CrossSection([outline]) + CrossSection([tang]) + CrossSection.circle(14, 96)
    blank = blank.offset(1.4).offset(-1.4)
    flat = blank.extrude(THICKNESS).translate((0, 0, low))
    if upper:
        bore = lathe([(0, 4.), (4.87, 4.), (4.54, 4.5), (4.54, 8.1), (4.87, 8.6), (0, 8.6)])
        flat -= bore
        # Grind the relief at the cutting edge, leaving a bright bevel.
        line = ((24., -7.), (152., 18.))
        angle = np.degrees(np.arctan2(25., 128.))
        wedge = CrossSection([[(-1., 2.8), (3., 8.4), (-1., 8.4)]]).extrude(131.)
        wedge = wedge.rotate((90, 0, 90)).rotate((0, 0, angle)).translate((*line[0], 0.))
        flat -= wedge
        m.detail("Polish", (wedge.translate((0., 0., -.05)) ^ flat).translate((0., 0., .01)), "Edge", angle=0)
    m.part("Blade", flat, "Stock")
    eye(m, upper, flat)
    if upper:
        m.detail("Mark", text_solid("FORGED    280", 3.7, .015).rotate((0, 0, 7.))
                 .translate((40., 7., SEAT+.005)), "Etch")
        hole = 4.58
        annular_contacts(m, "Bore", hole, 14., low, top, "Stock", n=22)
    else:
        m.convex_collider("Pivot", disk(0, 0, 2.1, 14., THICKNESS, 40), "Stock")
        pin = lathe([(0., 4.2), (4.32, 4.2), (4.32, 7.95), (3.34, 7.95),
                     (3.34, 12.9), (2.76, 13.5), (0., 13.5)])
        m.part("Stud", pin, "Steel")
        m.convex_collider("Shoulder", disk(0, 0, 6.075, 4.31, 3.75, 40), "Steel")
        core = lathe([(0., 7.95), (3.32, 7.95), (3.32, 12.9), (2.74, 13.5), (0., 13.5)], 32)
        m.convex_collider("Core", core, "Steel", cook_scale=16., contact_offset_mm=.012)
        thread(m, SEAT-.04, 3)
        smooth_turns(m, "Stud", "Thread")
    sign = 1 if upper else -1
    toe = CrossSection([[(x, sign*y) for x, y in [(13, -8), (152,18), (145,22), (105,25), (48,21), (13,15)]]], FillRule.EvenOdd)
    m.convex_collider("Blade", toe.hull().extrude(THICKNESS).translate((0, 0, low)), "Stock")
    neck = [(-39, -23), (-12, -13), (-12, 3), (-42, -10)]
    shank = CrossSection([[(x, sign*y) for x, y in neck]], FillRule.EvenOdd)
    m.convex_collider("Neck", shank.hull().extrude(THICKNESS).translate((0, 0, low)), "Stock")
    m.frame("Seat", (0., 0., SEAT))
    m.export(["280 mm bent dressmaking shears. Estimated grip density includes the moulded liner.",
              "The pivot bolt is captured in the lower blade. The upper blade is free to rotate on the shoulder.",
              "Contact hulls omit fine grinding and grip rounding.", THREAD, ESTIMATES], [SHEARS, STEEL])


def penlight():
    folder = "inspection_torch"
    m = Model(folder+"/Barrel", "Barrel")
    m.material("Alloy", rgb("30363b"), .34, .65, 1350., (.65, .45))
    m.material("Grip", rgb("202328"), .64, 0., 1110., (.9, .71))
    m.coating("Rim", rgb("b0b7bb"), .21, .88)
    m.coating("Ink", rgb("ddd9d1"), .54)
    led = m.coating("Lamp", rgb("f3dc87"), .19)
    led.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.))
    m.finish(["Grip", "Alloy"], tile_mm=32)
    # The anti-roll ends rest on their broad opposing flats.
    for name, x, length in (("Tail", -48., 16.), ("Bezel", 44., 24.)):
        block = disk(0, 0, 0, 15/cos(pi/8), length, 8).rotate((0, 0, 22.5))
        block = block.rotate((0, 90, 0)).translate((x, 0, 0))
        m.part(name, block, "Alloy")
        m.convex_collider(name, block, "Alloy")
    barrel = shaft(-4., 0, 0, 12.3, 72.)
    m.part("Grip", barrel-disk(22, 0, 13., 7.42, 10), "Grip")
    m.convex_collider("Grip", shaft(-4., 0, 0, 12.55, 72.), "Grip")
    smooth_turns(m, "Grip")
    for i, x in enumerate((-50., -44., 35., 39., 43., 47.)):
        band = disk(0, 0, 0, 15.16/cos(pi/8), 1., 8).rotate((0, 0, 22.5))
        m.detail(f"Rib{i}", band.rotate((0, 90, 0)).translate((x, 0, 0)), "Alloy")
    m.detail("Grooves", union(shaft(x, 0, 0, 12.59, .71) for x in range(-36, 14, 3)), "Grip")
    m.detail("Collar", lathe([(7.35, 8.), (8.3, 8.), (8.3, 12.2), (7.9, 12.6), (7.35, 12.6)])
             .translate((22., 0., 0.)), "Alloy")
    m.detail("SwitchTrim", (disk(22., 0., 12.66, 7.91, .14) - disk(22., 0., 12.66, 7.31, .4)), "Rim")
    m.detail("Stamp", text_solid("L8", 4.8, .04).translate((-53, 0, 15)), "Ink")
    m.detail("Gasket", shaft(56.4, 0, 0, 14.2, .8), "Grip")
    m.detail("Reflector", lathe([(0., 56.8), (13.6, 56.8), (13.6, 58.9),
                                  (12.8, 59.2), (12.0, 59.2), (5., 57.2), (0., 57.2)])
             .rotate((0, 90, 0)), "Rim")
    m.detail("Lens", shaft(57.45, 0, 0, 4.3, .50), "Ink")
    m.detail("LED", shaft(57.82, 0, 0, 2., .24), "Lamp")
    m.detail("Boot", shaft(-56.5, 0, 0, 11.4, 1.), "Grip")
    light = UsdLux.DiskLight.Define(m.geometry, "/Barrel/Beam")
    light.AddTranslateOp().Set((.0594, 0, 0))
    light.AddRotateYOp().Set(-90.)
    light.CreateRadiusAttr(.00155)
    radiance(light, 0., 5000, visible=False)
    shaping = UsdLux.ShapingAPI.Apply(light.GetPrim())
    shaping.CreateShapingConeAngleAttr(33.)
    shaping.CreateShapingConeSoftnessAttr(.5)
    m.export(["Battery and optics included in effective bulk density. The two octagonal ends have 30 mm flats.",
              "The unlit 3.1 mm source models the focus of a reflector with a 33 degree half-cone.",
              ESTIMATES], [ALUMINIUM])
    m = Model(folder+"/Switch", "Switch")
    m.material("Silicone", rgb("e16c24"), .49, 0., 1330., (.77, .54), .015)
    m.coating("Ink", rgb("fdf6e8"), .55)
    m.finish(["Silicone"], tile_mm=25)
    button = lathe([(0., -3.), (7., -3.), (7., 2.2), (6.78, 2.67), (5.86, 3.), (0., 3.)])
    m.part("Button", button, "Silicone")
    m.convex_collider("Button", button, "Silicone")
    smooth_turns(m, "Button")
    icon = disk(0, 0, 3.026, 3.51, .05) - disk(0, 0, 3., 2.72, .2) - box(0, 3., 3., 2.72, 4.7, .22)
    m.detail("Power", (icon + plate(0, 2.3, 3.026, .93, 4.2, .05, .41)).rotate((0, 0, -90)), "Ink")
    m.export(["Spring return button. The diaphragm is approximated by a short linear spring.", ESTIMATES], [])
    assy = Assembly(folder, "Flashlight")
    barrel = assy.body("Barrel")
    position = (22., 0., 13.1)
    key = assy.body("Switch", position)
    assy.bearing("Return", barrel, key, "Z", position, (-2.9, 0), stiffness=540., damping=1.9, target=.22)
    assy.save(["Short press to toggle, unlit at rest."], [ALUMINIUM])


def build():
    pivot_nut()
    half(False)
    half(True)
    tailoring.build()
    penlight()
    sewing_machine()


if __name__ == "__main__":
    build()
