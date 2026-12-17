"""Desktop monitor, compact keyboard and a jointed low voltage power lead.

Product coordinates in mm, facing -X. The underside connectors share a sloping
mounting rail. +X in the plug frame points from the strain relief to the tip.
"""

from math import cos, radians, sin

from manifold3d import Manifold
import numpy as np
from pxr import Gf, UsdGeom, UsdPhysics

from .craft import ABS, ALUMINIUM, BEECH, ESTIMATES, disk, text_solid
from .instrument_parts import Assembly
from .model import Model, box, face, plate, shaft, union

SOURCES = [ABS, ALUMINIUM, BEECH]
NOTES = [
    ESTIMATES, "Original 16:9 desktop display. The pedestal is bolted to the raised shelf.",
    "The rail has a proprietary low voltage two-contact inlet and two unused signal ports.",
    "The sprung contacts use compliant contact surfaces. No electrical behaviour is modelled.",
    "Data port cavities are blind at the inner connector. Fine surface details share a collision envelope.",
]
RAIL = (-78., 0., 175.)
TILT = -50.
BAYS = (54., 97., 140.)
LEAD = "monitor_lead"


def _paint(m):
    m.material("Shell", (.039, .050, .068), .39, .05, 1050, (.52, .38))
    m.material("Ink", (.009, .013, .021), .45, .03, 1090, (.47, .36))
    m.material("Pearl", (.71, .74, .77), .37, .05, 1060, (.48, .37))
    m.material("Feet", (.016, .019, .023), .71, 0, 1100, (.97, .79), .02)
    m.finish(["Shell", "Ink"], tile_mm=82.)


def _connector(m):
    """All three faces are the same size. Swap the whole bay including its collision shapes."""
    turn = (0., TILT, 0.)
    group = "Inlet"

    def add(name, solid, mat):
        m.part(name, solid.rotate(turn), mat, group)

    def hit(name, center, size, mat, angle=0.):
        # Turn the guide with the bay, including the rolled-in edges of the spring pair.
        if angle:
            body = box(0, 0, 0, *size).rotate((0, 0, angle)).translate(center)
            m.convex_collider(name, body.rotate(turn), mat, group)
        else:
            x, y, z = center
            t = radians(TILT)
            m.collider(name, (x*cos(t)+z*sin(t), y, z*cos(t)-x*sin(t)), size, mat, group, turn)

    m.material("Gold", (.95, .46, .014), .38, .04, 1310, (.34, .22))
    m.material("Clip", (.56, .58, .61), .25, .92, 7900, (.19, .13), .0, (1750., .8))
    m.material("Brass", (.76, .46, .14), .28, .91, 8400)
    shell = face(12., 0, 0, 24., 42.98, 42., 1.2, .38)
    cutout = face(8., 0, 0, 20., 26., 18., 3.3)
    bore = face(7.7, 0, 0, 19., 20., 12., 2.1)
    add("Case", shell - cutout, "Shell")
    add("Collar", face(.7, 0, 0, 2.6, 26., 18., 3.3, .45) - bore, "Gold")
    add("Lining", (face(10., 0, 0, 16., 26., 18., 3.3) - bore)
        - box(9., 0, 0, 9., 23., 5.), "Ink")
    add("Pins", union(shaft(13.65, y, 0, 1.03, 7.3) for y in (-4.8, 4.8)), "Brass")
    # Deep pin tips share the clearance inside the contact tunnels.
    hit("EndStop", (20.5, 0, 0), (7., 42.96, 42.), "Ink")
    for i, sign in enumerate((-1, 1)):
        hit(f"Side{i}", (8.2, sign*15.73, 0), (17.6, 11.46, 42.), "Gold")
        hit(f"Edge{i}", (8.2, 0, sign*13.5), (17.6, 20., 15.), "Gold")
        # The ramp guides the nose. A steep back face drops into each retaining notch.
        center = (7., sign*9.56, 0)
        size = (6.0, .57, 4.)
        angle = -sign*13.
        add(f"Leaf{i}", box(0, 0, 0, *size).rotate((0, 0, angle)).translate(center), "Clip")
        hit(f"Leaf{i}", center, size, "Clip", angle)
    # Lettering lies in the plane of the underside, aligned with the long axis of the screen.
    add("Label", text_solid("DC IN", 4.0).rotate((90, 0, -90)).translate((0, 0, 14.)), "Pearl")
    for group, ysize, zsize, label in (("Video", 17., 5.2, "HD"), ("Aux", 11., 4., "AUX")):
        hole = face(3., 0, 0, 9., ysize, zsize, 1.1)
        add("Case", shell - hole, "Shell")
        add("Rim", face(-.23, 0, 0, .46, ysize+2., zsize+2., 1.6) - hole, "Alloy")
        add("Signal", face(4., 0, 0, 7., ysize-2.1, 1.2, .32), "Ink")
        add("Label", text_solid(label, 4.0).rotate((90, 0, -90)).translate((0, 0, 14.)), "Pearl")
        hit("Connector", (11.8, 0, 0), (24.4, 42.97, 42.), "Shell")


def _screen(m):
    # The flat panel leans back a little. The full-width rail below has a steeper bevel.
    lean = (0., 11., 0.)
    foot = (-96., 0., 191.)
    m.material("LCD", (.013, .024, .039), .23, .37, 1960, (.32, .24))
    m.material("Backlight", (.21, .24, .26), .36, .13, 550)
    m.material("Standby", (.98, .18, .005), .23, .22, 1230)

    def panel(name, solid, mat):
        m.part(name, solid.rotate(lean).translate(foot), mat)

    outer = face(10., 0, 110.5, 20., 392., 221., 7., .95)
    recess = face(1., 0, 113., 5., 372., 209.25, 2.)
    inside = face(10.9, 0, 110.5, 14.8, 387., 216., 5.5)
    vents = union(face(19, y, 200., 6., 2.25, 18., 1.) for y in range(-147, 148, 6))
    panel("Panel", outer - recess - inside - vents, "Shell")
    panel("Glass", face(2.1, 0, 113., 2.8, 372., 209.25, 2., .3), "LCD")
    panel("LightGuide", face(7., 0, 112., 7., 381., 212., 2.), "Backlight")
    panel("Grille", box(17.7, 0, 200, 1.2, 300, 19), "Ink")
    panel("Light", shaft(-.19, -168., 4.4, 1.22, .38), "Standby")
    panel("Badge", text_solid("N O R T H", 3.7).rotate((90, 0, -90)).translate((0, 0, 4.2)), "Alloy")
    t = radians(lean[1])
    m.collider("Panel", (foot[0] + 10*cos(t) + 110.5*sin(t), 0, foot[2] - 10*sin(t) + 110.5*cos(t)),
               (20, 391., 220.), "Shell", angles=lean)
    # Join the three modular bays to the fixed sections of the rail.
    for i, (left, right) in enumerate(((-194., BAYS[0]-21.5), (BAYS[-1]+21.5, 194.))):
        c, d = (left+right)/2, right-left
        body = face(12., c, 0, 24., d, 42., 1.2, .38)
        m.part(f"Rail{i}", body.rotate((0, TILT, 0)).translate(RAIL), "Shell")
        m.collider(f"Rail{i}", (RAIL[0]+12*cos(radians(TILT)), c, RAIL[2]-12*sin(radians(TILT))),
                   (24., d, 42.), "Shell", angles=(0, TILT, 0))
    _connector(m)
    m.frame("Insertion", (0., 0., 0.))
    UsdGeom.Xformable(m.geometry.GetDefaultPrim().GetChild("Insertion")).AddRotateYOp().Set(TILT)


def _stand(m):
    m.material("Wood", (.36, .165, .061), .46, 0, 680, (.53, .4))
    m.finish(["Wood"], tile_mm=250., pattern="wood")
    m.material("Alloy", (.51, .55, .61), .32, .9, 2700, (.44, .32))
    m.finish(["Alloy"], tile_mm=126., pattern="brushed")
    for i, y in enumerate((-181., 181.)):
        m.part(f"Leg{i}", plate(52, y, 30., 155, 16, 54, 4., .9), "Wood")
        m.collider(f"Leg{i}", (52, y, 30.), (154., 16., 54.), "Wood")
        for j, x in enumerate((-12., 112.)):
            m.part(f"Foot{i}{j}", plate(x, y, 1.5, 29, 15, 3., 4., .5), "Feet")
            m.collider(f"Foot{i}{j}", (x, y, 1.5), (28, 14, 3), "Feet")
    m.part("Shelf", plate(52., 0, 65., 168., 432., 16., 9., 1.6), "Wood")
    m.collider("Shelf", (52., 0, 65.), (167., 431., 16.), "Wood")
    m.material("WeightedBase", (.34, .38, .43), .35, .82, 7800, (.43, .31))
    m.part("Base", plate(43., 0, 75.5, 120., 202., 5., 16., .9), "WeightedBase")
    m.collider("Base", (43., 0, 75.5), (119., 201., 5.), "WeightedBase")
    column = plate(24, 0, 180., 31, 57, 204., 8.) - plate(24, 0, 180., 27, 53, 206., 6.)
    throat = face(24, 0, 130., 35., 34., 50., 14.)
    m.part("Column", column-throat, "Alloy")
    m.part("Grommet", face(24, 0, 130., 33, 34, 50, 14.) - face(24, 0, 130., 35., 29., 45., 12.), "Ink")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Column{i}", (24, sign*21.5, 180.), (31, 14, 204), "Alloy")
    for i, (low, high) in enumerate(((78., 107.5), (152.5, 282.))):
        m.collider(f"Spine{i}", (24, 0, (low+high)/2), (31, 29, high-low), "Alloy")
    m.part("Hinge", face(-26., 0, 257., 69., 54., 33., 7., 1.), "Shell")
    m.collider("Hinge", (-26., 0, 257.), (69., 54., 33.), "Shell")


def display():
    m = Model("desktop_monitor", "Monitor")
    _paint(m)
    _stand(m)
    _screen(m)
    options = {}
    for i in range(len(BAYS)):
        order = ("Inlet", "Video", "Aux")
        options[f"Socket{i}"] = {key: (RAIL[0], BAYS[(i+j) % len(BAYS)], RAIL[2])
                                 for j, key in enumerate(order)}
    m.export(NOTES, SOURCES, options, variant_set="ports")


def keyboard():
    m = Model("compact_keyboard", "Keyboard")
    _paint(m)
    m.material("Modifier", (.25, .31, .37), .42, .08, 1080, (.48, .37))
    m.material("Accent", (.01, .36, .35), .39, .04, 1070)
    for i, x in enumerate((-38, 38)):
        for j, y in enumerate((-119, 119)):
            m.part(f"Pad{i}{j}", plate(x, y, 1., 9., 21., 2., 2., .25), "Feet")
            m.collider(f"Pad{i}{j}", (x, y, 1.), (9., 20., 2.), "Feet")
    m.part("Body", plate(0, 0, 6., 103., 282., 8., 8., .9), "Shell")
    m.collider("Body", (0, 0, 6.), (102., 281., 8.), "Shell")
    # Compact five-row layout, viewed from -X.
    rows = [
        [("ESC", 1), *[(ch, 1) for ch in "1234567890-="], ("DEL", 2)],
        [("TAB", 1.5), *[(ch, 1) for ch in "QWERTYUIOP[]"], ("\\", 1.5)],
        [("CAPS", 1.75), *[(ch, 1) for ch in "ASDFGHJKL;'"], ("ENTER", 2.25)],
        [("SHIFT", 2.25), *[(ch, 1) for ch in "ZXCVBNM,./"], ("↑", 1), ("SHIFT", 1.75)],
        [("CTRL", 1.25), ("FN", 1.25), ("ALT", 1.25), ("", 6.25),
         ("ALT", 1.), ("FN", 1.), ("←", 1), ("↓", 1), ("→", 1)],
    ]
    parts = {"Pearl": [], "Modifier": [], "Accent": []}
    legends = []
    for row, keys in enumerate(rows):
        y = 135.
        for label, units in keys:
            x = (2-row)*18.
            y -= 9.*units
            color = "Accent" if label == "ESC" else "Modifier" if len(label) > 1 or label in "←↓↑→" and label else "Pearl"
            parts[color].append(plate(x, y, 12.8, 16.3, units*18.-1.7, 5.6, 2., .63))
            if label:
                height = 2.2 if len(label) > 1 or label in ",.=-'" else 4.1
                letters = text_solid(label, height, .04).rotate((0, 0, -90))
                legends.append(letters.translate((x, y, 15.6)))
            y -= 9.*units
        m.collider(f"Row{row}", (x, 0., 12.8), (16.3, 268., 5.6), "Pearl")
    for name, pieces in parts.items():
        m.part(name+"Keys", union(pieces), name)
    m.part("Print", union(legends), "Ink")
    m.export([ESTIMATES, "Compact keyboard. Keycaps are rigid and use one contact strip per row."], [ABS])


CABLE_NOTES = [ESTIMATES, "Short output cord and unpowered adapter for testing mechanical mating.",
               "Jacket modelled as short massive links and cone-limited spherical joints.",
               "Adjacent ends share a joint. Other cable contacts and gravity remain active.",
               "Tip holes and cable overmould ribbing are represented by their outer contact envelope."]
PITCH = 24.
RADIUS = 2.7


def _plug():
    m = Model(LEAD+"/Plug", "Plug")
    _paint(m)
    m.material("Grip", (.106, .14, .17), .67, 0, 1030, (1.12, .92), .01)
    m.material("Barrel", (.042, .05, .068), .34, .04, 1130, (.38, .26), .01)
    m.material("Band", (.95, .46, .014), .38, 0, 1230, (.36, .25), .01)
    m.material("Copper", (.76, .43, .12), .35, .83, 8300)
    m.finish(["Grip"], tile_mm=60.)
    grip = face(-2., 0, 12.5, 32., 26., 25., 3., 1.5)
    grooves = union(shaft(0, 0, 0, .5, 18.).rotate((0, 0, 90)).translate((x, 0, 25.))
                    for x in (-10., -6., -2., 2., 6.))
    m.part("Handle", grip-grooves, "Grip")
    m.collider("Handle", (-2., 0, 12.5), (32., 26., 25.), "Grip")
    m.part("Band", face(15., 0, 12.5, 2., 26., 25., 3., .22), "Band")
    m.part("Cap", face(17., 0, 12.5, 2., 26., 25., 3., .62), "Shell")
    m.collider("Cap", (16., 0, 12.5), (4., 26., 25.), "Shell")
    # Notches have physical shoulders. Grasping, lifting and mating never add a joint.
    tip = face(26., 0, 12.5, 16., 18., 10., 1.75, .86)
    cut = union(box(24.1, s*9., 12.5, 4.4, 2.5, 12.) for s in (-1, 1))
    holes = union(shaft(30., y, 12.5, 1.87, 10.) for y in (-4.8, 4.8))
    m.part("Connector", tip - cut - holes, "Barrel")
    m.part("Terminals", union(shaft(29., y, 12.5, 1.87, 8.) - shaft(29., y, 12.5, 1.47, 10.)
                              for y in (-4.8, 4.8)), "Copper")
    m.collider("Root", (19.95, 0, 12.5), (3.9, 18., 10.), "Barrel")
    m.collider("Neck", (24.1, 0, 12.5), (4.4, 15.5, 10.), "Barrel")
    m.collider("Front", (29.75, 0, 12.5), (6.9, 18., 10.), "Barrel")
    m.convex_collider("Guide", Manifold.batch_hull([
        box(33.17, 0, 12.5, .06, 18., 10.), box(33.97, 0, 12.5, .06, 16.4, 8.4)]), "Barrel")
    sleeve = shaft(-25., 0, 12.5, 4.15, 14.)
    ribs = union(shaft(-20.-2.6*i, 0, 12.5, 5.85-.34*i, 1.45) for i in range(5))
    m.part("StrainRelief", sleeve+ribs, "Feet")
    m.collider("Sleeve", (-25., 0, 12.5), (14., 8.3, 8.3), "Feet")
    m.frame("Tip", (34., 0, 12.5))
    m.frame("Grip", (-2., 0, 12.5))
    m.export(CABLE_NOTES, [ABS])


def _accessories():
    segment = Model(LEAD+"/Segment", "Cable")
    segment.material("Jacket", (.018, .023, .034), .61, .01, 1460, (.56, .43), .01)
    segment.finish(["Jacket"], tile_mm=42.)
    tube = shaft(-PITCH/2, 0, 0, RADIUS, PITCH)
    end = Manifold.sphere(RADIUS, 20).translate((-PITCH, 0, 0))
    segment.part("Insulation", tube+end, "Jacket")
    segment.convex_collider("Cable", tube, "Jacket")
    segment.export(CABLE_NOTES, [ABS])

    m = Model(LEAD+"/Adapter", "Adapter")
    _paint(m)
    m.part("Housing", plate(45, 0, 15., 78., 49., 26., 6., 2.), "Shell")
    m.collider("Housing", (45., 0, 15.), (78., 48., 26.), "Shell")
    m.part("Gland", shaft(3., 0, 11., 4., 6.), "Feet")
    m.collider("Gland", (3., 0, 11.), (6., 8., 8.), "Feet")
    m.part("Ribs", union(plate(x, 0, 28.45, 2., 35., .9, .87, .17) for x in range(57, 80, 4)), "Ink")
    m.part("Rating", text_solid("DC", 4.).rotate((0, 0, -90)).translate((35., 0, 28.)), "Pearl")
    for i, x in enumerate((17., 73.)):
        for j, y in enumerate((-17., 17.)):
            m.part(f"Pad{i}{j}", disk(x, y, 1., 5., 2.), "Feet")
            m.collider(f"Pad{i}{j}", (x, y, 1.), (9., 9., 2.), "Feet")
    m.export(CABLE_NOTES, [ABS])


def _flex(stage, first, second, local_a, local_b):
    joint = UsdPhysics.SphericalJoint.Define(stage, second.GetPath().AppendChild("Flex"))
    joint.CreateBody0Rel().SetTargets([first.GetPath()])
    joint.CreateBody1Rel().SetTargets([second.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*(np.array(local_a)*.001)))
    joint.CreateLocalPos1Attr(Gf.Vec3f(*(np.array(local_b)*.001)))
    joint.CreateAxisAttr("X")
    joint.CreateConeAngle0LimitAttr(36.)
    joint.CreateConeAngle1LimitAttr(36.)
    joint.CreateCollisionEnabledAttr(False)
    return joint


def lead():
    _plug()
    _accessories()
    assembly = Assembly(LEAD, "Lead")
    parent = assembly.body("Plug")
    endpoint = local = np.array([-32., 0., 12.5])
    # A slack U on the bench. The last segment arrives at the brick along +X.
    turns = [0., 0., 0., 0., -25., -50., -75., -100., -125., -150., -175., -180., -180., -180.]
    turns = [0., 0., *turns, -180., -180.]
    for i, yaw in enumerate(turns):
        pitch = np.degrees(np.arcsin(({0: RADIUS+.1-12.5, len(turns)-1: 11.-RADIUS-.1}.get(i, 0.))/PITCH))
        seg = assembly.body(f"Cord{i:02}", endpoint, source="Segment")
        UsdGeom.XformCommonAPI(seg).SetRotate(Gf.Vec3f(0., float(pitch), yaw))
        _flex(assembly.stage, parent, seg, local, (0., 0., 0.))
        parent = seg
        local = np.array([-PITCH, 0., 0.])
        rotation = np.asarray(UsdGeom.Xformable(seg).GetLocalTransformation()).T[:3, :3]
        endpoint = endpoint + rotation @ local
    adapter = assembly.body("Adapter", endpoint-(0., 0., 11.))
    # Cable links extend along -X. At the return end the adapter points along +X.
    final = _flex(assembly.stage, parent, adapter, local, (0., 0., 11.))
    final.CreateLocalRot1Attr(Gf.Quatf(0., 0., 0., 1.))
    assembly.save(CABLE_NOTES, SOURCES)


def build():
    display()
    keyboard()
    lead()


if __name__ == "__main__":
    build()
