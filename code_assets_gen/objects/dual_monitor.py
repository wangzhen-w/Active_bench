"""Dual 13-inch monitors on a freestanding video rack. Dimensions in millimetres."""

from manifold3d import CrossSection
from pxr import Gf, Sdf, UsdPhysics, UsdShade

from .craft import smooth_turns
from .instrument_parts import Assembly, NOTES, STOCK, bolts, disk, link
from .model import box, face, plate, union


FOLDER = "dual_monitors"
HEIGHT = 765
PITCH = 300


def frame():
    m = link(FOLDER, "Frame", ("Charcoal", "Steel", "Alloy", "Rubber"), brushed=True)
    feet = []
    for i, y in enumerate((-205, 205)):
        for j, x in enumerate((-143, 247)):
            feet.append(disk(x, y, 6, 24, 12))
            m.collider(f"Pad{i}{j}", (x, y, 6), (33, 33, 12), "Rubber")
        foot = plate(52, y, 23, 464, 67, 22, 22, 3)
        m.part(f"Runner{i}", foot, "Charcoal")
        m.convex_collider(f"Runner{i}", foot, "Charcoal")
    m.part("Pads", union(feet), "Rubber")
    bridge = plate(95, 0, 41, 174, 475, 14, 19, 1.5)
    m.part("Ballast", bridge, "Steel")
    m.convex_collider("Ballast", bridge, "Steel")
    bolts(m, "Anchors", [(x, y, 48) for x in (27, 162) for y in (-205, 205)])
    post = plate(127, 0, 327, 64, 91, 558, 10)
    m.part("Mast", post - plate(127, 0, 327, 58, 85, 560, 7), "Charcoal")
    m.convex_collider("Mast", post, "Charcoal")
    brace = plate(127, 0, 625, 53, 358, 38, 7, 2)
    m.part("Crossbar", brace - box(127, 0, 625, 46, 340, 31), "Charcoal")
    m.convex_collider("Crossbar", brace, "Charcoal")
    for i, y in enumerate((-PITCH/2, PITCH/2)):
        tube = plate(127, y, 744, 32, 41, 200, 4, .6)
        m.part(f"Post{i}", tube - box(127, y, 744, 27, 36, 202), "Alloy")
        m.convex_collider(f"Post{i}", tube, "Alloy")
        cap = plate(127, y, 847, 35, 45, 6, 5, 1)
        m.part(f"EndCap{i}", cap, "Charcoal")
        m.convex_collider(f"EndCap{i}", cap, "Charcoal")
    m.export(["Two weighted runners and a hollow pedestal on adjustable rubber feet."] + NOTES, STOCK)


def lift():
    m = link(FOLDER, "Lift", ("Charcoal", "Steel"), brushed=True)
    shell = plate(0, 0, 0, 46, 57, 68, 7, 1.5)
    m.part("Carriage", shell - plate(0, 0, 0, 33, 42, 70, 4), "Charcoal")
    m.convex_collider("Carriage", shell, "Charcoal")
    outer = face(-96, 0, 0, 146, 33, 30, 5, 1)
    sleeve = outer - face(-96, 0, 0, 148, 25, 20, 3)
    m.part("Sleeve", sleeve, "Charcoal")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Wall{i}", (-96, sign*14.5, 0), (146, 4, 20), "Charcoal")
        m.collider(f"Flange{i}", (-96, 0, sign*12.5), (146, 33, 5), "Charcoal")
    bolts(m, "Bolts", [(0, y, 34) for y in (-24, 24)])
    m.export(["A vertical gas-spring carriage with a depth-adjustment sleeve.",
              "The collar uses an outer hull against everything except its own upright."] + NOTES, STOCK)


def spindle():
    m = link(FOLDER, "Arm", ("Charcoal", "Alloy"), brushed=True)
    slide = face(67, 0, 0, 120, 24, 19, 3, .7)
    pivot = disk(0, 0, 0, 11, 23)
    m.part("Slider", slide - pivot, "Alloy")
    m.part("Journal", pivot, "Charcoal")
    m.convex_collider("Slider", slide, "Alloy")
    m.convex_collider("Journal", pivot, "Charcoal")
    smooth_turns(m, "Journal")
    m.export(["Nested extrusion ending at the vertical swivel."] + NOTES, STOCK)


def wallpaper(m, offset):
    """Cut a single original lake panorama at the two panel crops. No overlay on the camera."""
    def area(x, y, w, h):
        return CrossSection.square((w, h), True).translate((x, y))

    def ridge(points):
        return CrossSection([[(-302, -90), (302, -90), *reversed(points)]])

    sky = area(0, 0, 604, 160)
    strokes = [
        ("Mist", sky), ("Rose", area(0, 29, 604, 56)), ("Peach", area(0, 18, 604, 58)),
        ("Sun", CrossSection.circle(19, circular_segments=64).translate((82, 29))),
        ("Blush", ridge([(-302, 3), (-225, 54), (-203, 40), (-154, 56), (-132, 43),
                         (-98, 51), (-60, 26), (-42, 36), (21, 12), (46, 20),
                         (107, 4), (162, 36), (213, 16), (302, 61)])),
        ("Iris", ridge([(-302, 52), (-255, 26), (-209, 32), (-161, 13), (-127, 23),
                        (-96, 11), (-45, 18), (19, -3), (98, 6), (154, 0), (205, 13),
                        (249, 7), (302, 23)])),
        ("Denim", ridge([(-302, 26), (-208, 4), (-115, -5), (-100, 0), (-66, -3),
                         (60, -15), (157, -3), (194, -10), (262, 10), (302, 13)])),
        ("Lagoon", area(0, -53, 604, 78)),
        ("Mist", area(0, -14.7, 604, 1.4)),
        ("Deep", ridge([(-302, -2), (-269, -6), (-233, -20), (-175, -30), (-150, -39),
                        (-105, -48), (-92, -55), (-18, -73), (104, -85), (140, -73),
                        (228, -54), (302, -24)])),
    ]
    for i, width in enumerate((37, 21, 31, 13, 25, 9, 6)):
        strokes.append(("Sun", area(82+(-1)**i*4, -19-5*i, width, 1.6)))
    for x, y, w in ((-145, -30, 32), (-127, -25, 25), (-182, -21, 43),
                    (156, -23, 34), (207, -22, 48), (181, -28, 22), (-9, -42, 64)):
        strokes.append(("Mist", area(x, y, w, .84)))
    for x, height in ((-284, 48), (-262, 62), (-239, 34), (230, 21),
                      (249, 45), (271, 33), (287, 56)):
        y = -44 if x < 0 else -48
        tree = area(x, y, 1.4, height*.8)
        for i, scale in enumerate((.24, .18, .13)):
            base = y + height*(.27+i*.18)
            tree += CrossSection([[(x-height*scale, base), (x+height*scale, base),
                                  (x, base+height*.48)]])
        strokes.append(("Deep", tree))
    # Small sail, hull and reflection on the water.
    strokes.extend([
        ("Sun", CrossSection([[(-56, -23), (-56, 5), (-72, -23)],
                              [(-53, -23), (-40, -23), (-53, 11)]])),
        ("Deep", CrossSection([[(-76, -25), (-69, -30), (-43, -30), (-37, -25)]])),
        ("Mist", area(-56, -34, 25, 1.5)),
    ])
    palette = dict(Mist=(.34, .68, .89), Peach=(1., .63, .40), Sun=(1., .92, .67),
                   Blush=(.75, .29, .26), Iris=(.27, .18, .41), Denim=(.041, .10, .24),
                   Deep=(.008, .025, .069), Lagoon=(.042, .29, .41), Rose=(.90, .50, .46))
    for name, rgb in palette.items():
        m.material(name, tuple(.13*v for v in rgb), .53, 0., 1440)
        surface = UsdShade.Shader.Get(m.looks, f"/Looks/{name}/Surface")
        surface.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb) * .55)
    canvas = area(0, 0, 280, 158)
    for i, (ink, region) in enumerate(reversed(strokes)):
        visible = canvas ^ region.translate((offset, 0))
        if not visible.is_empty():
            solid = visible.extrude(.65).rotate((90, 0, -90)).translate((-33.31, 0, 1))
            m.part(f"Image{i}", solid, ink)
            canvas -= visible
    if not canvas.is_empty():
        raise ValueError("The panorama has a gap in the active area")


def monitor(name, offset):
    m = link(FOLDER, name, ("Charcoal", "Alloy", "Steel", "Rubber", "Ink", "Ivory"), brushed=True)
    housing = face(-27, 0, 0, 14, 292, 176, 6, 1)
    window = box(-33.81, 0, 1, 1, 280, 158)
    cavity = face(-26.5, 0, 0, 9, 287, 171, 4)
    slots = union(face(-21, y, -52, 6, 2.3, 21, 1) for y in range(-98, 99, 7))
    m.part("Bezel", housing - window - cavity - slots, "Charcoal")
    m.part("VentMesh", box(-22.1, 0, -52, .2, 204, 23), "Ink")
    # The soft-touch case and the flush glass share a collision hull.
    m.convex_collider("Housing", housing, "Rubber")
    m.part("PowerDot", face(-34.04, -126, -83, .08, 2.5, 1.8, .8), "Ivory")
    wallpaper(m, offset)
    bracket = face(-18, 0, 0, 4, 88, 86, 7, .8)
    lugs = union(disk(0, 0, z, 11, 5) + box(-8, 0, z, 16, 22, 5) for z in (-14.5, 14.5))
    m.part("VesaPlate", bracket + lugs, "Alloy")
    m.convex_collider("Bracket", bracket, "Alloy")
    m.collider("Hinge", (-2.5, 0, 0), (27, 22, 34), "Alloy")
    m.part("Fasteners", union(disk(0, 0, 0, 3.4, 2, 6).rotate((0, 90, 0)).translate((-15, y, z))
                              for y in (-37.5, 37.5) for z in (-37.5, 37.5)), "Steel")
    m.frame("Top", (-27, 0, 78))
    m.frame("Glass", (-34, 0, 1))
    m.export(["292 × 176 × 14 mm panel with a recessed emissive LCD and 75 mm mount.",
              "The panel is a uniformly grippy outer hull. Vent slots, fasteners and internal wiring are omitted from collision.",
              "The LCD shows a fixed landscape. Emission is tuned for the benchmark indoor lighting."] + NOTES, STOCK)


def build():
    frame()
    lift()
    spindle()
    monitor("Left", PITCH/2)
    monitor("Right", -PITCH/2)
    rack = Assembly(FOLDER, "DualMonitors")
    stand = rack.body("Frame")
    for side, y in (("Left", PITCH/2), ("Right", -PITCH/2)):
        support = rack.body(side+"Lift", (127, y, HEIGHT), source="Lift")
        arm = rack.body(side+"Arm", (-76, y, HEIGHT), source="Arm")
        display = rack.body(side, (-76, y, HEIGHT))
        if side == "Left":
            for name, base, link_prim, origin in (
                ("Clamp", stand, support, (.127, y*.001, HEIGHT*.001)),
                ("Lock", support, arm, (-.203, 0, 0)),
                ("LockAngle", arm, display, (0, 0, 0)),
            ):
                joint = UsdPhysics.FixedJoint.Define(rack.stage, rack.root.GetPath().AppendChild(name))
                joint.CreateBody0Rel().SetTargets([base.GetPath()])
                joint.CreateBody1Rel().SetTargets([link_prim.GetPath()])
                joint.CreateLocalPos0Attr(Gf.Vec3f(*origin))
            continue
        # A preloaded, nearly constant force spring balances all three moving links.
        # The spring is independent of the reference screen's sampled position.
        weight = 9.81 * sum(UsdPhysics.MassAPI(p).GetMassAttr().Get() for p in (display, arm, support))
        # Trim measured under the actual suspended load at the 4 ms physics step.
        preload = weight + .168
        rack.bearing("Height", stand, support, "Z", (127, y, HEIGHT), (-37, 37),
                     stiffness=.035, damping=39., target=1000*preload/.035)
        rack.bearing("Depth", support, arm, "X", (-203, 0, 0), (-36, 36), damping=35.)
        rack.bearing("Swivel", arm, display, "Z", (0, 0, 0), (-13, 13), angular=True, damping=.14)
    rack.save(["Adjustable dual display stand. The left controls are locked, the right slide and swivel have passive damping.",
               "A shallow spring rate plus preload approximates a constant force counterbalance. No alignment drive."], [])


if __name__ == "__main__":
    build()
