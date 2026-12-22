"""Face-down commuter pack with removable, mushroom-stud shoulder fittings.

The pack rests on its front pocket, with the carry loop at +X and the back
panel facing up. The lower part of one shoulder strap is free to bend and
twist. Dimensions and joint rest poses are authored here, not in the expert.
"""

from math import asin, degrees, pi

import numpy as np
from manifold3d import Manifold
from pxr import Gf, UsdGeom, UsdPhysics
from scipy.interpolate import PchipInterpolator

from .craft import ALUMINIUM, ESTIMATES, disk, smooth_turns
from .instrument_parts import Assembly
from .model import Model, box, plate, union

PRODUCT = "commuter_pack"
NOTES = [
    ESTIMATES,
    "Original 430 mm commuter pack. Contents, fixed strap, pocket and foam stay compressed together.",
    "Upper shoulder pads are sewn down. The loose lower strap has short rectangular webbing links.",
    "The three translations are locked at each seam. Finite angular stops limit folding and twist.",
    "The restoring and viscous moments approximate unstrained flat tape. No motor changes their targets.",
    "Opposite twists stay on the padded back under friction and can relax when lifted clear.",
    "The brass stud and detachable plate are sized for this daypack. Other trim is part of the packed load.",
    "Neighbouring patches share a seam. All other collisions including strap against pack are active.",
    "The keyhole fitting is captured under the enlarged head of a brass stud. No snap or attachment logic.",
    "Piping, zip cord, stitch ribs and rounded edges share their respective outer collision envelopes.",
    "Overlapping tapered seam allowance fills small visual gaps when bent. Joint pitches set true length.",
    "Effective webbing density preserves a 57.7 g/m linear mass including the doubled seam plies.",
]
SOURCES = [ALUMINIUM, "https://alloys.copper.org/alloy/C26000"]
DECK = 177.
SIDE = 74.
POST = 26.
LATCH = 19.
START = (286., SIDE, 212.7)
CRIMP = 35.
COUNT = 32
PITCH = 229. / COUNT
WIDTH = 26.
THICK = 3.4


def _materials(m, *, pack=False):
    m.material("Lining", (.014, .021, .030), .76, .0, 260, (.64, .51), .01)
    m.material("Leather", (.285, .093, .034), .64, .01, 880, (.87, .68), .015)
    m.material("Brass", (.82, .49, .145), .29, .93, 8360, (.47, .32), .01)
    m.material("Alloy", (.344, .396, .417), .36, .85, 2700, (.46, .29), .01)
    m.finish(["Leather", "Lining"], tile_mm=62., pattern="felt")
    if pack:
        m.material("Canvas", (.021, .128, .152), .79, .0, 185, (.65, .46), .02)
        m.material("Mesh", (.04, .065, .074), .83, .0, 235, (.67, .47), .01)
        m.material("Binding", (.126, .277, .282), .67, .01, 720, (.62, .49))
        m.material("Thread", (.74, .615, .375), .66, .0, 620)
        m.material("Tape", (.566, .187, .043), .77, .0, 653, (.58, .41))
        m.finish(["Canvas", "Mesh", "Binding", "Tape"], tile_mm=106., pattern="ribbon")


def _tab_shape(m, *, fixed=False):
    """Wide mouth over the cap, narrow throat around the shank after a 19 mm slide."""
    offset = np.array([POST+LATCH, -SIDE, DECK+2.5]) if fixed else np.zeros(3)

    def add(name, geometry, material):
        m.part(name, geometry.translate(offset), material)

    def hit(name, center, size, material):
        m.collider(name, offset+center, size, material)

    body = plate(-5, 0, 0, 64, 40, 5, 8, .6)
    opening = plate(0, 0, 0, 23, 23, 9, 3) + plate(-12.25, 0, 0, 24.5, 11, 9, 3.)
    add("Fitting", body-opening, "Alloy")
    hit("Head", (19.25, 0, 0), (15.5, 37, 5), "Alloy")
    hit("Tail", (-30.75, 0, 0), (12.5, 36, 5), "Alloy")
    for i, sign in enumerate((-1., 1.)):
        hit(f"Rail{i}", (-6.5, 15.75*sign, 0), (36, 8.5, 5), "Alloy")
        hit(f"Slot{i}", (-18., 8.5*sign, 0), (13, 6, 5), "Alloy")
    # A thin leather hinge extends beyond the lip, where both grip faces are accessible.
    hinge = plate(-44., 0, 0, 14., 24., 4., 1., .3)
    tongue = plate(-64., 0, 0, 30., 27., 10., 6., 1.)
    grooves = union(box(x, 0, 5.*sign, 1.3, 19., .9) for sign in (-1., 1.) for x in (-71, -66, -61, -56))
    add("Tongue", (tongue-grooves)+hinge, "Leather")
    hit("Tongue", (-64., 0, 0), (29.9, 26., 10.), "Leather")
    hit("Hinge", (-43., 0, 0), (12., 24., 4.), "Leather")
    add("TongueRivet", union(disk(-43, 0, sign*2.16, 3., .32) for sign in (-1., 1.)), "Brass")
    crimp = plate(31., 0, 0, 8., 32., 5., 2., .25)
    rivets = union(disk(21, v, s*2.72, 2., .44) for s in (-1., 1.) for v in (-9., 9.))
    add("Crimp", crimp, "Lining")
    hit("Crimp", (31., 0., 0.), (8., 31., 5.), "Lining")
    add("Rivets", rivets, "Brass")
    return crimp.translate(offset), rivets.translate(offset)


def _stud(m, index, y):
    for label, z, radius, thick in (("Stem", 3.75, 3., 7.5), ("Cap", 9.5, 8., 4.)):
        name = label+str(index)
        solid = disk(POST, y, DECK+z, radius, thick, 32)
        m.part(name, solid, "Brass")
        m.convex_collider(name, solid, "Brass")
    m.part(f"Button{index}", disk(POST, y, DECK+11.65, 3.5, .3), "Lining")


def _shell(z0, z1, bevel=0., allowance=0.):
    """The zipped compartment tapers toward the crown, with a broad padded foot."""
    y = allowance * 2
    c, h = (z0+z1)/2, z1-z0
    return Manifold.batch_hull([
        plate(131., 0., c, 262.+y, 318.+y, h, 48.+allowance, bevel),
        plate(343., 0., c, 174.+y, 261.+y, h, 77.+allowance, bevel),
    ])


def _casing(m):
    # The front organiser pocket carries the weight. Piping surrounds a two-way zip.
    front = plate(183, 0, 12, 306, 243, 24, 46., 8.)
    m.part("FrontPocket", front, "Lining")
    m.convex_collider("FrontPocket", front, "Lining")
    pack = _shell(68., 147., 5.)
    m.part("Body", _shell(24., 55., 12.), "Canvas")
    m.part("Gusset", _shell(55., 68., 1.), "Lining")
    m.part("Pack", pack, "Canvas")
    m.part("Bead", _shell(147., 151., 1.1), "Binding")
    m.part("Base", _shell(151., 167., 5.), "Lining")
    m.convex_collider("Case", _shell(24, 167, 10.), "Canvas")
    teeth = _shell(60., 63., .6, 1.3)-_shell(59., 64.)
    sliders, pulls = [], []
    for j, sign in enumerate((-1., 1.)):
        x = 155+sign*13
        sliders.append(plate(x, -162., 61.5, 17, 6, 11, 1.7, 1.))
        pulls.append((plate(0, 0, 0, 12, 5, 37, 1, .8)-box(0, 0, 2, 6, 7, 23))
                     .rotate((0, -sign*19, 0)).translate((x+6*sign, -167., 48)))
        m.collider(f"ZipPull{j}", (x+6*sign, -164., 48), (12., 11., 36.), "Leather", angles=(0., -sign*19., 0.))
    slides = union(sliders)
    m.part("Zip", teeth - slides, "Alloy")
    m.part("Sliders", slides, "Alloy")
    m.part("ZipPulls", union(pulls) - slides, "Leather")
    # Stitched contrast strip on the foot. The side pocket has a gathered elastic cuff.
    foot = plate(0, 0, 0, 86, 212, 1.5, 9., .5).rotate((0, 90, 0)).translate((-.75, 0, 108))
    m.part("ReinforcedFoot", foot, "Lining")
    m.part("FootStitch", union(box(-1.58, y, z, .16, 3., .7)
                                for z in (72., 144.) for y in range(-96, 97, 6)), "Binding")
    pocket = Manifold.batch_hull([plate(133., 158., 116., 160., 9., 39., 3., 1.),
                                  plate(132., 158., 84., 141., 7., 28., 3., 1.)])
    # Count only the gathered mesh and edging outside the packed shell.
    m.part("BottlePocket", pocket - pack, "Mesh")
    m.convex_collider("Pocket", pocket, "Mesh")
    trim = plate(133, 159, 140, 164, 12., 9, 4., 2.)
    m.part("PocketBinding", trim - pack, "Binding")
    m.convex_collider("PocketBinding", trim, "Binding")
    ribs = union(plate(x, 162.5, 108, 3.5, 1., 50., .45, .2) for x in range(73, 201, 10))
    m.part("Ribs", ribs - pocket, "Lining")
    # The loop is sewn into the crown, leaving the gap under the hand grip open.
    loop = plate(444, 0, 165, 84, 128, 22, 31, 2) - plate(444, 0, 165, 63, 107, 27, 20.5)
    m.part("CarryLoop", loop-box(381, 0, 165, 98, 150, 26), "Lining")
    grip = plate(481., 0., 165, 17., 80., 28., 7., 5.)
    m.part("Handle", grip-loop, "Leather")
    m.convex_collider("Handle", grip, "Leather")
    for j, sign in enumerate((-1., 1.)):
        m.collider(f"Loop{j}", (445., sign*58., 165.), (30, 10, 22.), "Lining")
        m.collider(f"Bend{j}", (469., sign*51., 165.), (30., 10., 22.), "Lining",
                   angles=(0., 0., -sign*43.))


def _band(solid, axis, start, end):
    """Cut a continuous bearing strip with the original rounded edges on either side."""
    upper, low = solid.split_by_plane(axis, start)
    high, middle = upper.split_by_plane(axis, end)
    return middle.hull(), low.hull(), high.hull()


def _padding(m, index, y):
    # Two raised back cushions leave a ventilation channel down the spine.
    wing = Manifold.batch_hull([
        plate(194, y, 177.4, 163, 116, .8, 24., .2),
        plate(202, y, 181.2, 129, 94, 1.2, 23., .4),
        plate(241, y, 186, 47, 68, 1., 17., .4),
    ])
    m.part(f"Wing{index}", wing, "Lining")
    # Keep the full-thickness profile between the two lines of the textile
    # bevel. The shallow slopes above this lip must survive convex cooking.
    vertices = wing.to_mesh64().vert_properties[:, :3]
    shoulder = vertices[:, 2]
    bearing = Manifold.hull_points(vertices[(shoulder <= DECK) | (shoulder >= DECK+.8)])
    strip, left, right = _band(bearing, (0, 1, 0), y-16., y+16.)
    m.convex_collider(f"Wing{index}", strip, "Lining", cook_scale=128.)
    for side, rim in enumerate((left, right)):
        crown, foot = rim.split_by_plane((1, 0, 0), 194.)
        m.convex_collider(f"Wing{index}Foot{side}", foot.hull(), "Lining", cook_scale=128.)
        m.convex_collider(f"Wing{index}Crown{side}", crown.hull(), "Lining", cook_scale=128.)
    # Raised shoulder pad curves inwards on its way to the neck.
    inner = y*.74
    for name, mat, z, h, bevel, margin in (
            ("ShoulderPad", "Lining", 190., 26., 8., 0.),
            ("Piping", "Binding", 204., 2., .5, 7.),
            ("Harness", "Canvas", 208., 6., 2., 8.)):
        start, end = 76.-2*margin, 68.-2*margin
        part = Manifold.batch_hull([
            plate(318, y, z, start, start-5, h, 24.-margin, bevel),
            plate(382, inner, z, end, end-5, h, 25.-margin, bevel),
        ])
        m.part(f"{name}{index}", part, mat)
        m.convex_collider(f"{name}{index}", part, mat)
    # A sewn-in plastic adjuster surrounds the fixed end of the lower tape.
    cap = plate(320, y, 212.7, 68, 26, 3.4, 2., .4)
    m.part(f"WebEnd{index}", cap, "Tape")
    m.collider(f"WebEnd{index}", (320, y, 212.7), (68, 26, 3.4), "Tape")
    frame = plate(308, y, 214, 34, 37, 6, 6., .8)
    frame -= plate(308, y, 214, 25, 29., 8, 2.)
    m.part(f"Buckle{index}", frame-cap, "Lining")
    m.collider(f"Buckle{index}", (308, y, 214), (34, 36, 6), "Lining")
    bar = plate(308, y, 216, 5., 29., 3.2, 2., .7)
    m.part(f"Bar{index}", bar, "Lining")
    patch = plate(341., y, 215.4, 26., 27., 2., 3., .6)
    m.part(f"Patch{index}", patch, "Leather")
    m.collider(f"Patch{index}", (341., y, 215.4), (26., 27., 2.), "Leather")
    stitches = [box(x, v, 216.52, 2.6, .72, .24) for x in range(331, 352, 5) for v in (y-10, y+10)]
    stitches.extend(box(0, 0, 0, 24., .72, .24).rotate((0, 0, angle)).translate((341, y, 216.52))
                    for angle in (-45., 45.))
    m.part(f"Stitch{index}", union(stitches), "Thread")
    return cap


def _harness(m):
    back = _shell(167., DECK, 2.5, -4.)
    # Keep the long flat edge intact between the two curved ends.
    deck, foot, crown = _band(back, (1, 0, 0), 49., 213.)
    m.convex_collider("Back", deck, "Mesh", cook_scale=128.)
    m.convex_collider("BackFoot", foot, "Mesh", cook_scale=128.)
    m.convex_collider("BackCrown", crown, "Mesh", cook_scale=128.)
    # The fixed tab seats in the leather. Trim its strap at the two fittings
    # so the same volume doesn't contribute to both the hardware and the tape.
    crimp, rivets = _tab_shape(m, fixed=True)
    caps = []
    for i, y in enumerate((-SIDE, SIDE)):
        _stud(m, i, y)
        caps.append(_padding(m, i, y))
        patch = plate(39., y, 176.2, 61., 58., 1.6, 12., .35)
        back -= patch
        m.part(f"Anchor{i}", patch - rivets, "Leather")
        stitches = union(box(x, v, 177.06, 3., .8, .12) for x in range(20, 60, 5) for v in (y-26., y+26.))
        m.part(f"AnchorSeam{i}", stitches, "Thread")
    m.part("Back", back, "Mesh")
    # The other strap is fastened. Its edge stripe and hardware match the loose side.
    p0 = np.array([POST+LATCH+CRIMP, -SIDE, DECK+2.5])
    p1 = np.array([START[0], -SIDE, START[2]])
    mid = (p0+p1)/2
    angle = -degrees(np.arctan2(p1[2]-p0[2], p1[0]-p0[0]))
    run = np.linalg.norm(p1-p0)
    for name, y, width, material in (("FixedStrap", 2., 22., "Tape"),
                                      ("FixedEdge", -10.5, 3., "Thread"), ("Cord", -12.5, 1., "Lining")):
        band = box(0, y, 0, run, width, THICK).rotate((0., angle, 0.)).translate(mid)
        m.part(name, band - crimp - caps[0], material)
    m.collider("FixedStrap", mid, (run, WIDTH, THICK), "Tape", angles=(0., angle, 0.))


def pack():
    m = Model(PRODUCT+"/Pack", "Pack")
    _materials(m, pack=True)
    _casing(m)
    _harness(m)
    m.frame("Bounds", (244., 0., 0.))
    m.frame("Stud", (POST, SIDE, DECK+2.5))
    m.frame("Root", START)
    smooth_turns(m, "Pack", "Back", "Body", "Base", "Wing0", "Wing1", "ShoulderPad0", "ShoulderPad1",
                 "Harness0", "Harness1", "FootStitch", "CarryLoop", "Handle", angle=48)
    m.export(NOTES, SOURCES)


def tab():
    m = Model(PRODUCT+"/Tab", "Tab")
    _materials(m)
    _tab_shape(m)
    m.frame("Bounds", (-22., 0., -5.))
    m.frame("Grip", (-64., 0, 0))
    m.frame("Eye", (0., 0., 0.))
    m.frame("Catch", (-LATCH, 0., 0.))
    m.frame("Seam", (CRIMP, 0., 0.))
    smooth_turns(m, "Fitting", "Tongue")
    m.export(NOTES, SOURCES)


def webbing():
    m = Model(PRODUCT+"/Webbing", "Webbing")
    # Tapered plies overlap inside adjacent links, covering small gaps at the
    # outside of a bend. Conserve the mass per metre of the underlying tape.
    overlap, tip = 1.5, .65
    density = 653 * PITCH / (PITCH + overlap*(1 + tip/THICK))
    m.material("Ochre", (.715, .235, .032), .78, .0, density, (.58, .41), .02)
    m.material("Ivory", (.825, .727, .507), .74, .0, density)
    m.material("Selvage", (.048, .078, .13), .81, .0, density)
    m.finish(["Ochre", "Ivory", "Selvage"], tile_mm=PITCH*11, pattern="ribbon")
    for name, y, width in (("Ochre", -2., 22.), ("Ivory", 10.5, 3.), ("Selvage", 12.5, 1.)):
        ply = Manifold.batch_hull([
            box(-PITCH/2, y, 0, PITCH, width, THICK),
            box(-PITCH/2, y, 0, PITCH + 2*overlap, width, tip),
        ])
        m.part(name, ply, name)
    m.collider("Tape", (-PITCH/2, 0., 0.), (PITCH, WIDTH, THICK), "Ochre")
    m.frame("End", (-PITCH, 0., 0.))
    m.export(NOTES, SOURCES)


def _seam(stage, parent, child, from_pos, to_pos=(0., 0., 0.)):
    """D6 joint with three independent passive bending/twist modes and no stretch."""
    joint = UsdPhysics.Joint.Define(stage, child.GetPath().AppendChild("Weave"))
    joint.CreateBody0Rel().SetTargets([parent.GetPath()])
    joint.CreateBody1Rel().SetTargets([child.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*(np.asarray(from_pos)*.001)))
    joint.CreateLocalPos1Attr(Gf.Vec3f(*(np.asarray(to_pos)*.001)))
    joint.CreateCollisionEnabledAttr(False)
    prim = joint.GetPrim()
    for axis in ("transX", "transY", "transZ"):
        limits = UsdPhysics.LimitAPI.Apply(prim, axis)
        limits.CreateLowAttr(1.)
        limits.CreateHighAttr(-1.)
    for dof, angle, stiffness in (("rotX", 25., .0004), ("rotY", 25., .0016), ("rotZ", 21., .0054)):
        limits = UsdPhysics.LimitAPI.Apply(prim, dof)
        limits.CreateLowAttr(-angle)
        limits.CreateHighAttr(angle)
        drive = UsdPhysics.DriveAPI.Apply(prim, dof)
        drive.CreateTypeAttr("force")
        drive.CreateStiffnessAttr(stiffness*pi/180)
        drive.CreateDampingAttr(.00006*pi/180)


def _thread(assembly, base, first, pair, shift):
    t = np.linspace(0., 1., COUNT+1)
    # Each roll has space to turn on edge. The centre lies flat over the back cushion.
    heights = [START[2], 206., 202., 191.5, 186.1, 190., 194., 188.5, DECK+2.58]
    height = PchipInterpolator(np.linspace(0., 1., len(heights)), heights)(t)
    dz = np.diff(height)
    reach = np.sqrt(PITCH**2 - dz**2)
    # Fan out toward one side of the stud and straighten into the metal crimp.
    angle = np.sign(shift)*np.deg2rad(6.25)
    blend = (np.maximum(t[1:]-.8, 0.)/.2)**2
    side = -np.sin(angle)*blend
    side += (1.-blend)*(shift-reach @ side)/(reach @ (1.-blend))
    tip = np.array(START)
    parent, local = base, START
    for i, span in enumerate(reach):
        p = assembly.body(f"Web{i:02}", tip, source="Webbing")
        u = (i+1)/(COUNT+1)
        proximal = min(1., u/.4)
        distal = min(1., max(0., (u-.6)/.35))
        yaw = -asin(side[i])
        roll = first*180*(proximal+distal if pair == "Same" else proximal-distal)
        orientation = (roll, degrees(asin(dz[i]/PITCH)), degrees(yaw))
        UsdGeom.XformCommonAPI(p).SetRotate(Gf.Vec3f(*orientation))
        _seam(assembly.stage, parent, p, local)
        parent, local = p, (-PITCH, 0., 0.)
        tip += [-span*np.cos(yaw), -span*np.sin(yaw), dz[i]]
    end = assembly.body("Tab", tip-CRIMP*np.array([np.cos(angle), np.sin(angle), 0.]))
    UsdGeom.XformCommonAPI(end).SetRotate(Gf.Vec3f(0., 0., degrees(angle)))
    _seam(assembly.stage, parent, end, local, (CRIMP, 0., 0.))


def build():
    pack()
    webbing()
    tab()
    assembly = Assembly(PRODUCT, "Backpack")
    base = assembly.body("Pack")
    variants = assembly.root.GetVariantSets().AddVariantSet("initial")
    for turn, sign in (("Left", 1), ("Right", -1)):
        for pair in ("Same", "Opposed"):
            for rest, shift in (("Inside", -44.), ("Outside", 44.)):
                name = turn+pair+rest
                variants.AddVariant(name)
                variants.SetVariantSelection(name)
                with variants.GetVariantEditContext():
                    _thread(assembly, base, sign, pair, shift)
    variants.SetVariantSelection("LeftSameOutside")
    assembly.save(NOTES, SOURCES)


if __name__ == "__main__":
    build()
