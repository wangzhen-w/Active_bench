"""A small scooter wheel held for service and its adjustable plastic mudguard."""

from math import cos, radians, sin

from manifold3d import CrossSection, FillRule
from pxr import Gf, UsdPhysics

from .craft import ABS, ESTIMATES, STEEL, disk, lathe, smooth_turns
from .instrument_parts import MATERIALS, Assembly, footplate, front, link, prism
from .model import _physx, box, plate, union
from .trim import ring, screws, surround

FOLDER = "scooter_wheel"
CENTRE = (0., 0., 76.)


def radial(inner, outer, first, last, y, width, segments=10):
    """An arc about the Y axle. Zero degrees points towards the front of the guard."""
    angles = [radians(first+(last-first)*i/segments) for i in range(segments+1)]
    profile = [(-r*cos(a), r*sin(a)) for r, values in ((outer, angles), (inner, reversed(angles))) for a in values]
    return front(CrossSection([profile], FillRule.EvenOdd).extrude(width), 0, y+width/2, 0)


def stand():
    m = link(FOLDER, "Stand", ("Steel", "Rubber", "Slate", "Alloy", "Indigo", "Ink"), brushed=True)
    footplate(m, 186, 142, 13, "Steel", x=-4)
    m.detail("Edge", surround(184, 140, 7, 1.25).translate((-4, 0, 13)), "Indigo")
    for i, sign in enumerate((-1, 1)):
        y = sign*41.5
        fork = front(plate(0, 0, 0, 32, 76, 9, 13, .6), 0, y, 51)
        block = plate(0, y, 20, 55, 21, 14, 4, .6)
        m.part(f"Fork{i}", fork+block, "Indigo")
        m.convex_collider(f"Fork{i}", fork, "Indigo")
        m.convex_collider(f"Foot{i}", block, "Indigo")
        screws(m, f"Fasteners{i}", [(x, y, 27) for x in (-21, 21)], "Steel", "Ink", radius=3.1)
        nut = front(disk(0, 0, 0, 8.2, 6, 6), 0, sign*49., 76)
        m.part(f"Nut{i}", nut, "Steel")
        m.convex_collider(f"Nut{i}", nut, "Steel")
        m.detail(f"Thread{i}", front(disk(0, 0, 0, 4.7, .4, 36), 0, 52.1*sign, 76), "Alloy")
    m.part("Spindle", front(disk(0, 0, 0, 5, 74), *CENTRE), "Steel")
    m.convex_collider("Spindle", front(disk(0, 0, 0, 5, 74), *CENTRE), "Steel")
    prism(m, "Pillar", (-63, 0, 20), (25, 88, 14), "Slate", 3, .8)
    prism(m, "Slide", (-63, 0, 29.5), (26, 84, 5), "Alloy", 2, .4)
    m.detail("Rail", box(-76, 0, 29.5, .2, 77, 1.65), "Ink")
    screws(m, "Plate", [(x, y, 13) for x in (-85, 76) for y in (-58, 58)], "Alloy", "Ink", radius=3.3)
    smooth_turns(m, "Fork0", "Fork1", "Spindle", "Deck")
    m.export(["Weighted service stand and fork holding a removable scooter wheel.",
              "The axle and nuts are fixed. The hub bearing sets the running axis inside the wheel.",
              "The lateral mounting rail carries the lower end of the mudguard.", ESTIMATES], [STEEL])


def wheel():
    m = link(FOLDER, "Wheel", ("Alloy", "Ivory", "Indigo", "Amber", "Steel"), brushed=True)
    m.material("Rubber", *MATERIALS["Rubber"], spring=(3800., 7.))
    rubber = lathe([(41., -12.), (43., -14.), (53., -14.), (56., -12.), (57., -10.),
                    (57., 10.), (56., 12.), (53., 14.), (43., 14.), (41., 12.)], 96)
    rim = ring(41., 4., 24., 96).translate((0, 0, -12))
    # A light moulded core with six raised ribs on each side.
    web = ring(37., 8., 7., 96).translate((0, 0, -3.5))
    ribs = union(plate(24., 0, 0, 32, 9, 9, 4, .6).rotate((0, 0, i*60+12)) for i in range(6))
    hub = ring(14., 6., 26., 96).translate((0, 0, -13))
    core = web + (ribs - disk(0, 0, 0, 14., 17., 96))
    core -= ring(45., 8., 17., 96).translate((0, 0, -8.5))
    m.part("Tread", front(rubber, 0, 0, 0), "Rubber")
    m.part("Rim", front(rim, 0, 0, 0), "Alloy")
    m.part("Spokes", front(core, 0, 0, 0), "Ivory")
    m.part("Hub", front(hub, 0, 0, 0), "Indigo")
    backing = ring(29., 15., 3., 96).translate((0, 0, -1.5)) - core
    m.part("DustShield", front(backing, 0, 0, 0), "Indigo")
    # Cook short arcs separately to preserve the running radius and shoulder.
    # One large convex hull loses the small chamfer where the side meets the tread.
    for i in range(8):
        a = 45*i
        shoulder = radial(41, 53, a, a+45, 0, 28, 9)
        tread = radial(41, 57, a, a+45, 0, 20, 9)
        m.convex_collider(f"Tyre{i}", shoulder+tread, "Rubber", cook_scale=2.)
    m.convex_collider("WheelCore", front(disk(0, 0, 0, 41., 24.), 0, 0, 0), "Alloy")
    for i, sign in enumerate((-1, 1)):
        y = sign*14.
        m.detail(f"Sidewall{i}", front(ring(48., 1.5, .12, 96), 0, y+.07, 0), "Ivory")
        m.detail(f"Reflector{i}", radial(43.2, 52.5, 70, 98, y*1.012, .19), "Amber")
        m.detail(f"Bearing{i}", front(ring(12.2, 3.96, .21), 0, 13.1*sign+.105, 0), "Steel")
    m.detail("RunningStripe", front(ring(57.12, .2, 2.2, 96), 0, 1.1, 0), "Ivory")
    shoulders = union(radial(57, 57.15, 2+12*i, 3.4+12*i, y, 7., 2) for i in range(30) for y in (-6., 6.))
    m.detail("Blocks", shoulders, "Rubber")
    m.detail("Paint", radial(57., 57.28, 72., 92., 0., 19.), "Amber")
    smooth_turns(m, "Tread", "Rim", "Hub", "Spokes")
    m.export(["A solid rubber scooter tyre on a six-spoke moulded wheel. The orange reflector rotates with the tyre.",
              "The collision envelope follows the tyre over the recessed side shield and ribs.",
              "A compliant rubber surface approximates tyre deflection. Tread blocks are omitted from contact.",
              "The bearing is captive on the stand. The rim is slightly out of true.", ESTIMATES], [ABS])


def mudguard():
    m = link(FOLDER, "Guard", ("Amber", "Indigo", "Ivory", "Alloy", "Ink"), brushed=True)
    arch = radial(61., 64.5, -26, 26, 0, 45., 26)
    sides = union(radial(47.5, 61., -26, 26, s*21, 3., 26) for s in (-1, 1))
    stem = plate(-63.5, 0, -28, 13, 21, 16, 2.75, .65)
    m.part("Fender", arch+sides+stem, "Amber")
    for i in range(5):
        a, b = -26+10.4*i, -26+10.4*(i+1)
        m.convex_collider(f"Bridge{i}", radial(61., 64.5, a, b, 0, 45.), "Amber")
    for side in (-1, 1):
        m.convex_collider(f"Cheek{side+1}", radial(47.5, 61., -26., 26., side*21., 3.), "Amber")
    m.convex_collider("Stay", stem, "Amber")
    m.detail("Line", radial(64.48, 64.65, -20., 26., 0, 3., 23), "Ivory")
    m.detail("Edge", radial(64.48, 64.62, 21., 24.5, 0, 45.), "Indigo")
    for i, sign in enumerate((-1, 1)):
        m.detail(f"Lining{i}", radial(50., 51.75, -23., 24., sign*22.56, .15), "Ivory")
    prism(m, "Shoe", (-63, 0, -40), (21, 60, 8), "Indigo", 2, .6)
    screws(m, "Adjusters", [(-63, y, -36) for y in (-22, 22)], "Alloy", "Ink", radius=3.1)
    smooth_turns(m, "Fender")
    m.export(["Injection-moulded guard on a laterally adjustable shoe.",
              "The swept arch has two inner faces 39 mm apart. Its white stripe runs down the centre.",
              "A damped sliding joint approximates resistance at the slotted stay.", ESTIMATES], [ABS])


def build():
    stand()
    wheel()
    mudguard()
    a = Assembly(FOLDER, "ScooterWheel")
    base = a.body("Stand")
    roller = a.body("Wheel", CENTRE)
    # A small wheel carries little kinetic energy even when turning visibly.
    _physx(roller, "RigidBody", sleepThreshold=0., stabilizationThreshold=0.)
    guard = a.body("Guard", CENTRE)
    # An unrestricted revolute joint permits repeated coasting turns.
    axle = UsdPhysics.RevoluteJoint.Define(a.stage, a.root.GetPath().AppendChild("Axle"))
    axle.CreateBody0Rel().SetTargets([base.GetPath()])
    axle.CreateBody1Rel().SetTargets([roller.GetPath()])
    axle.CreateLocalPos0Attr(Gf.Vec3f(0, 0, .076))
    axle.CreateAxisAttr("Y")
    axle.CreateCollisionEnabledAttr(False)
    bearing = UsdPhysics.DriveAPI.Apply(axle.GetPrim(), "angular")
    bearing.CreateTypeAttr("force")
    bearing.CreateStiffnessAttr(0.)
    bearing.CreateDampingAttr(radians(.000065))
    a.bearing("Guide", base, guard, "Y", CENTRE, (-9., 9.), damping=4600., max_force=5.2)
    a.save(["An unpowered axle and a friction-loaded slide. All rubbing occurs through actual contact.",
            "The bearing axis represents small lateral runout. The guard is rigid."],
           [STEEL, ABS])


if __name__ == "__main__":
    build()
