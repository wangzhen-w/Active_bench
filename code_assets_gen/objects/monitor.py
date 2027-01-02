"""Desktop monitor, compact keyboard and a jointed low voltage power lead.

Product coordinates in mm, facing -X. The underside connectors share a sloping
mounting rail. +X in the plug frame points from the strain relief to the tip.
"""

from dataclasses import dataclass
from math import cos, radians, sin

from manifold3d import Manifold
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics
from scipy.spatial.transform import Rotation

from .craft import ABS, ALUMINIUM, BEECH, ESTIMATES, disk, smooth_turns, text_solid
from .instrument_parts import Assembly
from .model import Model, _physx, box, face, plate, shaft, union
from .trim import data_plate, place, ring, screws, sticker, surround

SOURCES = [ABS, ALUMINIUM, BEECH]
NOTES = [
    ESTIMATES, "Original 16:9 desktop display. The pedestal is bolted to the raised shelf.",
    "The rail has a proprietary low voltage two-contact inlet and two unused signal ports.",
    "The sprung contacts use compliant contact surfaces. No electrical behaviour is modelled.",
    "Data port cavities are blind at the inner connector. Fine surface details share a collision envelope.",
    "Tinted finishes share the same substrate density. Each bay arrangement has its own inertia.",
]
RAIL = (-78., 0., 175.)
TILT = -50.
BAY_WIDTH = 42.98
LEAD = "monitor_lead"
GRAPHITE = (.039, .050, .068)


@dataclass(frozen=True)
class Display:
    badge: str
    shell: tuple[float, float, float]
    wood: tuple[float, float, float]
    metal: tuple[float, float, float]
    corner_mm: float
    base_corner_mm: float
    bay_shift_mm: float
    lettering: str = "Pearl"


# The same three connector modules fit every chassis. The trim and the
# location of the whole I/O cluster are independent of the power bay order.
DISPLAYS = {
    "graphite": Display("N O R T H", GRAPHITE, (.36, .165, .061), (.51, .55, .61), 7, 16, 0),
    "ivory": Display("O R B I T", (.86, .80, .66), (.56, .345, .158), (.63, .51, .36), 14, 51, -6, "Ink"),
    "teal": Display("T I D E", (.023, .15, .15), (.18, .067, .026), (.25, .31, .35), 4, 6, 6),
}


def _paint(m, shell=GRAPHITE):
    m.material("Shell", shell, .39, .05, 1050, (.52, .38))
    m.material("Ink", (.009, .013, .021), .45, .03, 1090, (.47, .36))
    m.material("Pearl", (.71, .74, .77), .37, .05, 1060, (.48, .37))
    m.material("Feet", (.016, .019, .023), .71, 0, 1100, (.97, .79), .02)
    m.finish(["Shell", "Ink"], tile_mm=82.)


def _bay(y, width):
    return face(12., y, 0, 24., width, 42., 1.2, .38)


def _connector(m, lettering):
    """All three faces are the same size. Swap the whole bay including its collision shapes."""
    turn = (0., TILT, 0.)
    group = "Inlet"

    def add(name, solid, mat):
        m.part(name, solid.rotate(turn), mat, group)

    def hit(name, center, size, mat):
        x, y, z = center
        t = radians(TILT)
        m.collider(name, (x*cos(t)+z*sin(t), y, z*cos(t)-x*sin(t)), size, mat, group, turn)

    m.material("Gold", (.99, .61, .012), .38, .04, 1310, (.34, .22))
    m.material("Clip", (.56, .58, .61), .25, .92, 7900, (.19, .13), .0, (1750., .8))
    m.material("Brass", (.76, .46, .14), .28, .91, 8400)
    shell = _bay(0, BAY_WIDTH)
    cutout = face(8., 0, 0, 20., 26., 18., 3.3)
    # A 10 mm plug has 0.50 mm running clearance on each broad face.
    bore_height = 11.
    bore = face(7.7, 0, 0, 19., 20., bore_height, 2.1)
    add("Case", shell - cutout, "Shell")
    add("Collar", face(.7, 0, 0, 2.6, 26., 18., 3.3, .45) - bore, "Gold")
    # The lining has seats for the pin roots and both stamped springs.
    pins = union(shaft(13.65, y, 0, 1.03, 7.3) for y in (-4.8, 4.8))
    leaves = [box(0, 0, 0, 6., .57, 4.).rotate((0, 0, -sign*13.)).translate((7., sign*9.56, 0))
              for sign in (-1, 1)]
    lining = face(10., 0, 0, 16., 26., 18., 3.3) - bore - box(9., 0, 0, 9., 23., 5.)
    add("Lining", lining - pins - union(leaves), "Ink")
    add("Pins", pins, "Brass")
    # Deep pin tips share the clearance inside the contact tunnels.
    hit("EndStop", (20.5, 0, 0), (7., 42.96, 42.), "Ink")
    for i, sign in enumerate((-1, 1)):
        # Only the collar projects 0.6 mm beyond the case. Stop its flat lip
        # at the 0.45 mm bevel so a pitched plug can bear on the metal rim.
        hit(f"Side{i}", (8.5, sign*15.73, 0), (17., 11.46, 42.), "Shell")
        hit(f"Lip{i}", (-.3, sign*11.275, 0), (.6, 2.55, 11.4), "Gold")
        edge = 8.55 - bore_height/2
        hit(f"Edge{i}", (8.2, 0, sign*(8.55 - edge/2)), (17.6, 20., edge), "Gold")
        hit(f"Outer{i}", (8.5, 0, sign*14.775), (17., 20., 12.45), "Shell")
        # The two spring ramps bear against the front barrel for a friction fit.
        add(f"Leaf{i}", leaves[i], "Clip")
        # Preserve the thickness of the 0.57 mm spring through collision cooking.
        orient = Rotation.from_euler("YZ", (TILT, -sign*13.), degrees=True)
        c = radians(TILT)
        m.collider(f"Leaf{i}", (7*cos(c), sign*9.56, -7*sin(c)), (6., .57, 4.), "Clip", group,
                   tuple(orient.as_euler("xyz", degrees=True)))
    # Lettering lies in the plane of the underside, aligned with the long axis of the screen.
    add("Label", text_solid("DC IN", 5.2).rotate((90, 0, -90)).translate((0, 0, 14.)), lettering)
    for group, ysize, zsize, label in (("Video", 17., 5.2, "HD"), ("Aux", 11., 4., "AUX")):
        hole = face(3., 0, 0, 9., ysize, zsize, 1.1)
        add("Case", shell - hole, "Shell")
        add("Rim", face(-.23, 0, 0, .46, ysize+2., zsize+2., 1.6) - hole, "Alloy")
        add("Signal", face(4., 0, 0, 7., ysize-2.1, 1.2, .32), "Ink")
        add("Label", text_solid(label, 5.2).rotate((90, 0, -90)).translate((0, 0, 14.)), lettering)
        hit("Connector", (11.8, 0, 0), (24.4, 42.97, 42.), "Shell")
    # The retaining clips travel with each of the three interchangeable modules.
    for group in ("Inlet", "Video", "Aux"):
        trim = surround(41.9, 40.9, 1.1, .52, .085)
        m.detail("Reveal", place(trim, (0, 0, 0), "-x").rotate(turn), "Ink", group)
        contacts = union(place(ring(1.55, .78, .17), (0, y, -15), "-x") for y in (-15, 15))
        m.detail("BayPins", contacts.rotate(turn), "Alloy", group)


def _enclosure(m, style, lean, foot):
    """Perimeter seam, VESA fixing points and speaker grilles on the back of the tilted panel."""
    rot = Rotation.from_euler("xyz", lean, degrees=True)
    side = (rot * Rotation.from_euler("xyz", (90, 0, 90), degrees=True)).as_euler("xyz", degrees=True)

    def point(y, z):
        return rot.apply((20, y, z)) + foot

    def back(name, shape, mat, y=0, z=110.5):
        m.detail(name, place(shape, point(y, z), side), mat)

    radius = style.corner_mm
    edge = surround(392.4, 221.4, radius+.2, .32, .85)
    m.detail("EdgeSeam", place(edge, (6, 0, 110.5), "x").rotate(lean).translate(foot), "Ink")
    back("CaseReturn", surround(385, 214, max(radius-3, 2), .61), "Ink")
    back("MountSeal", surround(125, 124, 10, 1.25, .24), "Ink", z=103.)
    back("MountPad", plate(0, 0, .26, 122, 121, .52, 9, .18), "Shell", z=103.)
    screws(m, "ThreadedInserts", (point(y, z)+rot.apply((.52, 0, 0))
                                    for y in (-50, 50) for z in (53, 153)),
           "Alloy", "Ink", side=side, radius=3.6)
    screws(m, "CaseScrews", (point(y, z) for y in (-178, 178) for z in (25, 189)),
           "Alloy", "Ink", side=side, radius=2.51)
    for i, sign in enumerate((-1, 1)):
        slots = union(plate(0, y, .08, 78, 1.7, .16, .8) for y in range(-9, 10, 3))
        back(f"Speaker{i}", slots, "Ink", y=sign*123, z=53)
    back("Wordmark", text_solid(style.badge, 10, .24), style.lettering, z=177)
    model = style.badge.replace(" ", "")
    sticker(m, "PanelTag", point(-123, 92), 74, 25, data_plate(model, "LCD MONITOR", dark=True), side=side)
    back("Controller", disk(0, 0, .25, 8.1, .5), "Ink", y=169, z=89)
    back("Button", disk(0, 0, .69, 6.4, .38), "Shell", y=169, z=89)
    back("Menu", union(plate(0, z, .29, 9, 3, .58, 1.4) for z in range(-12, 13, 8)), "Ink", y=169, z=119)
    frame = place(surround(375.4, 212.65, 3.6, 1.65, .14), (0, 0, 113), "-x")
    m.detail("LCDSeal", frame.rotate(lean).translate(foot), "Ink")


def _screen(m, hinge, style, bays):
    # The flat panel leans back a little. The full-width rail below has a steeper bevel.
    lean = (0., 11., 0.)
    foot = (-96., 0., 191.)
    m.material("LCD", (.013, .024, .039), .23, .37, 1960, (.32, .24))
    m.finish(["LCD"], tile_mm=366., pattern="screen")
    m.material("Backlight", (.21, .24, .26), .36, .13, 550)
    m.material("Standby", (.98, .18, .005), .23, .22, 1230)

    # The sockets interchange in a common envelope. Cut one pocket per
    # mounting position so the same screen parts fit all three port layouts.
    rails = ((-194., bays[0]-21.5), (bays[-1]+21.5, 194.))
    sections = [((left+right)/2, right-left) for left, right in rails]

    def bay(y, width):
        return _bay(y, width).rotate((0., TILT, 0.)).translate(RAIL)

    pockets = union([bay(c, d) for c, d in sections] + [bay(y, BAY_WIDTH) for y in bays])

    def panel(name, solid, mat, cut=None):
        placed = solid.rotate(lean).translate(foot)
        m.part(name, placed if cut is None else placed - cut, mat)

    radius = style.corner_mm
    outer = face(10., 0, 110.5, 20., 392., 221., radius, .95)
    recess = face(1., 0, 113., 5., 372., 209.25, 2.)
    inside = face(10.9, 0, 110.5, 14.8, 387., 216., radius-1.5)
    vents = union(face(19, y, 200., 6., 2.25, 18., 1.) for y in range(-147, 148, 6))
    panel("Panel", outer - recess - inside - vents, "Shell", pockets + hinge)
    panel("Glass", face(2.1, 0, 113., 2.8, 372., 209.25, 2., .3), "LCD")
    # Trim the diffuser to the case cavity, including its tighter top corners.
    guide = face(7., 0, 112., 7., 381., 212., 2.) ^ inside
    panel("LightGuide", guide, "Backlight", pockets)
    panel("Grille", box(17.7, 0, 200, 1.2, 300, 19), "Ink")
    panel("Light", shaft(-.19, -168., 4.4, 1.22, .38), "Standby")
    panel("Badge", text_solid(style.badge, 3.7).rotate((90, 0, -90)).translate((0, 0, 4.2)), style.lettering)
    t = radians(lean[1])
    m.collider("Panel", (foot[0] + 10*cos(t) + 110.5*sin(t), 0, foot[2] - 10*sin(t) + 110.5*cos(t)),
               (20, 391., 220.), "Shell", angles=lean)
    # Join the three modular bays to the fixed sections of the rail.
    for i, (c, d) in enumerate(sections):
        m.part(f"Rail{i}", bay(c, d), "Shell")
        m.collider(f"Rail{i}", (RAIL[0]+12*cos(radians(TILT)), c, RAIL[2]-12*sin(radians(TILT))),
                   (24., d, 42.), "Shell", angles=(0, TILT, 0))
    _connector(m, style.lettering)
    _enclosure(m, style, lean, foot)
    m.frame("Insertion", (0., 0., 0.))
    UsdGeom.Xformable(m.geometry.GetDefaultPrim().GetChild("Insertion")).AddRotateYOp().Set(TILT)


def _stand(m, style):
    m.material("Wood", style.wood, .46, 0, 680, (.53, .4))
    m.finish(["Wood"], tile_mm=250., pattern="wood")
    m.material("Alloy", style.metal, .32, .9, 2700, (.44, .32))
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
    base = plate(43., 0, 75.5, 120., 202., 5., style.base_corner_mm, .9)
    m.part("Base", base, "WeightedBase")
    m.convex_collider("Base", base, "WeightedBase")
    column = plate(24, 0, 180., 31, 57, 204., 8.) - plate(24, 0, 180., 27, 53, 206., 6.)
    throat = face(24, 0, 130., 35., 34., 50., 14.)
    m.part("Column", column-throat, "Alloy")
    m.part("Grommet", face(24, 0, 130., 33, 34, 50, 14.) - face(24, 0, 130., 35., 29., 45., 12.), "Ink")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Column{i}", (24, sign*21.5, 180.), (31, 14, 204), "Alloy")
    for i, (low, high) in enumerate(((78., 107.5), (152.5, 282.))):
        m.collider(f"Spine{i}", (24, 0, (low+high)/2), (31, 29, high-low), "Alloy")
    hinge = face(-26., 0, 257., 69., 54., 33., 7., 1.)
    m.part("Hinge", hinge, "Shell")
    m.collider("Hinge", (-26., 0, 257.), (69., 54., 33.), "Shell")
    for sign, side in ((-1, "-y"), (1, "y")):
        axle = place(ring(10.5, 2., .55), (-22, sign*27., 257.), side)
        m.detail("Pivot"+str(sign+1), axle, "Alloy")
    screws(m, "ShelfRecess", [(x, y, 73.) for x in (-10., 111.) for y in (-181., 181.)],
           "Alloy", "Ink", radius=3.14)
    m.detail("ColumnSeat", surround(35, 61, 10, 1.8, .5).translate((24, 0, 78)), "Ink")
    m.detail("EdgeTape", surround(168.3, 432.3, 9.15, .22, .72).translate((52, 0, 60)), "Wood")
    smooth_turns(m, "Column", "Grommet", "Shelf", "Hinge", "Base", "Leg0", "Leg1")
    return hinge


def display(name, style):
    m = Model(f"desktop_monitor/{name}", "Monitor")
    _paint(m, style.shell)
    bays = tuple(y + style.bay_shift_mm for y in (54., 97., 140.))
    hinge = _stand(m, style)
    _screen(m, hinge, style, bays)
    smooth_turns(m, "Panel", "Glass", "Case", "Rim", "Collar")
    options = {}
    for i in range(len(bays)):
        order = ("Inlet", "Video", "Aux")
        options[f"Socket{i}"] = {key: (RAIL[0], bays[(i+j) % len(bays)], RAIL[2])
                                 for j, key in enumerate(order)}
    m.export(NOTES, SOURCES, options, variant_set="ports")


def keyboard():
    m = Model("compact_keyboard", "Keyboard")
    _paint(m)
    m.material("Modifier", (.25, .31, .37), .42, .08, 1080, (.48, .37))
    m.material("Accent", (.01, .36, .35), .39, .04, 1070)
    m.finish(["Pearl", "Modifier", "Accent"], tile_mm=34, pattern="powder")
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
    m.detail("LowerTray", surround(103.4, 282.4, 8.2, .35, .74).translate((0, 0, 5.8)), "Ink")
    m.detail("Keywell", surround(93.5, 274.7, 4.5, .64, .23).translate((0, 0, 10)), "Modifier")
    m.detail("IndexBars", union(box(-5.6, y, 15.7, .62, 4., .2) for y in (40.5, -13.5)), "Pearl")
    smooth_turns(m, "Body", "PearlKeys", "ModifierKeys", "AccentKeys")
    m.export([ESTIMATES, "Compact keyboard. Keycaps are rigid and use one contact strip per row."], [ABS])


CABLE_NOTES = [ESTIMATES, "Short output cord and unpowered adapter for testing mechanical mating.",
               "Wound flexible PVC lead. Each jacket section has mass, torsional drag and bend resistance.",
               "Residual set from coiling, bending stiffness and damping are estimates for a stranded cord.",
               "Bending resistance increases near the moulded strain reliefs. The plugs do not swivel freely.",
               "Each pivot ball fits in the next jacket. Capsule contacts cover both ends of every link.",
               "Adjacent ends share a joint. Other cable contacts and gravity remain active.",
               "Tip holes and cable overmould ribbing are represented by their outer contact envelope."]
PITCH = 13.
RADIUS = 2.45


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
    # The relieved waist has solid shoulders. No joint is added during manipulation.
    tip = face(26., 0, 12.5, 16., 18., 10., 1.75, .86)
    cut = union(box(24.1, s*9., 12.5, 4.4, 2.5, 12.) for s in (-1, 1))
    # Two slotted copper liners allow for pitch as the hanging cable loads the plug.
    # A rolled flare meets the guide chamfer. Electrical contact is not simulated.
    def slot(y, start, end, radius, outer=-1.):
        tube = Manifold.cylinder(end-start, radius, outer, circular_segments=40).rotate((0, 90, 0))
        return Manifold.batch_hull([tube.translate((start, y, 12.5+dz)) for dz in (-1.1, 1.1)])

    holes, terminals = [], []
    for y in (-4.8, 4.8):
        sleeve = slot(y, 25., 32.5, 1.56) + slot(y, 32.5, 33., 1.56, 1.81)
        bore = slot(y, 24., 32.5, 1.16) + slot(y, 32.5, 34., 1.16, 1.91)
        holes.append(sleeve + slot(y, 33., 35., 1.81, 2.41))
        terminals.append(sleeve - bore)
    m.part("Connector", tip - cut - union(holes), "Barrel")
    m.part("Terminals", union(terminals), "Copper")
    # After release, the cable pitches the barrel against the mouth in a few ticks.
    # Detect that approach early without changing the resting fit or the spring ramps.
    m.collider("Root", (19.95, 0, 12.5), (3.9, 18., 10.), "Barrel", contact_offset_mm=0.24)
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
    m.detail("GripSeam", surround(31.2, 26.34, 2.4, .26, .38).translate((-2., 0, 6)), "Shell")
    m.detail("Overmould", place(ring(6.7, .82, .49), (-18., 0, 12.5), "-x"), "Feet")
    smooth_turns(m, "Handle", "Band", "Connector", "Terminals", "StrainRelief")
    m.export(CABLE_NOTES, [ABS])


def _accessories():
    segment = Model(LEAD+"/Segment", "Cable")
    segment.material("Jacket", (.018, .023, .034), .61, .01, 1460, (.56, .43), .01)
    segment.finish(["Jacket"], tile_mm=42.)
    tube = shaft(-PITCH/2, 0, 0, RADIUS, PITCH)
    # Keep one segment's volume per pitch and a circular contact radius as
    # the wire rolls. A cooked convex mesh can lose the tiny end facets.
    ball = Manifold.sphere(RADIUS, 40)
    segment.part("Insulation", tube - ball + ball.translate((-PITCH, 0, 0)), "Jacket")
    smooth_turns(segment, "Insulation")
    segment.capsule_collider("Cable", (-PITCH/2, 0, 0), RADIUS, PITCH, "Jacket")
    segment.export(CABLE_NOTES, [ABS])
    layer = Usd.Stage.Open(str(segment.path/"object.usda"))
    root = layer.GetDefaultPrim()
    root.CreateAttribute("cable:pitch", Sdf.ValueTypeNames.Double).Set(PITCH*.001)
    root.CreateAttribute("cable:radius", Sdf.ValueTypeNames.Double).Set(RADIUS*.001)
    layer.GetRootLayer().Save()

    m = Model(LEAD+"/Adapter", "Adapter")
    _paint(m)
    m.material("Alloy", (.54, .55, .56), .3, .86, 7800.)
    # A detachable mains lead fits the recessed figure-eight inlet on the
    # other end. Only the low-voltage output is being fitted here.
    housing = plate(45, 0, 15., 78., 49., 26., 6., 2.)
    recess = face(82, 0, 15, 15., 24., 14., 4.)
    m.part("Housing", housing - recess, "Shell")
    wells = union(shaft(82, y, 15, 4.2, 13) for y in (-4., 4.))
    m.part("Inlet", face(79, 0, 15, 9., 23.9, 13.9, 3.95) - wells, "Ink")
    m.part("AC", union(shaft(78.5, y, 15, 1.14, 6.) for y in (-4., 4.)), "Alloy")
    m.detail("InletRim", place(surround(21.8, 11.8, 3.7, .38, .35), (83.52, 0, 15), "x"), "Shell")
    m.collider("Housing", (45., 0, 15.), (78., 48., 26.), "Shell")
    m.part("Gland", shaft(3., 0, 11., 4., 6.), "Feet")
    m.detail("Boot", union(shaft(x, 0, 11., 4.3 + .1*x, .82) for x in (1., 2.8, 4.6)), "Feet")
    m.collider("Gland", (3., 0, 11.), (6., 8., 8.), "Feet")
    m.part("Ribs", union(plate(x, 0, 28.45, 2., 35., .9, .87, .17) for x in range(57, 80, 4)), "Ink")
    m.part("Rating", text_solid("DC", 4.).rotate((0, 0, -90)).translate((35., 0, 28.)), "Pearl")
    m.detail("CaseSeam", surround(78.4, 49.4, 6.2, .35, .78).translate((45, 0, 13)), "Ink")
    sticker(m, "PowerLabel", (18.5, 0, 28), 33, 11, data_plate("PS 2", "DC ADAPTER", dark=True), roll=-90)
    smooth_turns(m, "Housing", "Gland", "Ribs")
    for i, x in enumerate((17., 73.)):
        for j, y in enumerate((-17., 17.)):
            m.part(f"Pad{i}{j}", disk(x, y, 1., 5., 2.), "Feet")
            m.collider(f"Pad{i}{j}", (x, y, 1.), (9., 9., 2.), "Feet")
    m.export(CABLE_NOTES, [ABS])


def _flex(stage, first, second, local_a, local_b, turn, *, relief, at_brick=False):
    """Lock separation, then resist twist and both bends about the wound rest shape."""
    joint = UsdPhysics.Joint.Define(stage, second.GetPath().AppendChild("Flex"))
    joint.CreateBody0Rel().SetTargets([first.GetPath()])
    joint.CreateBody1Rel().SetTargets([second.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*(np.array(local_a)*.001)))
    joint.CreateLocalPos1Attr(Gf.Vec3f(*(np.array(local_b)*.001)))
    joint.CreateLocalRot0Attr(Gf.Quatf(Gf.Rotation(Gf.Vec3d.ZAxis(), turn).GetQuat()))
    if at_brick:
        joint.CreateLocalRot1Attr(Gf.Quatf(0., 0., 0., 1.))
    joint.CreateCollisionEnabledAttr(False)
    for axis in "XYZ":
        lock = UsdPhysics.LimitAPI.Apply(joint.GetPrim(), "trans"+axis)
        lock.CreateLowAttr(1.)
        lock.CreateHighAttr(-1.)
        stop = UsdPhysics.LimitAPI.Apply(joint.GetPrim(), "rot"+axis)
        max_angle = 32. if axis == "X" else 22.
        stop.CreateLowAttr(-max_angle)
        stop.CreateHighAttr(max_angle)
        # Gains stated per radian, converted to USD angular drive units.
        spring = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "rot"+axis)
        spring.CreateTypeAttr("force")
        spring.CreateTargetPositionAttr(0.)
        stiffness = .004 if axis == "X" else .019 * relief
        damping = .00007 if axis == "X" else .000096 * relief
        spring.CreateStiffnessAttr(radians(stiffness))
        spring.CreateDampingAttr(radians(damping))


def lead():
    _plug()
    _accessories()
    assembly = Assembly(LEAD, "Lead")
    parent = assembly.body("Plug")
    endpoint = local = np.array([-32., 0., 12.5])
    # A loose return loop with unequal bows and a gradual entry into the bend.
    # A stored coil relaxes when unpacked. Leave 85% of the turn as an
    # estimated rest angle and let contact and elasticity set the final shape.
    bow = np.sin(np.linspace(0., np.pi, 10))**2
    curve = np.linspace(0., 1., 17, endpoint=False) + .5/17
    bend = -180.*(curve - .45*np.sin(2*np.pi*curve)/(2*np.pi))
    turns = [*(9.*bow), *bend, *(-180.+4.*bow)]
    # The first few links flex less under load where the moulded sleeve ends.
    relief = (1.75, 1.4, 1.15, 1.)
    levels = np.full(len(turns)+1, RADIUS+.04)
    for end, height in ((levels, 12.5), (levels[::-1], 11.)):
        end[:4] += (height-RADIUS-.04)*np.array([1., .79, .46, .15])
    previous = 0.
    for i, yaw in enumerate(turns):
        pitch = np.degrees(np.arcsin((levels[i+1]-levels[i])/PITCH))
        seg = assembly.body(f"Cord{i:02}", endpoint, source="Segment")
        UsdGeom.XformCommonAPI(seg).SetRotate(Gf.Vec3f(0., float(pitch), float(yaw)))
        _physx(seg, "RigidBody", angularDamping=58., linearDamping=10., solverPositionIterationCount=84)
        support = relief[min(i, len(turns)-i, len(relief)-1)]
        _flex(assembly.stage, parent, seg, local, (0., 0., 0.), .85*(yaw-previous), relief=support)
        parent, previous = seg, yaw
        local = np.array([-PITCH, 0., 0.])
        rotation = np.asarray(UsdGeom.Xformable(seg).GetLocalTransformation()).T[:3, :3]
        endpoint = endpoint + rotation @ local
    adapter = assembly.body("Adapter", endpoint-(0., 0., 11.))
    _flex(assembly.stage, parent, adapter, local, (0., 0., 11.), 0., relief=relief[0], at_brick=True)
    assembly.save(CABLE_NOTES, SOURCES)


def build():
    for name, style in DISPLAYS.items():
        display(name, style)
    keyboard()
    lead()


if __name__ == "__main__":
    build()
