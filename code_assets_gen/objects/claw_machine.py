"""Cable-suspended arcade claw with a sprung gimbal, hinge fingers and prize flap."""

from math import cos, radians, sin

import numpy as np
from manifold3d import Manifold
from pxr import Gf, UsdGeom, UsdLux, UsdPhysics, UsdShade, Vt

from code_assets_gen.lighting import radiance
from .arcade_cabinet import FOLDER, NOTES, REFS, cabinet, glazing, glow
from .craft import disk, lathe, rgb, smooth_turns, text_solid
from .instrument_parts import Assembly, link, prism
from .model import _physx, box, face, plate, union
from .trim import place, ring, screws

# Coordinates are relative to the bottom of the cabinet's front panel, in mm.
START = (222, -63)
OPEN = -26.
STICK = (-115, -11, 805)
BUTTON = (-115, -152, 826)
HOOK = (0, 0, 98)
WINCH = (0, 0, -30)
PAID_OUT_MM = 181.
HEAD_Z = 1525 + WINCH[2] - PAID_OUT_MM - HOOK[2]


def controls():
    cross = link(FOLDER, "Cross", ("Alloy",), brushed=True)
    prism(cross, "Pivot", (0, 0, 0), (22, 21, 7), "Alloy", 4, 1)
    cross.export(NOTES, REFS)
    stick = link(FOLDER, "Stick", ("Steel", "Rubber"), brushed=True)
    stick.material("Coral", rgb("e25364"), .23, .04, 1080., (.62, .51))
    stick.gloss(["Coral"], roughness=.06)
    stem = disk(0, 0, 32, 5.5, 60)
    ball = Manifold.sphere(17.5, 52).translate((0, 0, 73))
    stick.part("Lever", stem, "Steel")
    stick.part("Ball", ball-stem, "Coral")
    stick.convex_collider("Lever", stem, "Steel")
    stick.convex_collider("Ball", ball, "Coral")
    stick.detail("Boot", lathe([(6, 32), (9, 32), (11, 29), (14, 27), (15, 22), (6, 22)]), "Rubber")
    stick.detail("Ferrule", disk(0, 0, 54, 8.4, 5), "Steel")
    smooth_turns(stick, "Ball", "Lever")
    stick.export(NOTES+["Springs on two intersecting hinge axes centre the ball at rest."], REFS)
    button = link(FOLDER, "Button", ("Ivory", "Rubber"), brushed=True)
    button.material("Push", rgb("ff6472"), .27, .02, 1080, (.61, .46))
    button.gloss(["Push"], roughness=.11)
    glow(button, "Push", (1., .11, .1), .52)
    cap = lathe([(0, -10), (27, -10), (27, 6), (26.5, 8), (24, 10), (18, 11), (0, 11)])
    button.part("Cap", cap, "Push")
    button.convex_collider("Cap", cap, "Push")
    button.detail("Rim", ring(23., 1.35, .45).translate((0, 0, 10.5)), "Ivory")
    button.detail("Arrow", text_solid("GO", 13, .18).rotate((0, 0, -90)).translate((0, 0, 11)), "Ivory")
    smooth_turns(button, "Cap")
    button.export(NOTES, REFS)
    flap = link(FOLDER, "Flap", ("Alloy", "Ivory"), brushed=True)
    glazing(flap, "ClearFlap", (.89, .89, .97), .048, 1180)
    window = face(0, 0, -86, 4, 212, 172, 15, .8)
    flap.part("Door", window, "ClearFlap")
    flap.collider("Door", (0, 0, -86), (4, 212, 172), "ClearFlap")
    flap.detail("Push", place(text_solid("PUSH", 15, .22), (-2.1, 0, -17), "-x"), "Ivory")
    flap.detail("Edge", face(-2., 0, -167, 1., 190, 3, 1.), "Ivory")
    flap.detail("Hinge", disk(0, 0, 0, 6, 211).rotate((90, 0, 0)), "Alloy")
    flap.export(NOTES+["The hanging prize hatch swings inward."], REFS)


def carriage():
    bridge = link(FOLDER, "Bridge", ("Alloy", "Charcoal"), brushed=True)
    beam = box(0, 0, 0, 48, 618, 20) - box(0, 0, 0, 44, 620, 16)
    bridge.part("CrossRail", beam, "Alloy")
    bridge.collider("CrossRail", (0, 0, 0), (48, 618, 20), "Alloy")
    for i, sign in enumerate((-1, 1)):
        # Flanged end plate carries the two rollers above the runner.
        prism(bridge, f"Truck{i}", (0, sign*312, 0), (89, 6, 26), "Charcoal", 3, 1)
        for j, x in enumerate((-31, 31)):
            wheel = disk(0, 0, 0, 11, 5).rotate((90, 0, 0)).translate((x, 317.5*sign, -2.5))
            bridge.part(f"Wheel{i}{j}", wheel, "Alloy")
            axle = disk(0, 0, 0, 3, 13).rotate((90, 0, 0)).translate((x, 315*sign, -2.5))
            bridge.detail(f"Axle{i}{j}", axle, "Charcoal")
    bridge.export(NOTES+["Motorised end trucks travel along the two long rails."], REFS)
    cart = link(FOLDER, "Trolley", ("Charcoal", "Alloy", "Steel", "Ivory", "Rubber"), brushed=True)
    prism(cart, "Box", (0, 0, 0), (87, 91, 43), "Ivory", 7, 2.)
    prism(cart, "Guide", (0, 0, 25.75), (77, 95, 8.5), "Alloy", 3)
    for i, sign in enumerate((-1, 1)):
        prism(cart, f"Cheek{i}", (sign*27, 0, 43), (6, 77, 26), "Charcoal", 2)
        prism(cart, f"Keeper{i}", (sign*21, 0, 53), (6, 77, 6), "Alloy", 2)
    cart.part("Fairlead", disk(0, 0, -25.75, 13, 8.5), "Charcoal")
    cart.convex_collider("Fairlead", disk(0, 0, -25.75, 13, 8.5), "Charcoal")
    cart.detail("Grille", union(box(-43.6, y, 0, .4, 3., 21) for y in range(-24, 25, 8)), "Charcoal")
    cart.detail("Plug", disk(0, 29, -25.75, 7, 8.5, 8), "Steel")
    cart.detail("Plate", face(-43.54, 0, 15.2, .32, 41, 7.4, 1.2), "Charcoal")
    cart.detail("Model", place(text_solid("PC   72", 4.5, .18), (-43.74, 0, 15.2), "-x"), "Ivory")
    screws(cart, "Cover", [(-43.5, y, z) for y in (-33., 33.) for z in (-15., 15.)],
           "Steel", "Charcoal", side="-x")
    cart.export(NOTES+["Winch and motor represented by a housing with equivalent bulk density."], REFS)


def claw():
    hub = link(FOLDER, "Head", ("Steel", "Alloy", "Charcoal", "Ivory", "Rubber"), brushed=True)
    # Round solenoid housing, pole piece, terminal and three clevis pins.
    barrel = lathe([(0, 6), (22, 6), (25, 10), (25, 65), (22, 69), (16, 69),
                    (16, 73), (10, 80), (0, 80)])
    hub.part("Coil", barrel, "Alloy")
    hub.convex_collider("Coil", barrel, "Alloy")
    hub.detail("Band", ring(25.7, 1., 23.).translate((0, 0, 30)), "Ivory")
    hub.detail("Top", ring(25.77, 1.1, 4.).translate((0, 0, 58)), "Charcoal")
    hub.part("Pole", disk(0, 0, -1.5, 15, 15), "Steel")
    hub.convex_collider("Pole", disk(0, 0, -1.5, 15, 15), "Steel")
    eye = ring(9.5, 4, 5).rotate((90, 0, 0)).translate((0, 2.5, 88))
    hub.part("Eye", eye-box(0, 0, 76, 26, 20, 8), "Steel")
    for i in range(3):
        fork = union(plate(22, y, 2, 20, 4, 19, 1.9, .5) for y in (-10., 10.))
        pin = disk(0, 0, 0, 3, 29).rotate((90, 0, 0)).translate((24, 0, 0))
        hub.part(f"Fork{i}", (fork+pin).rotate((0, 0, 120*i)) - barrel - disk(0, 0, 0, 15, 21), "Steel")
        for sign in (-1, 1):
            nut = disk(0, 0, 0, 5., 2., 6).rotate((90, 0, 0)).translate((24, sign*13, 0))
            hub.detail(f"Lock{i}{sign+1}", nut.rotate((0, 0, 120*i)), "Charcoal")
    smooth_turns(hub, "Coil", "Pole")
    hub.export(NOTES+["The cable acts on the top eye, above the canister's centre of mass."], REFS)

    finger = link(FOLDER, "Finger", ("Steel", "Rubber", "Alloy"), brushed=True)
    # Closed profile in the radial/vertical plane, relative to the pivot.
    # Build one rounded strip, with convex contacts following its concave inside.
    points = [(0, 0), (23, -17), (37, -42), (42, -72), (38, -101),
              (27, -121), (8, -138), (-16, -147)]
    nodes = [disk(0, 0, 0, 2.05, 12, 18).rotate((90, 0, 0)).translate((x, 0, z))
             for x, z in points]
    pieces = [Manifold.batch_hull([a, b]) for a, b in zip(nodes, nodes[1:])]
    boss = disk(0, 0, 0, 7.4, 14).rotate((90, 0, 0))
    pin = disk(0, 0, 0, 3.1, 16).rotate((90, 0, 0))
    tine = (union(pieces)+boss) - pin
    finger.part("Tine", tine, "Steel")
    shoe = plate(-7, 0, 0, 25, 13, 6, 4., 1.3).rotate((0, -20.5, 0)).translate((0, 0, -141.))
    finger.part("Sleeve", shoe-tine, "Rubber")
    for j, strip in enumerate(pieces[:-1]):
        finger.convex_collider(f"Arc{j}", strip, "Steel")
    finger.convex_collider("Shoe", shoe+pieces[-1], "Rubber")
    smooth_turns(finger, "Tine", "Sleeve")
    finger.export(NOTES+["Stamped curved tine. The coated toe and steel arc have separate friction."], REFS)


def suspension(vehicle, head, stage):
    """The distance limit transmits tension only. A slack line cannot press the claw into a toy."""
    cable = UsdPhysics.DistanceJoint.Define(stage, vehicle.GetParent().GetPath().AppendChild("Cable"))
    cable.CreateBody0Rel().SetTargets([vehicle.GetPath()])
    cable.CreateBody1Rel().SetTargets([head.GetPath()])
    cable.CreateLocalPos0Attr(Gf.Vec3f(*WINCH)*.001)
    cable.CreateLocalPos1Attr(Gf.Vec3f(*HOOK)*.001)
    # PxDistanceJoint adds 0.025 * tolerancesScale.length to the upper limit.
    # This is a metre stage. Pay out 181 mm at rest, including that allowance.
    cable.CreateMaxDistanceAttr(.001*PAID_OUT_MM - .025)
    _physx(cable.GetPrim(), "PhysicsDistanceJoint", springEnabled=True,
           springStiffness=45000., springDamping=112.)
    wire = UsdGeom.Xform.Define(stage, vehicle.GetPath().AppendChild("Wire"))
    wire.AddTranslateOp().Set(Gf.Vec3d(*WINCH)*.001)
    wire.AddOrientOp().Set(Gf.Quatf(1.))
    # Wind the flexible electrical cord between its ferrules. Pay out the
    # rope by extending the centreline, keeping both cable diameters fixed.
    span = PAID_OUT_MM*.001
    t = np.linspace(0., 1., 321)
    radius = .0095*np.minimum(1., np.minimum(t, 1.-t)*19)
    helix = np.column_stack([radius*np.cos(32*np.pi*t), radius*np.sin(32*np.pi*t)+.029*(1.-t), -span*t])
    for name, points, width in [("Lift", [(0, 0, 0), (0, 0, -span)], .0032), ("Flex", helix, .0046)]:
        lines = UsdGeom.BasisCurves.Define(stage, wire.GetPath().AppendChild(name))
        lines.CreateTypeAttr("linear")
        lines.CreateCurveVertexCountsAttr([len(points)])
        lines.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.array(points, dtype=np.float32)))
        lines.CreateWidthsAttr([width])
        lines.SetWidthsInterpolation(UsdGeom.Tokens.constant)
        material = UsdShade.Material.Get(stage, vehicle.GetPath().AppendPath("Looks/Rubber"))
        UsdShade.MaterialBindingAPI.Apply(lines.GetPrim()).Bind(material)


def merchandising(machine, base):
    """Sewn display stock tethered to the canopy, outside the playable bay."""
    for i, (kind, coat, x, y, scale, turn) in enumerate([
        # Reserve the brown coat for the one bear on the prize bed.
        ("bear", "blue", 184, 275, 1.46, -74),
        ("bear", "pink", 95, 128, 1.64, -36),
        ("bunny", "cream", 105, -16, 1.25, -11),
        ("bunny", "pink", 108, -135, 1.13, 12),
        ("cat", "cream", 102, -263, 1.28, 26),
    ]):
        soft = UsdGeom.Xform.Define(machine.stage, base.GetPath().AppendChild(f"Sample{i}"))
        prim = soft.GetPrim()
        prim.GetReferences().AddReference(f"../plush_{kind}/display.usda")
        prim.GetVariantSet("coat").SetVariantSelection(coat)
        soft.AddTranslateOp().Set((.001*x, .001*y, 1.81))
        soft.AddRotateZOp().Set(float(turn))
        soft.AddScaleOp().Set((scale, scale, scale))


def cabinet_lights(machine, base):
    """Light from the diffusers onto the enamel, wood floor, prize bed and return bin."""
    for name, xyz, angle, sizes, color, energy in [
        ("Plinth", (-.014, 0., .133), (0., 25., 0.), (.025, .646), (1., .26, .90), 980.),
        ("DoorLeft", (-.005, .346, .430), (0., 90., 0.), (.528, .007), (1., .31, .91), 1420.),
        ("DoorRight", (-.005, -.346, .430), (0., 90., 0.), (.528, .007), (1., .31, .91), 1420.),
        ("LeftStrip", (.038, .343, 1.175), (0., -90., -27.), (.738, .013), (.91, .92, 1.), 30400.),
        ("RightStrip", (.038, -.343, 1.175), (0., -90., 27.), (.738, .013), (.91, .92, 1.), 30400.),
        ("ShelfStrip", (.437, 0., 1.076), (0., 19., 0.), (.015, .575), (1., .936, .971), 8600.),
        ("PrizeBin", (.263, .216, .590), (0., 18., 0.), (.013, .188), (1., .86, .94), 5750.),
        ("HatchStrip", (.010, .216, .624), (0., -23., 0.), (.012, .188), (1., .89, .95), 6400.),
    ]:
        light = UsdLux.RectLight.Define(machine.stage, base.GetPath().AppendChild(name))
        light.AddTranslateOp().Set(xyz)
        light.AddRotateXYZOp().Set(angle)
        light.CreateWidthAttr(sizes[0])
        light.CreateHeightAttr(sizes[1])
        light.CreateColorAttr(color)
        radiance(light, energy, 6200., visible=False)
    for i, x in enumerate((69, 508)):
        light = UsdLux.RectLight.Define(machine.stage, base.GetPath().AppendChild(f"LightBar{i}"))
        light.AddTranslateOp().Set((.001*x, 0., 1.587))
        light.CreateWidthAttr(.034)
        light.CreateHeightAttr(.575)
        radiance(light, 38700., 5150, visible=False)


def assemble():
    machine = Assembly(FOLDER, "Crane")
    base = machine.body("Case")
    bridge = machine.body("Bridge", (START[0], 0, 1565))
    cart = machine.body("Trolley", (*START, 1525))
    head = machine.body("Head", (*START, HEAD_Z))
    # The spiral lead resists swing. Winch and linkage remain powered even if
    # a tine comes to rest briefly on the deck during a drop.
    _physx(cart, "RigidBody", sleepThreshold=0.)
    _physx(head, "RigidBody", sleepThreshold=0., linearDamping=2., angularDamping=1.8)
    machine.bearing("Travel", base, bridge, "X", (START[0], 0, 1565), (-116, 96),
                    stiffness=24000., damping=375., max_force=76.)
    machine.bearing("Traverse", bridge, cart, "Y", (0, START[1], -40), (-165, 287),
                    stiffness=22000., damping=275., max_force=50.)
    suspension(cart, head, machine.stage)
    for i in range(3):
        a = i*120
        local = np.array([24*cos(radians(a)), 24*sin(radians(a)), 0])
        finger = machine.body(f"Finger{i}", local + [*START, HEAD_Z], "Finger")
        _physx(finger, "RigidBody", sleepThreshold=0.)
        xf = UsdGeom.Xformable(finger)
        xf.AddRotateZOp().Set(float(a))
        xf.AddRotateYOp().Set(OPEN)
        name = f"Grip{i}"
        machine.bearing(name, head, finger, "Y", local, (-36., 0.), angular=True,
                        stiffness=.91, damping=.033, max_force=.32, target=OPEN)
        orient = Gf.Rotation(Gf.Vec3d.ZAxis(), a).GetQuat()
        UsdPhysics.Joint(machine.root.GetChild(name)).CreateLocalRot0Attr(Gf.Quatf(orient))

    cross = machine.body("Cross", STICK)
    stick = machine.body("Stick", STICK)
    button = machine.body("Button", BUTTON)
    flap = machine.body("Flap", (7, 216, 563))
    machine.bearing("StickX", base, cross, "Y", STICK, (-9, 9), angular=True, stiffness=1., damping=.016)
    machine.bearing("StickY", cross, stick, "X", (0, 0, 0), (-9, 9), angular=True, stiffness=1., damping=.016)
    machine.bearing("Drop", base, button, "Z", BUTTON, (-6, 0), stiffness=830., damping=5.)
    machine.bearing("Hatch", base, flap, "Y", (7, 216, 563), (-84., 0.), angular=True, damping=.045)
    merchandising(machine, base)
    cabinet_lights(machine, base)
    machine.save(NOTES+[
        "Servo bridge and winch, tension-only cable and three torque-limited pivots.",
        "Effective cable stiffness includes the drum and terminations. Travel calibrated in metres for "
        "the pinned PhysX limit tolerance. https://github.com/NVIDIA-Omniverse/PhysX/blob/main/physx/source/"
        "physxextensions/src/ExtDistanceJoint.cpp",
        "The three hinge drives approximate the closing action of one solenoid through its linkage.",
        "Electrical lead and rope rendering follow the endpoints. They do not collide independently.",
    ], REFS)


def build():
    cabinet()
    controls()
    carriage()
    claw()
    assemble()


if __name__ == "__main__":
    build()
