"""A sofa console with two plugged-in appliances and a recessed rear power shelf.

Dimensions are in mm. Each lead bends above the shelf through a chain of
individual links. Weighted clips retain its longer run behind the furniture.
"""

from math import atan2, cos, degrees, hypot, radians, sin, sqrt

from manifold3d import CrossSection, Manifold, Mesh
import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdPhysics
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation

from .craft import ABS, BEECH, ESTIMATES, STEEL, disk, footpads, inlay, lathe, rubber, smooth_turns, text_solid
from .instrument_parts import Assembly, prism
from .model import Model, _physx, box, face, plate, shaft, union
from .trim import data_plate, place, ring, screws, sticker, surround
from .upholstery import slipcover

FOLDER = "twin_supply"
OUTLETS = (0., 88.)
TOP = 37.
RADIUS = 4.2
PITCH = 24.
SIDES = {"Left": 1, "Right": -1}
APPLIANCE_X = -205.
APPLIANCE_Y = 755.
SHELF = 590.
APPLIANCE_Z = 825. - SHELF
NOTES = [ESTIMATES, "Original desktop accessories. The circuit is unpowered. Only the mechanical connections are modelled."]
# The guide is far enough down the shelf to let the lead unfold beside
# the plug. At full lift there is still 8 mm of slack to either outlet.
BENDS = [(8, 14), (25, 30), (39, 28), (28, 22), (10, 12), (-10, 0), (-28, 0), (-39, 0), (-25, 0), (-8, 0)]


def model(name):
    m = Model(FOLDER+"/"+name, name)
    m.material("Enamel", (.874, .825, .692), .4, .04, 1060, (.5, .37))
    m.material("Teal", (.023, .151, .14), .37, .08, 1060, (.48, .35))
    m.material("Ink", (.014, .019, .022), .48, .01, 1060, (.56, .42))
    m.material("Cord", (.009, .012, .017), .59, .02, 1340, (.52, .4), .025)
    m.material("Steel", (.41, .446, .476), .4, .8, 7800, (.52, .36))
    m.material("Maple", (.455, .204, .062), .46, .0, 690, (.48, .32))
    rubber(m)
    return m


def console():
    """A two-metre low cabinet. Its rear shelf sits well below the upper ledge."""
    m = model("Console")
    m.material("Oak", (.483, .267, .139), .47, 0., 665, (.54, .42))
    m.material("Walnut", (.234, .095, .046), .54, 0., 650, (.54, .42))
    m.material("Veneer", (.62, .398, .213), .55, 0., 630, (.50, .38))
    m.material("Flax", (.468, .453, .367), .59, .02, 620, (.48, .36))
    m.finish(["Oak", "Veneer", "Walnut"], tile_mm=729, pattern="wood")
    m.finish(["Flax"], tile_mm=117, pattern="linen")
    # The shelf, uprights and stretchers are supported on solid rubber-tipped feet.
    for i, (x, y) in enumerate((x, y) for x in (-225, 120) for y in (-810, 0, 810)):
        for key, z, height, radius, material in (("Pad", 3, 6, 21, "Rubber"),
                                               ("Leg", 69, 126, 24, "Walnut")):
            solid = disk(x, y, z, radius, height, 32)
            m.part(f"{key}{i}", solid, material)
            m.convex_collider(f"{key}{i}", solid, material)
    prism(m, "Plinth", (-54, 0, 143), (438, 1818, 22), "Oak", 7, 1)
    prism(m, "Back", (155, 0, 361), (16, 1780, 414), "Walnut")
    for i, y in enumerate((-899, -450, 0, 450, 899)):
        prism(m, f"Upright{i}", (-53, y, 361), (400, 18, 414), "Oak")
    for i, y in enumerate((-675, -225, 225, 675)):
        slab = face(-262, y, 361, 18, 445, 410, 5, 1)
        m.part(f"Door{i}", slab, "Flax")
        m.collider(f"Door{i}", (-262, y, 361), (18, 445, 410), "Flax")
        prism(m, f"Pull{i}", (-278, y, 504), (14, 125, 17), "Walnut", 4, 2)
        m.detail(f"DoorFrame{i}", place(surround(436, 401, 6, 15, 1.1),
                                        (-271, y, 361), "-x"), "Oak")
        m.detail(f"PullEnds{i}", union(place(ring(3.13, 1.75, .4), (-285, y+j, 504), "-x")
                                        for j in (-48, 48)), "Steel")
    # Predict contact a tick ahead as the plug tips onto the recessed shelf.
    prism(m, "PowerShelf", (-53, 0, 579), (460, 1830, 22), "Veneer", 8, 1.5, contact_offset_mm=2.5)
    prism(m, "BackLip", (172, 0, 607), (10, 1810, 34), "Oak", 3, 1)
    prism(m, "CableWall", (-92, 0, 695), (18, 1810, 210), "Oak", 3)
    for i, y in enumerate((-895, -452, 452, 895)):
        prism(m, f"Divider{i}", (-186, y, 695), (170, 18, 210), "Oak")
    drawer = plate(-185, 0, 695, 168, 876, 198, 4) - box(-185, 0, 705, 144, 852, 198)
    m.part("Drawer", drawer, "Flax")
    m.collider("Drawer", (-185, 0, 695), (168, 876, 198), "Flax")
    prism(m, "Rail", (-277, 0, 741), (16, 375, 17), "Walnut", 4, 2)
    prism(m, "Top", (-185, 0, 812.5), (214, 1840, 25), "Oak", 11, 3)
    m.detail("Lipping", surround(214.6, 1840.6, 11.3, .48, 1.7).translate((-185, 0, 805.6)), "Walnut")
    m.detail("DrawerFront", place(surround(869, 189, 4, 12, 1.2), (-269, 0, 695), "-x"), "Oak")
    m.detail("ShelfLine", surround(460.55, 1830.55, 8.28, .43, 1.15).translate((-53, 0, 571)), "Oak")
    screws(m, "CabinetFixings", [(-83, y, z) for z in (630, 774) for y in (-889, -450, 450, 889)],
           "Steel", "Walnut", side="x", radius=3.65)
    smooth_turns(m, "Plinth", "PowerShelf", "Top", *(f"Door{i}" for i in range(4)))
    # Reference plane used when scoring a set-down. Neither the upper top
    # nor the seat of the sofa counts as the shelf.
    m.frame("Shelf", (0, 0, SHELF))
    m.export([*NOTES, "Freestanding veneered cabinet. Stationary doors and drawer share the body.",
              "Nominal panel densities 620–665 kg/m³, including veneer and edge trim."], [BEECH])


def sofa():
    """Upholstered two-seater, rear facing the narrow console shelf."""
    m = model("Sofa")
    m.material("Linen", (.102, .171, .181), .87, 0., 61, (.67, .50))
    m.material("Cushion", (.153, .225, .233), .89, 0., 43, (.67, .50))
    m.material("Piping", (.095, .147, .161), .85, 0., 120, (.67, .50))
    m.finish(["Linen", "Cushion", "Piping"], tile_mm=163, pattern="linen")
    m.finish(["Maple"], tile_mm=275, pattern="wood")
    for i, (x, y) in enumerate((x, y) for x in (98, 713) for y in (-799, 799)):
        prism(m, f"Pad{i}", (x, y, 3), (59, 59, 6), "Rubber", 8, 1)
        prism(m, f"Leg{i}", (x, y, 78), (60, 60, 144), "Maple", 8, 1.5)
    prism(m, "Frame", (405, 0, 165), (730, 1720, 30), "Maple", 14)
    prism(m, "Foundation", (405, 0, 226), (804, 1840, 92), "Linen", 44, 18)
    # Piping is sewn onto the perimeter. Split the upholstery to avoid
    # double counting its volume or drawing a separate floating outline.
    def pad(name, pos, size, radius, colour):
        x, y, z = pos
        w, d, height = size
        solid = plate(*pos, *size, radius, min(35, radius*.74))
        band = box(x, y, z+height/2-27, w+4, d+4, 4)
        m.part(name, solid-band, colour)
        m.part(name+"Seam", solid ^ band, "Piping")
        m.convex_collider(name, solid, colour)
        slipcover(m, name, pos, size, radius, colour)
    pad("Back", (66, 0, 527), (132, 1838, 510), 41, "Linen")
    for i, sign in enumerate((-1, 1)):
        pad(f"Arm{i}", (469, sign*854, 447), (674, 130, 350), 48, "Linen")
        pad(f"Seat{i}", (477, sign*394, 351), (690, 786, 158), 52, "Cushion")
        pad(f"Bolster{i}", (228, sign*394, 665), (192, 786, 470), 62, "Cushion")
    m.export([*NOTES, "An upholstered sofa with a hardwood frame, foam cushions and woven welts.",
              "Bulk densities 43–61 kg/m³ include the fabric over the foam core. Rounded returns, "
              "welt and cushion crown compress to the nominal bevelled envelope for contact."], [BEECH])


def hub():
    m = model("Hub")
    m.finish(["Enamel", "Teal", "Ink"], tile_mm=57)
    footpads(m, 63, 29)
    base = plate(0, 0, 11, 164, 88, 18, 12, 2)
    m.part("Base", base, "Teal")
    m.convex_collider("Base", base, "Teal")

    # The cable rests on the bevel as it leaves the plug. Clip each
    # outer collider to that profile, preserving both pairs of pin holes.
    cover = plate(0, 0, 28.5, 164, 88, 17, 12, 2)
    deck = cover
    for i, x in enumerate((-44., 44.)):
        # Both inserted prongs must actually occupy holes. Decompose each
        # annulus into convex pieces instead of spanning the bore with a hull.
        bezel = plate(x, 0, 36.5, 38, 30, 1, 8)
        deck -= bezel
        for pin, dx in enumerate((-9.5, 9.5)):
            bore = disk(x+dx, 0, 29, 3.3, 24)
            deck -= bore
            bezel -= bore
            angles = np.linspace(0, 2*np.pi, 17)
            radial = np.column_stack((np.cos(angles), np.sin(angles)))
            inner = radial * (3.3/cos(np.pi/16))
            outer = 9.5*radial / np.abs(radial).max(axis=1, keepdims=True)
            for n in range(16):
                section = CrossSection([[inner[n], outer[n], outer[n+1], inner[n+1]]])
                wedge = section.extrude(17).translate((x+dx, 0, 20))
                m.convex_collider(f"Recess{i}_{pin}_{n}", wedge, "Ink")
        m.part(f"Ring{i}", bezel, "Ink")
        m.frame(f"Socket{i}", (x, 0, TOP))
        for j, sign in enumerate((-1, 1)):
            end = box(x, sign*26.75, 28.5, 38, 34.5, 17)
            m.convex_collider(f"End{i}_{j}", cover ^ end, "Enamel")
    m.convex_collider("Bridge", cover ^ box(0, 0, 28.5, 50, 88, 17), "Enamel")
    for i, x in enumerate((-72.5, 72.5)):
        m.convex_collider(f"Side{i}", cover ^ box(x, 0, 28.5, 19, 88, 17), "Enamel")
    for i, y in enumerate((-31, 31)):
        head = disk(0, y, 36.5, 3.2, 1)
        deck -= head
        m.part(f"Fixing{i}", head-box(0, y, 37, 7, .9, 1.1), "Steel")
    text = text_solid("AC", 8, 1).rotate((0, 0, -90)).translate((0, 0, TOP-.5))
    inlay(m, "Deck", deck, "Enamel", "Power", text, "Ink")
    m.detail("CaseJoint", surround(164.36, 88.36, 12.18, .27, .89).translate((0, 0, 16.7)), "Ink")
    m.detail("SocketTrim", union(surround(47, 40, 10, .82, .081).translate((x, 0, 37))
                                  for x in (-44, 44)), "Teal")
    m.detail("SocketKeylines", union(box(x, 0, 37.05, .71, 56., .1) for x in (-17, 17)), "Ink")
    smooth_turns(m, "Base", "Deck", "Ring0", "Ring1")
    m.export([*NOTES, "Two paired sockets on 88 mm centres. Each 6.6 mm bore has a closed floor.",
              "The unit screws to the shelf and is supplied from below. Internal wiring is omitted."],
             [ABS, STEEL])


def plug():
    m = model("Plug")
    m.finish(["Ink", "Teal"], tile_mm=38)
    for index, y in enumerate((-9.5, 9.5)):
        pin = disk(0, y, -6.4, 2.2, 12.8) + Manifold.sphere(2.2, 64).translate((0, y, -12.8))
        m.part(f"Prong{index}", pin, "Steel")
        m.capsule_collider(f"Pin{index}", (0, y, -7.5), 2.2, 10.6, "Steel", axis="Z")
        m.frame(f"Tip{index}", (0, y, -15))
    # Match flats on the elbow and grip to their hulls when the plug rolls onto its side.
    shell = lathe([(0, 0), (16, 0), (18, 2), (18, 17), (16, 20), (0, 20)], 16)
    neck = shaft(22, 0, 11, 6.6, 16) - shell
    neck += Manifold.sphere(RADIUS, 40).translate((30, 0, 11))
    grip = lathe([(0, 20), (15, 20), (15, 50), (17, 50), (17, 54), (15, 56), (0, 56)], 16)
    ridges = union(disk(0, 0, z, 16, 1.7, 16) - disk(0, 0, z, 15, 2, 16) for z in (23, 29, 35, 41, 47))
    ring = disk(0, 0, 56, 12.2, 1.) - disk(0, 0, 56, 8.8, 2.)
    inlay(m, "Grip", grip + ridges, "Ink", "Band", ring, "Teal")
    m.part("Sleeve", neck, "Rubber")
    m.part("Elbow", shell, "Ink")
    m.detail("SleeveRibs", union(shaft(x, 0, 11, 6.94, .91) - shaft(x, 0, 11, 6.6, 1.7)
                                 for x in (20, 22.6, 25.2, 27.8)), "Rubber")
    m.detail("MouldedSymbol", text_solid("AC", 4.2, .096).translate((0, 0, 56)), "Teal")
    m.convex_collider("Elbow", shell, "Ink")
    m.convex_collider("Neck", shaft(24, 0, 11, 6.6, 12), "Rubber")
    m.convex_collider("Pull", disk(0, 0, 35, 16, 30, 16), "Rubber")
    m.convex_collider("Top", lathe([(0, 50), (17, 50), (17, 54), (15, 56), (0, 56)], 16), "Rubber")
    m.frame("Tip", (0, 0, -15))
    m.frame("GripCentre", (0, 0, 37))
    smooth_turns(m, "Prong0", "Prong1", "Grip", "Sleeve", "Band", "Elbow")
    m.export([*NOTES, "Right-angle plug. The contact model closes the shallow grooves in the pull grip.",
              "Two 15 mm plated pins spaced 19 mm apart. Dry mechanical fit only."], [ABS, STEEL])


def link():
    m = model("Link")
    m.finish(["Cord"], tile_mm=38)
    tube = shaft(PITCH/2, 0, 0, RADIUS, PITCH)
    # Each joint fits into the recess in the next link. The capsule keeps
    # a round bearing surface when the lead bends against the cabinet.
    ball = Manifold.sphere(RADIUS, 40)
    m.part("Insulation", tube - ball + ball.translate((PITCH, 0, 0)), "Cord")
    # A falling link can travel about 2 mm in one 4 ms physics step.
    m.capsule_collider("Link", (PITCH/2, 0, 0), RADIUS, PITCH, "Cord", contact_offset_mm=2.5)
    smooth_turns(m, "Insulation")
    m.export([*NOTES, "24 mm cord links use spherical joints and capsule contacts along the free span.",
              "Rotational damping of 3/s approximates bending losses in the insulated cable."], [ABS])
    # Resolve light segments against a much heavier shelf during set-down.
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", angularDamping=3., solverPositionIterationCount=96,
           solverVelocityIterationCount=8)
    stage.GetRootLayer().Save()


def _polyline(yaw_offset=0.):
    points = [(30., 0., TOP+11)]
    for yaw, pitch in BENDS:
        direction = Rotation.from_euler("ZY", [yaw+yaw_offset, pitch], degrees=True).as_matrix()[:, 0]
        points.append(points[-1]+PITCH*direction)
    return np.asarray(points)


def anchor():
    """Locate the first clip equidistant from the two keyed sockets."""
    x, y, z = _polyline()[-1]
    mid = sum(OUTLETS)/2
    return mid, 30 + sqrt((x-30)**2+y*y-mid*mid), z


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
    # The cord lies flat along the shelf, then bends around the top edge
    # of the cabinet, with its strain relief entering the rear of the device.
    high = APPLIANCE_Z + 14
    nodes = np.array([start, [44, 256, 5], [10, 334, 5], [-28, 425, 5], [-33, 555, 5],
                      [-32, 635, 5], [-31, 685, 27], [-30, 718, 94], [-31, 735, 180],
                      [-47, 750, high-10], [-86, 754, high], [APPLIANCE_X+71, APPLIANCE_Y, high]])
    length = np.r_[0., np.cumsum(np.linalg.norm(np.diff(nodes, axis=0), axis=1))]
    path = CubicSpline(length, nodes, bc_type=((1, [0., 1., 0.]), (1, [-1., 0., 0.])))(np.linspace(0, length[-1], 97))
    path[:, 1] *= sign
    # Keep the insulation just tangent to the flat counter between guides.
    path[:, 2] = np.maximum(path[:, 2], RADIUS+.1)
    jacket = _insulation(path) - Manifold.sphere(RADIUS+.05, 40).translate(tuple(path[0]))
    saddles = []
    for i, index in enumerate((2, 14, 31, 46)):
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
    segments = np.concatenate((path[:45:3], path[45::2], path[-1:]))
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
    m.finish(["Steel"], tile_mm=68, pattern="brushed")
    footpads(m, 39, 64, (22, 23, 3))
    foot = plate(0, 0, 12, 112, 172, 18, 22, 3)
    gland = shaft(63.5, 0, 14, 6, 15)
    m.part("Foot", foot, "Enamel")
    m.part("CableEntry", gland, "Rubber")
    m.convex_collider("Foot", foot, "Enamel")
    m.convex_collider("CableEntry", gland, "Rubber")
    m.detail("PartingLine", surround(112.46, 172.46, 22.23, .31, .85).translate((0, 0, 8)), "Ink")
    m.detail("StrainRelief", union(shaft(x, 0, 14, 6.43, 1.4) - shaft(x, 0, 14, 6, 2)
                                    for x in (59, 62, 65, 68)), "Ink")
    screws(m, "PedestalBolts", [(56, s*48, 12) for s in (-1, 1)], "Steel", "Ink", side="x")
    return m


def fan():
    m = _appliance("Fan")
    z = 162
    # Stopped rotor, motor and two open wire guards inside a rolled rim.
    motor = shaft(30, 0, z, 29, 52)
    rim = shaft(-6, 0, z, 111, 64) - shaft(-6, 0, z, 107, 70)
    stem = face(37, 0, 96, 23, 39, 150, 9, 2) - motor - rim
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
    # Trim each spoke against the rolled rim, hub and pedestal.
    grill = union(box(24, 0, 0, 4, 218, 4).rotate((a, 0, 0)).translate((0, 0, z))
                  for a in range(0, 180, 30)) - motor - rim - stem
    for name, solid, mat in (("Stand", stem, "Teal"), ("Motor", motor, "Ink"), ("Shroud", rim, "Enamel"),
                             ("Blades", rotor, "Teal"), ("Guard", guard, "Enamel"), ("Back", grill, "Ink"),
                             ("Badge", badge, "Teal")):
        m.part(name, solid, mat)
    m.convex_collider("Stand", stem, "Teal")
    m.convex_collider("Motor", motor, "Ink")
    m.convex_collider("Fan", shaft(-10, 0, z, 111, 72), "Enamel")
    m.detail("ShroudSeam", place(ring(111.45, .69, 2.29, 112), (-32, 0, z), "x"), "Steel")
    m.detail("RearLip", place(ring(111.32, .57, 1.32, 112), (19, 0, z), "x"), "Teal")
    wires = union(plate(0, 65, .49, 1.56, 87.6, .98, .77).rotate((0, 0, a+7.5))
                  for a in range(0, 360, 15))
    m.detail("SafetyWires", place(wires, (-39.95, 0, z), "x"), "Enamel")
    m.detail("GuardTrim", place(ring(108.9, 1.1, .42, 112), (-41., 0, z), "-x"), "Steel")
    m.detail("BadgeRim", place(ring(20.7, 1.49, .44), (-45.5, 0, z), "-x"), "Steel")
    m.detail("Mark", place(text_solid("ARIA", 6.82, .17), (-45.5, 0, z), "-x"), "Enamel")
    for j, y in enumerate((-51., -17., 17., 51.)):
        m.detail(f"ButtonSeat{j}", ring(9.4, 1.21, .35).translate((-29, y, 21)), "Ink")
        m.detail(f"Key{j}", disk(-29, y, 21.58, 8.2, 1.16), "Teal" if j == 3 else "Enamel")
        m.detail(f"Speed{j}", place(text_solid(str(3-j), 5.5), (-29, y, 22.16), roll=-90),
                 "Enamel" if j == 3 else "Ink")
    fins = union(plate(0, 18.7, .25, 2.11, 13, .5, 1.04).rotate((0, 0, a)) for a in range(0, 360, 15))
    m.detail("AirIntake", place(fins, (56, 0, z), "x"), "Steel")
    m.detail("MotorCover", place(ring(27.5, .8, .34), (56, 0, z), "x"), "Steel")
    smooth_turns(m, "Foot", "Shroud", "Blades", "Motor", "Badge", "Stand", "Guard")
    m.export([*NOTES, "Rotor is stopped. Guard, motor and rotor share a rigid body. The outer contact hull closes the grille."],
             [STEEL, ABS])


def radio():
    m = _appliance("Radio")
    m.finish(["Maple"], tile_mm=154, pattern="wood")
    outer = plate(0, 0, 85, 108, 222, 128, 13, 3)
    inner = plate(0, 0, 85, 98, 212, 118, 10)
    m.part("Cabinet", outer-inner, "Maple")
    m.convex_collider("Housing", outer, "Maple")
    speaker = shaft(-28, 50, 85, 47, 42) ^ inner
    m.part("Driver", speaker, "Ink")
    bezel = shaft(-56, 50, 85, 51, 4)-shaft(-56, 50, 85, 48, 5)
    m.part("Bezel", bezel, "Steel")
    m.coating("Cloth", (.074, .074, .058), .76)
    m.finish(["Cloth"], tile_mm=52, pattern="acoustic")
    m.detail("DriverCloth", shaft(-59.11, 50, 85, 47.58, .22), "Cloth")
    m.detail("Beading", place(ring(49.9, 2.27, 1.27), (-58., 50, 85), "-x"), "Steel")
    grille = shaft(-56.5, 50, 85, 48, 5)
    slots = union(face(-58.5, 50, 85+z, 2, 84, 2, .8) for z in range(-42, 45, 6))
    # Flush alternating weave painted over the protective grille.
    inlay(m, "Speaker", grille, "Ink", "Grille", slots, "Teal")
    m.convex_collider("Speaker", grille, "Ink")
    display = face(-55, -50, 115, 2, 83, 35, 4)
    band = text_solid("FM", 8, 1).rotate((90, 0, -90)).translate((-56.4, -18, 115))
    ticks = union(box(-56, -37-4*i, 116, 1, 1, 7+4*(i % 4 == 0)) for i in range(13))
    inlay(m, "Dial", display, "Ink", "Ticks", ticks+band, "Enamel")
    m.detail("GlassTrim", place(surround(87., 39., 6., 1.97, 1.8), (-54, -50, 115), "-x"), "Steel")
    m.detail("Needle", box(-56.13, -53, 116, .26, .79, 25), "Teal")
    m.detail("Frequencies", union(place(text_solid(s, 3.38), (-56, y, 106), "-x")
                                   for s, y in zip(("88", "94", "100", "108"), (-37, -53, -69, -85))), "Enamel")
    m.detail("Selector", union(place(text_solid(s, 4.5), (-54, y, 39), "-x")
                               for s, y in (("VOL", -25), ("TUNE", -73))), "Ink")
    m.detail("FrontSeam", place(surround(195, 119, 6, .87, .18), (-54, 0, 85), "-x"), "Ink")
    sticker(m, "Model", (54, -57, 76), 64, 21, data_plate("FM 8", "RADIO", dark=True), side="x")
    m.detail("RearVent", union(place(plate(0, 0, .14, 3., 59, .28, 1.45), (54, y, 90), "x")
                               for y in range(14, 88, 6)), "Ink")
    m.convex_collider("Display", display, "Ink")
    for i, y in enumerate((-25, -73)):
        knob = shaft(-63, y, 64, 16, 18)
        line = box(-72, y, 74, 1, 2, 11)
        inlay(m, f"Knob{i}", knob, "Enamel", f"Line{i}", line, "Ink")
        m.convex_collider(f"Knob{i}", knob, "Enamel")
        m.detail(f"DialSeat{i}", place(ring(18.6, 2.53, .8), (-54, y, 64), "-x"), "Steel")
        m.detail(f"DialBand{i}", place(ring(16.32, .43, 1.44), (-70, y, 64), "-x"), "Steel")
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
        # At a 24 mm pitch this admits a minimum bend radius of 22 mm.
        # Tighter angular stops can jam the slack lead as the plug comes down.
        joint.CreateConeAngle0LimitAttr(66.)
        joint.CreateConeAngle1LimitAttr(66.)
    return joint


def _axis(deg):
    return Gf.Quatf(cos(radians(deg/2)), 0., 0., sin(radians(deg/2)))


def _lead(assy, side, run_body, x):
    ax, ay, az = anchor()
    sign = SIDES[side]
    # The two pins constrain the plugs to opposite orientations. Bend the
    # free span to meet the same guide whichever of the outlets it starts in.
    dx, dy = _polyline()[-1, :2] - (30, 0)
    correction = degrees(atan2(sign*(x-ax), ay-30) - atan2(dy, dx))
    points = _polyline(correction)
    yaw = sign*90
    rotation = Rotation.from_euler("z", yaw, degrees=True)
    parent = assy.body(side+"Plug", (x, 0, TOP), source="Plug")
    UsdGeom.XformCommonAPI(parent).SetRotate(Gf.Vec3f(0, 0, yaw))
    joint_at = (30, 0, 11)
    for n, (angle, pitch) in enumerate(BENDS):
        start = rotation.apply(points[n])+[x, 0, 0]
        body = assy.body(f"{side}Cord{n}", start, source="Link")
        UsdGeom.XformCommonAPI(body).SetRotate(Gf.Vec3f(0, pitch, yaw+angle+correction))
        _attach(assy.stage, parent, body, joint_at, (0, 0, 0), flexible=True)
        parent = body
        joint_at = (PITCH, 0, 0)
    end = _attach(assy.stage, parent, run_body, joint_at, (ax, sign*ay, az), flexible=True)
    end.CreateLocalRot1Attr(_axis(sign*90))


def assemble():
    assy = Assembly(FOLDER, "Supply")
    assy.body("Sofa", (210, 0, -SHELF))
    cabinet = assy.body("Console", (0, 0, -SHELF))
    hub = assy.body("Hub", (sum(OUTLETS)/2, 0, 0))
    mount = UsdPhysics.FixedJoint.Define(assy.stage, "/Supply/Screws")
    mount.CreateBody0Rel().SetTargets([cabinet.GetPath()])
    mount.CreateBody1Rel().SetTargets([hub.GetPath()])
    mount.CreateLocalPos0Attr(Gf.Vec3f(.044, 0, SHELF/1000))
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
                position = (APPLIANCE_X, sign*APPLIANCE_Y, APPLIANCE_Z)
                body = assy.body(item, position)
                inlet = (APPLIANCE_X+71, sign*APPLIANCE_Y, APPLIANCE_Z+14)
                _attach(assy.stage, runs[side], body, inlet, (71, 0, 14))
    assy.save([*NOTES, "Identical two-pin plugs serve a fan and radio. Appliance positions and socket assignments vary independently.",
               "Each lead has ten 24 mm flexible links, a long section held by weighted cable guides, and a fixed rear gland."],
              [ABS, STEEL, BEECH])


def build():
    console()
    sofa()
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
