"""Two unpowered low-voltage appliances with interchangeable plugs on a semicircular counter.

Dimensions are in mm. From the supply to the first cable guide, each cord is a chain
of short free links. Weighted clips hold the longer runs against the curved worktop.
"""

from math import atan2, cos, degrees, hypot, radians, sin, sqrt

from manifold3d import CrossSection, Manifold, Mesh
import numpy as np
from pxr import Gf, UsdGeom, UsdPhysics
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation

from .craft import ABS, BEECH, ESTIMATES, STEEL, disk, footpads, inlay, lathe, rubber, smooth_turns, text_solid
from .instrument_parts import Assembly
from .model import Model, box, face, plate, shaft, union

FOLDER = "twin_supply"
OUTLETS = (0., 88.)
TOP = 37.
RADIUS = 4.2
PITCH = 24.
SIDES = {"Left": 1, "Right": -1}
APPLIANCE_X = -316.
APPLIANCE_Y = 660.
NOTES = [ESTIMATES, "Original desktop accessories. The circuit is unpowered. Only the mechanical connections are modelled."]
# Equal connector and cord parts, regardless of which device is attached.
BENDS = [(12, 26), (36, 36), (56, 27), (40, 10), (14, 6), (-14, 0), (-40, 0), (-56, 0), (-36, 0), (-12, 0)]


def model(name):
    m = Model(FOLDER+"/"+name, name)
    m.material("Enamel", (.874, .825, .692), .4, .04, 1060, (.5, .37))
    m.material("Teal", (.012, .252, .23), .36, .08, 1060, (.48, .35))
    m.material("Ink", (.014, .019, .022), .48, .01, 1060, (.56, .42))
    m.material("Cord", (.009, .012, .017), .59, .02, 1340, (.52, .4), .025)
    m.material("Steel", (.41, .446, .476), .4, .8, 7800, (.52, .36))
    m.material("Maple", (.455, .204, .062), .46, .0, 690, (.48, .32))
    rubber(m)
    return m


def hub():
    m = model("Hub")
    m.finish(["Enamel", "Teal", "Ink"], tile_mm=57)
    footpads(m, 63, 29)
    base = plate(0, 0, 11, 164, 88, 18, 12, 2)
    m.part("Base", base, "Teal")
    m.convex_collider("Base", base, "Teal")
    deck = plate(0, 0, 28.5, 164, 88, 17, 12, 2)
    for i, x in enumerate((-44., 44.)):
        bore = disk(x, 0, 29, 10, 24)
        bezel = disk(x, 0, 36.5, 21, 1)
        ring = bezel - bore
        deck -= bore + bezel
        m.part(f"Ring{i}", ring, "Ink")
        m.frame(f"Socket{i}", (x, 0, TOP))
        # Maintain a true round hole for the inserted plug. The surrounding
        # polygon is circumscribed about the nominal radius in the contact mesh.
        angles = np.linspace(0, 2*np.pi, 17)
        radial = np.column_stack((np.cos(angles), np.sin(angles)))
        inner = radial * (10/cos(np.pi/16))
        outer = 19*radial / np.abs(radial).max(axis=1, keepdims=True)
        for n in range(16):
            section = CrossSection([[inner[n], outer[n], outer[n+1], inner[n+1]]])
            wedge = section.extrude(17).translate((x, 0, 20))
            m.convex_collider(f"Recess{i}_{n}", wedge, "Ink")
        for j, sign in enumerate((-1, 1)):
            m.collider(f"End{i}_{j}", (x, sign*31.5, 28.5), (38, 25, 17), "Enamel")
    m.collider("Bridge", (0, 0, 28.5), (50, 88, 17), "Enamel")
    for i, x in enumerate((-72.5, 72.5)):
        m.collider(f"Side{i}", (x, 0, 28.5), (19, 78, 17), "Enamel")
    text = text_solid("DC", 8, 1).rotate((0, 0, -90)).translate((0, 0, TOP-.5))
    inlay(m, "Deck", deck, "Enamel", "Power", text, "Ink")
    smooth_turns(m, "Base", "Deck", "Ring0", "Ring1")
    m.export([*NOTES, "Two 20 mm sockets at 88 mm pitch with 17 mm insertion depth and a closed floor."], [ABS])


def plug():
    m = model("Plug")
    m.finish(["Ink", "Teal"], tile_mm=38)
    barrel = lathe([(0, -15), (7.2, -15), (8.8, -13.4), (8.8, 0), (0, 0)], 32)
    shell = lathe([(0, 0), (16, 0), (18, 2), (18, 17), (16, 20), (0, 20)])
    neck = shaft(22, 0, 11, 6.6, 16) - shell
    grip = lathe([(0, 20), (15, 20), (15, 50), (17, 50), (17, 54), (15, 56), (0, 56)])
    ridges = union(disk(0, 0, z, 16, 1.7) - disk(0, 0, z, 15, 2) for z in (23, 29, 35, 41, 47))
    ring = disk(0, 0, 56, 12.2, 1.) - disk(0, 0, 56, 8.8, 2.)
    inlay(m, "Grip", grip + ridges, "Ink", "Band", ring, "Teal")
    m.part("Sleeve", neck, "Rubber")
    m.part("Elbow", shell, "Ink")
    m.part("Barrel", barrel, "Steel")
    m.convex_collider("Pin", barrel, "Steel")
    m.convex_collider("Elbow", disk(0, 0, 10, 18, 20, 32), "Ink")
    m.convex_collider("Neck", shaft(24, 0, 11, 6.6, 12), "Rubber")
    m.convex_collider("Pull", disk(0, 0, 35, 16, 30, 32), "Rubber")
    m.convex_collider("Top", disk(0, 0, 53, 17, 6, 32), "Rubber")
    m.frame("Tip", (0, 0, -15))
    m.frame("GripCentre", (0, 0, 37))
    smooth_turns(m, "Barrel", "Grip", "Sleeve", "Band", "Elbow")
    m.export([*NOTES, "Right-angle plug. The contact model closes the shallow grooves in the pull grip.",
              "Steel represents the plated core inside the 17.6 mm sleeve."], [ABS, STEEL])


def link():
    m = model("Link")
    m.finish(["Cord"], tile_mm=38)
    tube = shaft(PITCH/2, 0, 0, RADIUS, PITCH)
    m.part("Insulation", tube+Manifold.sphere(RADIUS, 20).translate((PITCH, 0, 0)), "Cord")
    m.convex_collider("Link", tube, "Cord")
    smooth_turns(m, "Insulation")
    m.export([*NOTES, "24 mm cord links approximate flexion at the supply. Rounded ends overlap at joints."], [ABS])


def _polyline():
    points = [(30., 0., TOP+11)]
    for yaw, pitch in BENDS:
        direction = Rotation.from_euler("ZY", [yaw, pitch], degrees=True).as_matrix()[:, 0]
        points.append(points[-1]+PITCH*direction)
    return np.asarray(points)


def anchor():
    """Locate the first clip equidistant from the two keyed sockets."""
    x, y, z = _polyline()[-1]
    mid = sum(OUTLETS)/2
    return mid, sqrt(x*x+y*y-mid*mid), z


def _insulation(path):
    """Sweep circular cross sections along the stationary cable with a continuous outer surface."""
    sections = 20
    vertices, faces = [], []
    for i, (position, tangent) in enumerate(zip(path, np.gradient(path, axis=0), strict=True)):
        tangent /= np.linalg.norm(tangent)
        u = np.cross(tangent, [0, 0, 1])
        u /= np.linalg.norm(u)
        v = np.cross(tangent, u)
        for j in range(sections):
            angle = 2*np.pi*j/sections
            vertices.append(position + RADIUS*(cos(angle)*u+sin(angle)*v))
            if i:
                a, b = (i-1)*sections+j, (i-1)*sections+(j+1)%sections
                faces.extend([(a, b, a+sections), (b, b+sections, a+sections)])
    end = (len(path)-1)*sections
    for j in range(1, sections-1):
        faces.extend([(0, j+1, j), (end, end+j, end+j+1)])
    return Manifold(Mesh(np.array(vertices, dtype=np.float32), np.array(faces, dtype=np.uint32)))


def run(side):
    """Long cable run and the weighted wire guides, from the first clip to the rear strain relief."""
    m = model(side+"Run")
    m.finish(["Cord", "Ink"], tile_mm=47, pattern="moulded")
    start = np.array(anchor())
    sign = SIDES[side]
    nodes = np.array([start, [44, 255, 5], [30, 333, 5], [-25, 478, 5],
                      [-123, 596, 5], [-229, 690, 5], [-276, 743, 5],
                      [-301, 762, 8], [-316, 755, 13], [APPLIANCE_X, APPLIANCE_Y+71, 14]])
    length = np.r_[0., np.cumsum(np.linalg.norm(np.diff(nodes, axis=0), axis=1))]
    path = CubicSpline(length, nodes, bc_type=((1, [0., 1., 0.]), (1, [0., -1., 0.])))(np.linspace(0, length[-1], 81))
    path[:, 1] *= sign
    # Keep the insulation just tangent to the flat counter between guides.
    path[:, 2] = np.maximum(path[:, 2], RADIUS+.1)
    jacket = _insulation(path)
    saddles = []
    for i, index in enumerate((2, 26, 52, 69)):
        x, y, z = path[index]
        tangent = path[index+1]-path[index-1]
        yaw = degrees(atan2(tangent[1], tangent[0]))
        pad = plate(0, 0, 7, 32, 34, 14, 6, 2).rotate((0, 0, yaw)).translate((x, y, 0))
        tunnel = shaft(0, 0, 0, 5.75, 44).rotate((0, 0, yaw)).translate((x, y, z))
        saddles.append(pad-tunnel)
        m.collider(f"Guide{i}", (x, y, 7), (31, 33, 14), "Rubber", angles=(0, 0, yaw))
    m.part("Retainers", union(saddles), "Steel")
    m.part("Cord", jacket, "Cord")
    # Closely follow the tighter bend at the appliance end.
    segments = np.concatenate((path[:69:3], path[69:]))
    for i, (a, b) in enumerate(zip(segments[:-1], segments[1:], strict=True)):
        delta = b-a
        pitch = -degrees(atan2(delta[2], hypot(*delta[:2])))
        yaw = degrees(atan2(delta[1], delta[0]))
        tube = shaft(0, 0, 0, RADIUS, np.linalg.norm(delta))
        m.convex_collider(f"Cord{i}", tube.rotate((0, pitch, yaw)).translate((a+b)/2), "Cord")
    m.frame("Guide", path[0])
    m.frame("Gland", path[-1])
    smooth_turns(m, "Retainers", "Cord")
    m.export([*NOTES, "Long cord fixed by four weighted steel cable guides on rubber pads. The supported run is rigid.",
              "The contact hulls span each retainer and approximate the insulated cord by short straight sections."],
             [ABS, STEEL])


def _appliance(name):
    m = model(name)
    m.finish(["Enamel", "Teal", "Ink"], tile_mm=72)
    footpads(m, 39, 64, (22, 23, 3))
    foot = plate(0, 0, 12, 112, 172, 18, 22, 3)
    gland = shaft(63.5, 0, 14, 6, 15)
    m.part("Foot", foot, "Enamel")
    m.part("CableEntry", gland, "Rubber")
    m.convex_collider("Foot", foot, "Enamel")
    m.convex_collider("CableEntry", gland, "Rubber")
    return m


def fan():
    m = _appliance("Fan")
    z = 162
    # Stopped rotor, motor and two open wire guards inside a rolled rim.
    motor = shaft(30, 0, z, 29, 52)
    stem = face(37, 0, 96, 23, 39, 150, 9, 2) - motor
    rim = shaft(-6, 0, z, 111, 64) - shaft(-6, 0, z, 107, 70)
    blades = []
    for i in range(5):
        blade = plate(0, 0, 0, 79, 42, 5.5, 20, 1).rotate((0, 0, 14))
        blade = blade.translate((63, 3, 0)).rotate((0, 0, 72*i)).rotate((0, 90, 0))
        blades.append(blade.translate((-6, 0, z)))
    rotor = union(blades+[shaft(-6, 0, z, 25, 20)])
    front = []
    for r in (40, 65, 89, 109):
        front.append(shaft(-39.5, 0, z, r+1.5, 3)-shaft(-39.5, 0, z, r-1.5, 4))
    for a in range(0, 180, 15):
        spoke = box(-39.5, 0, 0, 2.8, 218, 2.4).rotate((a, 0, 0))
        front.append(spoke.translate((0, 0, z)))
    badge = shaft(-41.75, 0, z, 22, 7.5)
    guard = union(front)-badge
    grill = union(box(24, 0, 0, 4, 212, 4).rotate((a, 0, 0)).translate((0, 0, z))
                  for a in range(0, 180, 30)) - motor
    for name, solid, mat in (("Stand", stem, "Teal"), ("Motor", motor, "Ink"), ("Shroud", rim, "Enamel"),
                             ("Blades", rotor, "Teal"), ("Guard", guard, "Enamel"), ("Back", grill, "Ink"),
                             ("Badge", badge, "Teal")):
        m.part(name, solid, mat)
    m.convex_collider("Stand", stem, "Teal")
    m.convex_collider("Motor", motor, "Ink")
    m.convex_collider("Fan", shaft(-10, 0, z, 111, 72), "Enamel")
    smooth_turns(m, "Foot", "Shroud", "Blades", "Motor", "Badge")
    m.export([*NOTES, "Rotor is stopped. Guard, motor and rotor share a rigid body. The outer contact hull closes the grille."],
             [STEEL, ABS])


def radio():
    m = _appliance("Radio")
    m.finish(["Maple"], tile_mm=154, pattern="wood")
    outer = plate(0, 0, 85, 108, 222, 128, 13, 3)
    inner = plate(0, 0, 85, 98, 212, 118, 10)
    m.part("Cabinet", outer-inner, "Maple")
    m.convex_collider("Housing", outer, "Maple")
    speaker = shaft(-28, 50, 85, 47, 42)
    m.part("Driver", speaker, "Ink")
    bezel = shaft(-56, 50, 85, 51, 4)-shaft(-56, 50, 85, 48, 5)
    m.part("Bezel", bezel, "Steel")
    grille = shaft(-56.5, 50, 85, 48, 5)
    slots = union(face(-58.5, 50, 85+z, 2, 84, 2, .8) for z in range(-42, 45, 6))
    # Flush alternating weave painted over the protective grille.
    inlay(m, "Speaker", grille, "Ink", "Grille", slots, "Teal")
    m.convex_collider("Speaker", grille, "Ink")
    display = face(-55, -50, 115, 2, 83, 35, 4)
    band = text_solid("FM", 8, 1).rotate((90, 0, -90)).translate((-56.4, -18, 115))
    ticks = union(box(-56, -37-4*i, 116, 1, 1, 7+4*(i % 4 == 0)) for i in range(13))
    inlay(m, "Dial", display, "Ink", "Ticks", ticks+band, "Enamel")
    m.convex_collider("Display", display, "Ink")
    for i, y in enumerate((-25, -73)):
        knob = shaft(-63, y, 64, 16, 18)
        line = box(-72, y, 74, 1, 2, 11)
        inlay(m, f"Knob{i}", knob, "Enamel", f"Line{i}", line, "Ink")
        m.convex_collider(f"Knob{i}", knob, "Enamel")
    smooth_turns(m, "Foot", "Cabinet", "Bezel", "Speaker", "Knob0", "Knob1")
    m.export([*NOTES, "Hollow wood radio with a stationary volume knob, a tuning dial and a fabric-covered driver."],
             [BEECH, STEEL, ABS])


def _attach(stage, a, b, p, q, *, flexible=False):
    kind = UsdPhysics.SphericalJoint if flexible else UsdPhysics.FixedJoint
    joint = kind.Define(stage, b.GetPath().AppendChild("Flex" if flexible else "StrainRelief"))
    joint.CreateBody0Rel().SetTargets([a.GetPath()])
    joint.CreateBody1Rel().SetTargets([b.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*(np.array(p)*.001)))
    joint.CreateLocalPos1Attr(Gf.Vec3f(*(np.array(q)*.001)))
    joint.CreateCollisionEnabledAttr(False)
    if flexible:
        joint.CreateAxisAttr("X")
        joint.CreateConeAngle0LimitAttr(44.)
        joint.CreateConeAngle1LimitAttr(44.)
    return joint


def _axis(deg):
    return Gf.Quatf(cos(radians(deg/2)), 0., 0., sin(radians(deg/2)))


def _lead(assy, side, run_body, x):
    points = _polyline()
    ax, ay, az = anchor()
    sign = SIDES[side]
    # The plugs are round so either cable can leave either outlet. Match the
    # unstrained endpoint to the same cable guide for both assignments.
    yaw = degrees(atan2(sign*ay, ax-x)-atan2(points[-1][1], points[-1][0]))
    rotation = Rotation.from_euler("z", yaw, degrees=True)
    parent = assy.body(side+"Plug", (x, 0, TOP+.06), source="Plug")
    UsdGeom.XformCommonAPI(parent).SetRotate(Gf.Vec3f(0, 0, yaw))
    joint_at = (30, 0, 11)
    for n, (angle, pitch) in enumerate(BENDS):
        start = rotation.apply(points[n])+[x, 0, .06]
        body = assy.body(f"{side}Cord{n}", start, source="Link")
        UsdGeom.XformCommonAPI(body).SetRotate(Gf.Vec3f(0, pitch, yaw+angle))
        _attach(assy.stage, parent, body, joint_at, (0, 0, 0), flexible=True)
        parent = body
        joint_at = (PITCH, 0, 0)
    end = _attach(assy.stage, parent, run_body, joint_at, (ax, sign*ay, az), flexible=True)
    end.CreateLocalRot1Attr(_axis(sign*90))


def assemble():
    assy = Assembly(FOLDER, "Supply")
    assy.body("Hub", (sum(OUTLETS)/2, 0, 0))
    runs = {key: assy.body(key+"Run") for key in SIDES}
    variants = assy.root.GetVariantSets().AddVariantSet("NearLead")
    for near in SIDES:
        variants.AddVariant(near)
        variants.SetVariantSelection(near)
        with variants.GetVariantEditContext():
            for side in SIDES:
                _lead(assy, side, runs[side], OUTLETS[int(side != near)])
    positions = assy.root.GetVariantSets().AddVariantSet("FanSide")
    for fan_side in SIDES:
        positions.AddVariant(fan_side)
        positions.SetVariantSelection(fan_side)
        with positions.GetVariantEditContext():
            for side, sign in SIDES.items():
                item = "Fan" if side == fan_side else "Radio"
                position = (APPLIANCE_X, sign*APPLIANCE_Y, 0)
                body = assy.body(item, position)
                UsdGeom.XformCommonAPI(body).SetRotate(Gf.Vec3f(0., 0., 90*sign))
                inlet = (APPLIANCE_X, sign*(APPLIANCE_Y+71), 14)
                joint = _attach(assy.stage, runs[side], body, inlet, (71, 0, 14))
                joint.CreateLocalRot0Attr(_axis(90*sign))
    assy.save([*NOTES, "Identical round plugs serve a fan and radio. Appliance positions and socket assignments vary independently.",
               "Each lead has ten 24 mm flexible links, a long section held by weighted cable guides, and a fixed rear gland."],
              [ABS, STEEL, BEECH])


def build():
    hub()
    plug()
    link()
    for side in SIDES:
        run(side)
    fan()
    radio()
    assemble()


if __name__ == "__main__":
    build()
