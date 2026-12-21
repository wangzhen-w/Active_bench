"""Independent desktop print holders and pan-only LED projector. Original illustrations and dimensions in mm."""

from math import atan2, cos, degrees, radians, sin

from manifold3d import CrossSection, FillRule
from pxr import Gf, UsdGeom, UsdLux

from code_assets_gen.lighting import radiance
from .craft import BEECH, lathe, smooth_turns
from .instrument_parts import Assembly, NOTES, STOCK, bolts, disk, footplate, link
from .model import box, face, plate, rounded, union

FOLDER = "gallery_spotlight"
PRINTS = ("Sailboat", "Mountain", "Balloon")
RADIUS, HEIGHT = 420, 534
PIVOT = 24
PITCH = degrees(atan2(HEIGHT - 54, RADIUS))
APERTURE = 10.5


def painting(m, name):
    """A flush 0.6 mm matte print with one continuous surface across all inks."""
    def poly(*xy):
        return CrossSection([xy], FillRule.EvenOdd)

    def disc(x, y, r):
        return CrossSection.circle(r, circular_segments=56).translate((x, y))

    def bar(x, y, w, h):
        return CrossSection.square((w, h), True).translate((x, y))

    def hill(x, y, w, h):
        return disc(0, 0, 1).scale((w, h)).translate((x, y))

    def cloud(x, y):
        return disc(x, y, 8) + disc(x+8, y-2, 6) + rounded(43, 7, 3).translate((x, y-5))

    if name == "Sailboat":
        sky = "Peach"
        scene = [
            ("Sun", disc(32, 46, 23)),
            ("Denim", poly((-70, -15), (-70, 12), (-51, 19), (21, -15))),
            ("Lagoon", bar(0, -56, 140, 90)),
            ("Midnight", bar(0, 15, 3, 91)),
            ("IvoryPrint", poly((-44, -12), (-4, 53), (-4, -12))),
            ("Poppy", poly((4, -12), (4, 46), (42, -12))),
            ("Poppy", poly((-19, 57), (-1, 61), (-1, 51))),
            ("Midnight", poly((-52, -18), (54, -18), (35, -36), (-37, -36))),
            ("Sun", bar(0, -24, 89, 3)),
            ("Denim", hill(-33, -80, 104, 47)),
            ("Midnight", hill(55, -103, 149, 52)),
            ("IvoryPrint", bar(-28, -47, 35, 3) + bar(24, -66, 44, 3) + bar(-37, -76, 25, 3)),
        ]
    elif name == "Mountain":
        sky = "Azure"
        peaks = poly((-81, -36), (-5, 61), (68, -36))
        snow = poly((-44, 29), (-5, 70), (36, 27), (20, 22), (9, 30), (1, 13), (-15, 29), (-29, 21))
        scene = [
            ("Sun", disc(-41, 48, 18)),
            ("IvoryPrint", cloud(51, 52)),
            ("Lagoon", poly((-70, -49), (50, 29), (80, -9), (79, -67))),
            ("Denim", peaks),
            ("Midnight", poly((-5, 61), (68, -36), (-20, -36), (3, 1))),
            ("IvoryPrint", peaks ^ snow),
            ("Lagoon", hill(-25, -97, 160, 81)),
            ("Pine", hill(56, -94, 141, 65)),
        ]
        for x, y, r in ((-43, -46, 17), (36, -55, 21), (58, -42, 13)):
            tree = poly((x-r, y), (x, y+3*r), (x+r, y))
            scene.append(("Midnight", tree + tree.translate((0, -r)) + bar(x, y-r, 5, 31)))
        scene.append(("Midnight", hill(-33, -91, 130, 24)))
    else:
        sky = "Azure"
        balloon = disc(0, 31, 41) + poly((-36, 11), (36, 11), (11, -21), (-11, -21))
        scene = [
            ("IvoryPrint", cloud(-50, -8) + cloud(47, 12)),
            ("Poppy", balloon),
            ("Sun", balloon ^ hill(0, 21, 23, 51)),
            ("Midnight", bar(-8, -24, 2, 12) + bar(8, -24, 2, 12) + bar(0, -34, 21, 12)),
            ("Peach", hill(-63, -113, 131, 76)),
            ("Terra", hill(59, -105, 142, 57)),
            ("Poppy", hill(-32, -127, 104, 62)),
        ]

    canvas = bar(0, 0, 132, 174)
    for index, (colour, drawing) in enumerate(reversed(scene)):
        stroke = canvas ^ drawing
        canvas -= drawing
        m.part(f"Ink{index}", stroke.extrude(.6).rotate((90, 0, -90)).translate((.6, 0, 0)), colour, "Print")
    m.part("Sky", canvas.extrude(.6).rotate((90, 0, -90)).translate((.6, 0, 0)), sky, "Print")


def display(art):
    m = link(FOLDER, art, ("Alloy", "Charcoal", "Steel", "Brass", "Rubber"), brushed=True)
    m.material("Walnut", (.19, .074, .029), .49, 0, 700, (.55, .36))
    m.material("Back", (.14, .12, .09), .73, 0, 380)
    m.finish(["Walnut"], tile_mm=100, pattern="wood")
    for name, rgb in {
        "Peach": (.96, .42, .23), "Azure": (.19, .55, .69), "Sun": (.98, .62, .055),
        "IvoryPrint": (.95, .89, .73), "Midnight": (.012, .033, .084), "Pine": (.014, .16, .12),
        "Lagoon": (.025, .36, .37), "Poppy": (.82, .047, .023), "Denim": (.047, .16, .34),
        "Terra": (.55, .13, .054),
    }.items():
        m.material(name, rgb, .76, 0, 890)
    # Ballasted desk sign holder. Only the four rubber pads touch the tabletop.
    footplate(m, 128, 122, 11, "Steel", x=9)
    cap = plate(9, 0, 13, 128, 122, 4, 8, 1)
    m.part("Top", cap, "Charcoal")
    m.convex_collider("Top", cap, "Charcoal")
    flange = plate(27, 0, 18, 45, 63, 6, 6, 1)
    m.part("Flange", flange, "Alloy")
    m.convex_collider("Flange", flange, "Alloy")
    bolts(m, "Screws", [(x, y, 21) for x in (13, 41) for y in (-23, 23)])

    # The telescopic tube, collar, stem and print clamp share the same rigid
    # body once tightened. Their faces meet at z=21,285,309 and x=12,17.
    lower = plate(27, 0, 153, 26, 27, 264, 4)
    m.part("Upright", lower - plate(27, 0, 153, 22, 23, 266, 3), "Charcoal")
    m.convex_collider("Upright", lower, "Charcoal")
    collar = plate(27, 0, 297, 31, 32, 24, 5, 1)
    m.part("Clamp", collar, "Charcoal")
    m.convex_collider("Clamp", collar, "Charcoal")
    lock = disk(0, 0, 0, 7, 9).rotate((0, 90, 0)).translate((7, 0, 297))
    m.part("Thumbscrew", lock, "Brass")
    m.convex_collider("Thumbscrew", lock, "Brass")
    stem = plate(27, 0, 435, 20, 21, 252, 3)
    m.part("Stem", stem - plate(27, 0, 435, 16, 17, 254, 2), "Alloy")
    m.convex_collider("Stem", stem, "Alloy")
    clamp = face(14.5, 0, HEIGHT, 5, 76, 48, 4)
    m.part("Bracket", clamp, "Charcoal")
    m.convex_collider("Bracket", clamp, "Charcoal")

    m.frame("Print", (0, 0, HEIGHT))
    blank = face(4.5, 0, 0, 15, 166, 208, 5, 1)
    bezel = blank - box(0, 0, 0, 36, 148, 190)
    mat = box(.3, 0, 0, .6, 148, 190) - box(.3, 0, 0, 2, 132, 174)
    m.part("Frame", bezel, "Walnut", "Print")
    m.part("Backing", box(6.3, 0, 0, 11.4, 148, 190), "Back", "Print")
    m.part("Mat", mat, "IvoryPrint", "Print")
    m.convex_collider("Frame", blank, "Walnut", "Print")
    painting(m, art)
    m.export(NOTES + ["Freestanding weighted poster holder with two hollow aluminium sections, "
                      "a locked height collar and a rear clamp attached to the frame backing. "
                      "Closed hulls approximate plugged tubes and the shallow 3 mm frame recess. "
                      "Backboard and stained hardwood use estimated bulk densities. The original "
                      "illustration forms one flush layer of equal-density ink."], STOCK + [BEECH])


def base():
    m = link(FOLDER, "Frame", ("Steel", "Charcoal", "Rubber", "Brass"), brushed=True)
    for i, (x, y) in enumerate(((-53, -45), (-53, 45), (53, -45), (53, 45))):
        pad = disk(x, y, 1.5, 12, 3)
        m.part(f"Pad{i}", pad, "Rubber")
        m.convex_collider(f"Pad{i}", pad, "Rubber")
    ballast = disk(0, 0, 7.5, 85, 9, 96)
    cover = lathe([(8.3, 12), (85, 12), (85, 16), (83, 19), (69, 23), (8.3, 23)])
    ring = lathe([(83, 12), (85.2, 12), (85.2, 14), (83, 14)])
    m.part("Ballast", ballast, "Steel")
    m.part("Case", cover - ring, "Charcoal")
    m.part("Trim", ring, "Brass")
    m.convex_collider("Ballast", ballast, "Steel")
    m.convex_collider("Case", cover, "Charcoal")
    smooth_turns(m, "Ballast", "Case", "Trim")
    m.export(NOTES + ["Low plinth with integral steel ballast and a covered pan bearing."], STOCK)


def head():
    m = link(FOLDER, "Head", ("Steel", "Charcoal", "Brass", "Ochre", "Rubber", "Ivory"), brushed=True)
    m.material("Baffle", (.003, .003, .003), .91, 0, 1160)
    centre = (0, 0, 54-PIVOT)

    def barrel(shape):
        return shape.rotate((0, 90-PITCH, 0)).translate(centre)

    spindle = disk(0, 0, -5.5, 8, 11)
    pan = disk(0, 0, 3, 45, 6, 80)
    m.part("Spindle", spindle, "Steel")
    m.part("Turntable", pan, "Charcoal")
    m.convex_collider("Turntable", pan, "Charcoal")
    # The emitting chip sits on the pan axis. A blackened tube and its real
    # 21 mm exit aperture shape the beam and turn with the handle.
    body = barrel(lathe([(0, -10), (18, -10), (22, -6), (22, 66), (26, 71),
                         (26, 129), (24, 131), (0, 131)]))
    opening = barrel(disk(0, 0, 67, APERTURE, 146))
    cavity = barrel(disk(0, 0, 68, 19, 150))
    m.part("Housing", body - cavity, "Charcoal")
    m.part("LightTrap", (body ^ cavity) - opening, "Baffle")
    m.convex_collider("Housing", body, "Charcoal")
    ring = lathe([(APERTURE, 131), (24, 131), (26, 133), (26, 138), (24, 140), (APERTURE, 140)])
    m.part("Rim", barrel(ring), "Brass")
    m.convex_collider("Rim", barrel(ring), "Brass")
    bands = union(lathe([(22, z), (23.5, z), (23.5, z+3), (22, z+3)]) for z in (35, 42, 49, 56))
    foot = plate(8, 0, 14, 35, 30, 16, 6)
    m.part("Foot", foot - body, "Charcoal")
    m.convex_collider("Foot", foot - body, "Charcoal")

    # The centre of the yellow handle is directly over the vertical spindle.
    neck = plate(-8, 0, 61, 22, 17, 38, 5) - body
    grip = plate(0, 0, 100, 44, 22, 40, 5, 2) - body
    m.part("Fins", barrel(bands) - grip, "Charcoal")
    m.part("Neck", neck, "Charcoal")
    m.part("Handle", grip, "Ochre")
    m.convex_collider("Neck", neck, "Charcoal")
    m.convex_collider("Handle", grip, "Ochre")
    for sign in (-1, 1):
        name = "LeftPad" if sign > 0 else "RightPad"
        pad = plate(0, 0, 0, 30, 31, 1.5, 3, .3).rotate((90, 0, 0)).translate((0, sign*11.75, 100))
        m.part(name, pad, "Rubber")
        m.collider(name, (0, sign*11.75, 100), (30, 1.5, 31), "Rubber")
    stripe = rounded(19, 4, 1).extrude(.15).translate((0, 0, 120))
    m.part("Stripe", stripe, "Ivory")
    lamp = UsdLux.SphereLight.Define(m.geometry, "/Head/Emitter")
    lamp.AddTranslateOp().Set(Gf.Vec3d(*centre)*.001)
    lamp.AddRotateYOp().Set(-90-PITCH)
    lamp.CreateRadiusAttr(.002)
    radiance(lamp, 280_000_000, 3900)
    smooth_turns(m, "Housing", "Turntable", "Handle", "Rim", "Fins")
    m.export(NOTES + ["Estimated LED radiance at a 2 mm source behind a 140 mm blackened snoot. "
                      "Aperture and light share the pan bearing. No commanded drive, detents or aim assist. "
                      "Contact hulls bridge the shallow fins and treat the front glass as sealed."], STOCK)


def build():
    for art in PRINTS:
        display(art)
    base()
    head()
    kit = Assembly(FOLDER, "Gallery")
    frame = kit.body("Frame")
    projector = kit.body("Head", (0, 0, PIVOT))
    for art, yaw in zip(PRINTS, (25, 0, -25), strict=True):
        x, y = RADIUS * cos(radians(yaw)), RADIUS * sin(radians(yaw))
        stand = kit.body(art, (x, y, 0))
        UsdGeom.XformCommonAPI(stand).SetRotate(Gf.Vec3f(0, 0, yaw))
    kit.bearing("Pan", frame, projector, "Z", (0, 0, PIVOT), (-38, 38), angular=True,
                damping=.42, max_force=.026)
    kit.save(["All three stands and the spotlight base rest independently on the desk. The projector "
              "pans about vertical through 76 degrees at fixed elevation. Bearing resistance is "
              "approximated by a 0.42 N m s/rad damper capped at 0.026 N m."], [])


if __name__ == "__main__":
    build()
