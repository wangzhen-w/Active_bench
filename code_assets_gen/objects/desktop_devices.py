"""Mouse, folding webcam, and common USB cable parts. Distances are millimetres."""

from math import pi

from manifold3d import Manifold, Mesh64
import numpy as np
from pxr import Sdf, Usd
from scipy.interpolate import PchipInterpolator

from .craft import ABS, ESTIMATES, STEEL, disk, smooth_turns, text_solid
from .model import Model, REFERENCES, _physx, box, connector_materials, face, plate, shaft, union, usb_mark
from .trim import data_plate, place, ring, screws, sticker
from .usb_drive import _plug as type_a


FOLDER = "wired_desktop"
PITCH = 14.
RADIUS = 1.9
SOURCES = [
    "https://www.logitech.com/pt-br/products/mice/b100-usb-business-mouse.910-001439.html",
    "https://www.logitech.com/assets/46735/4/hd-webcam-c270.pdf",
    "https://downloads.perixx.com/manuals/PERIBOARD-409_.pdf",
    *REFERENCES, ABS, STEEL,
]
NOTES = [
    ESTIMATES,
    "Original peripherals. B100 and C270 are size and construction references. The keyboard is a 60% layout.",
    "Short desk leads. Mechanical mating only. Switches, scroll wheel and folded monitor clip are at rest.",
    "Microtexture, seam lines, tread grooves, screw heads and lettering share their substrate's contact envelope.",
]


def _device(name):
    m = Model(f"{FOLDER}/{name}", name)
    m.material("Charcoal", (.023, .028, .036), .45, 0., 1050, (.51, .36))
    m.material("Boot", (.012, .015, .02), .58, .0, 1210, (.68, .50))
    m.material("Satin", (.32, .36, .40), .32, .83, 7800, (.36, .29))
    m.material("Lens", (.008, .022, .041), .105, .35, 2390)
    m.material("Pearl", (.747, .762, .739), .39, .0, 1060, (.45, .32))
    m.material("Teal", (.013, .253, .241), .34, .05, 1050)
    m.finish(["Charcoal", "Pearl", "Boot"], tile_mm=28.)
    m.gloss(["Lens"], roughness=.08)
    return m


def _boot(length, radius=3.3, *, at_plug=False):
    """Tapered strain relief with alternating shallow grooves and a rounded wire end."""
    boot = Manifold.cylinder(length, radius, RADIUS+.3, circular_segments=40).rotate((0, 90, 0))
    slots = union(shaft(x, 0, 0, radius+.1, .76) for x in np.arange(3., length-1., 2.3))
    boot = boot - slots + shaft(length/2, 0, 0, RADIUS+.19, length)
    ball = Manifold.sphere(RADIUS, 32).translate((length, 0, 0))
    return boot+ball if at_plug else boot-ball


def _mouse_shape():
    # Horizontal sections of an asymmetric palm swell. The high point sits
    # behind the wheel. The low, slightly squared nose carries the two keys.
    profile = np.array([
        [.8, -1, 49, 25], [2, -.6, 53, 28], [5, 0, 55, 29.5], [12, 0, 56, 30.3],
        [18, -.4, 55.6, 30.6], [22, -1.8, 53, 30], [26, -5, 48, 28.2],
        [30, -8, 41, 25.6], [34, -11, 33, 20.5], [37, -14, 20, 12], [38.4, -15, 8, 4.7],
        [38.65, -15, 1.9, 1.1],
    ])
    z = np.linspace(.8, 38.65, 44)
    x, rx, ry = PchipInterpolator(profile[:, 0], profile[:, 1:], axis=0)(z).T[:, :, None]
    n = 72
    a = np.arange(n)*2*pi/n
    xy = np.stack((x+rx*np.cos(a), ry*np.sin(a)*(1+.15*np.cos(a)**2)), axis=2)
    xyz = np.dstack((xy, np.broadcast_to(z[:, None], xy.shape[:2]))).reshape((-1, 3))
    faces = []
    for i in range(len(xyz)-n):
        j = i+1 if (i+1) % n else i+1-n
        faces.extend(((i, j, j+n), (i, j+n, i+n)))
    for j in range(1, n-1):
        k = len(xyz)-n
        faces.extend(((0, j+1, j), (k, k+j, k+j+1)))
    return Manifold(Mesh64(xyz, np.array(faces, dtype=np.uint64)))


def mouse():
    m = _device("Mouse")
    m.material("Glide", (.58, .63, .65), .34, 0., 2190, (.24, .16), .01)
    m.material("Board", (.023, .104, .068), .51, .0, 1840)
    m.material("Side", (.078, .102, .122), .60, .0, 1090, (.75, .58))
    m.finish(["Side"], tile_mm=25, pattern="powder")
    raw = _mouse_shape()
    shell = raw - raw.scale((.965, .938, .898)).translate((0, 0, 2.15))
    wheel = disk(0, 0, 0, 10.6, 7.25).rotate((90, 0, 0)).translate((25, 0, 24))
    slot = plate(25, 0, 26, 23., 9., 27, 3.8)
    seam = box(0, 0, 0, 145, 90, 48).rotate((0, 4, 0)).translate((0, 0, -7.5))
    cap, band = shell.split(seam)
    bottom, grip = cap.split(box(0, 0, 1, 130, 80, 6.4))
    eye = plate(3, 0, 1, 14, 10, 6, 4.)
    m.part("Floor", bottom-eye, "Charcoal")
    m.part("SensorWindow", plate(3, 0, 2, 14, 10, 1.8, 4.), "Lens")
    m.detail("Aperture", place(ring(3.6, 1.35), (3, 0, 1.1), "-z"), "Charcoal")
    m.part("SideGrips", grip, "Side")
    # Leave the inset beneath the key edges visible in the button gaps.
    slots = box(29, 0, 29, 58, .84, 33) + box(.3, 0, 35, .8, 80, 46)
    m.part("Keybed", ((band ^ slots)-slot)-wheel, "Charcoal")
    m.part("Keys", (band-slots)-slot-wheel, "Pearl")
    rim = box(0, 0, 0, 145, 90, .87).rotate((0, 4, 0)).translate((0, 0, 16.68))
    m.detail("MouldLine", (shell ^ rim).scale((1.002, 1.004, 1)), "Charcoal", angle=0)
    # Wheel tread, hub and the recessed cradle below the two button lips.
    m.part("Tyre", wheel, "Boot")
    tread = union(box(0, 0, 10.71, .65, 6.87, .29).rotate((0, a, 0))
                  for a in range(0, 360, 9)).translate((25, 0, 24))
    m.detail("Tread", tread, "Charcoal")
    m.detail("Hubs", union(place(ring(10.38, 1.21, .23), (25, s*3.62, 24), side)
                           for s, side in ((1, "y"), (-1, "-y"))), "Teal")
    m.part("Cradle", ((slot - plate(25, 0, 27, 22.2, 8.1, 27, 3.4)) ^ raw)-wheel, "Charcoal")
    mark = ring(4.3, 1.03, 10).translate((-15, 0, 31))
    mark += box(-15, 0, 36, 2.8, 1.1, 10)
    m.detail("Inlay", ((raw ^ mark).translate((0, 0, .048)) - raw), "Teal", angle=0)

    m.part("PCB", plate(3, 0, 6.8, 64, 34, 1.6, 2.), "Board")
    m.part("Switches", union(box(29, y, 10.8, 11, 5, 6.4) for y in (-12, 12)), "Charcoal")
    m.part("Optics", box(3, 0, 4.45, 13, 9, 3.1), "Charcoal")
    m.part("BalanceWeight", plate(-18, 0, 9.1, 20, 30, 3, 2.1), "Satin")
    pads = []
    for i, x in enumerate((-33., 33.)):
        for j, y in enumerate((-12., 12.)):
            pads.append(plate(x, y, .4, 8, 14, .8, 3.7, .17))
            m.collider(f"Foot{i}{j}", (x, y, .4), (7, 13, .8), "Glide")
    m.part("Skates", union(pads), "Glide")
    screws(m, "Base", [(-39., 0., .8), (39., 0., .8)], "Satin", "Charcoal", side="-z", radius=1.5)
    sticker(m, "Serial", (-16, 0, .8), 30, 11, data_plate("M 110", "OPTICAL", dark=True), side="-z", roll=90)
    relief = _boot(14., 3.7).translate((54., 0, 11.))
    m.part("Relief", relief-raw, "Boot")
    # Give the two narrow grip surfaces their own hull vertex budgets.
    # A single cooked hull flattens this rounded shell at the finger pads.
    hull = raw
    for i, y in enumerate((-33., 33.)):
        side, hull = hull.split(box(0, y, 20., 122., 12., 42.))
        m.convex_collider(f"Cheek{i}", side, "Side", cook_scale=4.)
    m.convex_collider("Mouse", hull, "Side")
    m.convex_collider("Wheel", wheel, "Boot")
    m.convex_collider("Gland", relief, "Boot")
    m.frame("Outlet", (68, 0, 11))
    smooth_turns(m, "Keys", "SideGrips", "Floor", "Relief", "Tyre")
    m.export([*NOTES, "113 mm class hollow shell, steel balance slug, FR4 board and four PTFE feet.",
              "Three adjoining hulls follow the finger grips and button shells."], SOURCES)


def webcam():
    m = _device("Webcam")
    # The folded foot rests on the padded saddle at the top of the display.
    for i, x in enumerate((-6., 36.)):
        centre = (x, 0, .9)
        m.part(f"Pad{i}", plate(*centre, 12, 30, 1.8, 2., .4), "Boot")
        m.collider(f"Pad{i}", centre, (11.5, 29.5, 1.8), "Boot")
    sole = plate(15, 0, 4.6, 62, 36, 5.6, 5, .8)
    m.part("Sole", sole, "Charcoal")
    m.convex_collider("Sole", sole, "Charcoal")
    m.detail("Edge", plate(15, 0, 4.65, 62.23, 36.23, .51, 5), "Boot")
    arm = plate(16, 0, 0, 46, 30, 5.1, 4.2, .51).translate((-16, 0, 0))
    arm = arm.rotate((0, 9, 0)).translate((16, 0, 13.65))
    barrel = disk(0, 0, 0, 4.8, 32.).rotate((90, 0, 0)).translate((37, 0, 12.2))
    hinge = disk(0, 0, 0, 4.1, 26.).rotate((90, 0, 0)).translate((-1., 0, 17.3))
    m.part("Clip", (arm+barrel+hinge)-sole, "Charcoal")
    for i, s in enumerate((-1, 1)):
        side = "y" if s == 1 else "-y"
        m.detail(f"Pivot{i}", place(ring(3.82, .78, .24), (37., s*16., 12.2), side), "Satin")
        m.detail(f"Pin{i}", place(disk(0, 0, .112, 1.93, .224), (37., s*16., 12.2), side), "Boot")
    m.convex_collider("Clip", arm+barrel+hinge, "Charcoal")

    case = face(2, 0, 38, 23, 73, 31.5, 14.9, 2.1)
    inner = face(0, 0, 38, 22, 69, 27.5, 13.35)
    m.part("Housing", case-inner, "Charcoal")
    m.part("Bracket", box(-1., 0, 21.8, 8., 19., 4.) - hinge - case - arm, "Charcoal")
    m.convex_collider("Housing", case, "Charcoal")
    # Microphone perforations on the left. The recessed lens looks along -X.
    bezel = face(-10.1, 0, 38, 1.2, 68.5, 26.8, 12.94, .32)
    grille = union(shaft(-10, y, z, .61, 3) for y in (20, 22.1, 24.2, 26.3)
                   for z in (35.9, 38., 40.1))
    m.part("Bezel", bezel-shaft(-10, -14., 38., 10.61, 4)-grille, "Boot")
    m.part("Screen", face(-9.15, 23, 38, .7, 12.3, 8., 3.8), "Charcoal")
    barrel = shaft(-10.8, -14., 38., 10.6, 5.6) - shaft(-12., -14., 38., 6.26, 4.)
    m.part("Barrel", barrel, "Charcoal")
    m.part("Trim", place(ring(10.43, .48, .16), (-13.6, -14., 38.), "-x"), "Satin")
    glass = Manifold.sphere(12., 72).translate((-1.9, -14., 38.)) ^ shaft(-12., -14., 38., 6.19, 4.)
    m.part("Glass", glass, "Lens")
    m.detail("Focus", place(ring(7.67, .28, .16), (-13.6, -14., 38.), "-x"), "Boot")
    m.detail("Status", face(-10.77, -28., 38., .14, 1.47, 4., .67), "Lens")
    m.detail("Resolution", place(text_solid("HD", 3.), (-10.7, 7., 38.), "-x"), "Pearl")
    m.detail("RadialTrim", place(ring(9.42, .48, .16), (-13.6, -14., 38.), "-x"), "Boot")
    m.collider("Barrel", (-11., -14., 38.), (5.8, 19.6, 19.6), "Charcoal")
    m.collider("Bezel", (-10.1, 0., 38.), (1.2, 61., 23.), "Boot")
    m.part("PCB", box(.6, 0, 38, 1.6, 50, 18), "Charcoal")
    m.part("Relief", _boot(13.).translate((13.5, -13, 37)), "Boot")
    m.collider("Gland", (20., -13, 37), (13., 5.8, 5.8), "Boot")
    m.frame("Outlet", (26.5, -13, 37))
    screws(m, "Back", [(13.5, y, 38) for y in (26, -26)], "Satin", "Boot", side="x", radius=1.38)
    sticker(m, "Model", (13.5, 6, 38), 23, 8, data_plate("C 72", "HD CAMERA", dark=True), side="x")
    smooth_turns(m, "Housing", "Sole", "Barrel", "Glass", "Clip", "Bezel", "Relief")
    m.export([*NOTES, "The compact hinged foot and camera housing form a single supported rigid body."], SOURCES)


def gland():
    m = _device("Gland")
    m.part("Collar", face(1.2, 0, 0, 2.4, 12, 7.2, 2.4, .26), "Charcoal")
    m.part("Sleeve", _boot(12.).translate((2.4, 0, 0)), "Boot")
    m.collider("Root", (1.2, 0, 0), (2.4, 11.8, 7.1), "Charcoal")
    m.collider("Sleeve", (8.4, 0, 0), (12., 5.9, 5.9), "Boot")
    m.frame("Outlet", (14.4, 0, 0))
    smooth_turns(m, "Collar", "Sleeve")
    m.export(NOTES, SOURCES)


def plug():
    m = _device("Plug")
    connector_materials(m)
    m.material("Ink", (.045, .051, .058), .52, .0, 1040)
    m.material("Grip", (.016, .021, .028), .58, .0, 1210, (.88, .72), .02)
    m.finish(["Grip"], tile_mm=27., pattern="powder")
    type_a(m)
    # The drawn metal shield continues inside the overmould by 2.2 mm.
    grip = face(-9, 0, 0, 30, 15.6, 8.4, 2.1, .81) - face(-23, 0, 0, 3, 12.1, 4.62, .47)
    m.part("Grip", grip, "Grip")
    m.collider("Grip", (-9., 0, 0), (29.8, 15.6, 8.4), "Grip")
    m.detail("Trident", usb_mark().scale((1.31, 1.31, 3.)).translate((-12, 0, 4.23)), "Ink")
    m.detail("Joint", face(-21.8, 0, 0, .45, 15.76, 8.56, 2.2), "Charcoal")
    m.detail("Knurl", union(face(x, 0, 0, .71, 15.9, 8.8, 2.2)
                            for x in (-4.4, -2.7, -1., .7, 2.4, 4.1)), "Grip")
    m.part("Boot", _boot(13., 3.71, at_plug=True).translate((6., 0., 0.)), "Boot")
    m.collider("Boot", (12.5, 0, 0), (13., 6.2, 6.2), "Boot")
    m.frame("GripCentre", (-9., 0, 0))
    m.frame("Outlet", (19., 0, 0))
    smooth_turns(m, "Shield", "Grip", "Boot")
    m.export([*NOTES, "USB-A shell, tongue, contact strips and detent windows match the mini PC."], SOURCES)


def cable_link(m, pitch, radius, notes):
    """One damped link. Its local +X runs between successive cable joints."""
    ball = Manifold.sphere(radius, 32)
    tube = shaft(pitch/2, 0, 0, radius, pitch)
    m.part("Jacket", tube-ball+ball.translate((pitch, 0, 0)), "PVC")
    # Narrow crossing capsules can overlap by half a wire diameter in PhysX.
    # Cook a round-ended hull at a larger local scale for finer contact detail.
    points = []
    angles = np.arange(14)*2*pi/14
    for tip, sign in ((0., -1.), (pitch, 1.)):
        for t in (0., pi/4):
            x = tip + sign*radius*np.sin(t)
            r = radius*np.cos(t)
            points.extend((x, r*np.cos(a), r*np.sin(a)) for a in angles)
        points.append((tip + sign*radius, 0., 0.))
    m.convex_collider("Core", Manifold.hull_points(np.array(points)), "PVC", cook_scale=50.)
    smooth_turns(m, "Jacket")
    m.export([*NOTES, notes, "Round-ended hulls follow the flexible wire along its entire length."], SOURCES)
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    root = stage.GetDefaultPrim()
    root.CreateAttribute("cable:pitch", Sdf.ValueTypeNames.Double).Set(pitch*.001)
    root.CreateAttribute("cable:radius", Sdf.ValueTypeNames.Double).Set(radius*.001)
    _physx(root, "RigidBody", linearDamping=9., angularDamping=67., sleepThreshold=.00019,
           solverPositionIterationCount=80, solverVelocityIterationCount=4)
    stage.GetRootLayer().Save()


def lead():
    m = Model(f"{FOLDER}/Lead", "Lead")
    m.material("PVC", (.014, .018, .023), .51, .0, 1460, (.49, .33), .01)
    m.finish(["PVC"], tile_mm=30.)
    cable_link(m, PITCH, RADIUS, "14 mm pitch, 3.8 mm outside diameter. Effective density includes stranded copper.")
