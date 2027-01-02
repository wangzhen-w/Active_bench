"""A child's bicycle tube, a partially filled wash basin and a wax tyre crayon."""

from math import cos, pi, sin

from manifold3d import CrossSection, Manifold
from PIL import Image, ImageDraw
from pxr import Gf, Sdf, UsdGeom, UsdPhysics, UsdShade

from code_assets_gen.printing import font

from .craft import ESTIMATES, annular_contacts, disk, lathe, rgb, smooth_turns, text_solid
from .instrument_parts import Assembly, MATERIALS, STOCK
from .model import Model, _physx, box, shaft, union
from .trim import place, ring

SOURCES = [
    "https://www.schwalbetires.com/SCHWALBE-TUBE-ITEM-1-12-10405310",
    "https://rediscover.co.nz/how-to-repair-a-puncture-on-a-bicycle/",
    *STOCK,
]
COUNT, RADIUS, SECTION = 20, 122., 18.
HALF = pi/COUNT
NOTES = [
    "Original tube for a 203 mm bead seat with an inward-facing car valve. Slightly inflated outside the tyre.",
    "Mass is based on a 0.95 mm hollow butyl wall. Short chords and ball ends approximate its contact surface.",
    "Peer joints transmit bending and twist. The leak is small enough to neglect loss of shape during inspection.",
    "Continuous jacket, faint longitudinal mould lines and size ink follow the moving links at runtime.",
    ESTIMATES,
]


def size_stamp(m):
    """An unbranded production stamp on the outer shoulder, repeated half a turn later."""
    m.coating("Printed", rgb("26272b"), .455)
    m.finish(["Printed"], tile_mm=106)
    # A half-circumference spans 383 mm. Preserve the aspect of the flecks in the rubber.
    for name in ("basecolor_Printed.png", "normal_moulded.png", "roughness_moulded.png"):
        stock = m.textures[name]
        strip = Image.new(stock.mode, (4*stock.width, stock.height))
        for i in range(4):
            strip.paste(stock, (i*stock.width, 0))
        m.textures[name] = strip
    # A fine mould seam on each shoulder catches light at grazing angles.
    ink = ImageDraw.Draw(m.textures["basecolor_Printed.png"])
    relief = ImageDraw.Draw(m.textures["normal_moulded.png"])
    for y in (278, 490):
        ink.line((0, y, 2047, y), (44, 45, 48), 2)
        relief.line((0, y-1, 2047, y-1), (128, 155, 252))
        relief.line((0, y+1, 2047, y+1), (128, 101, 252))
    ink.text((1024, 421), "12 × 1.75     47-203     BUTYL", font=font(28, True),
             anchor="mm", fill=(157, 155, 144))


def section(valve):
    name = "Valve" if valve else "Arc"
    m = Model("cycle_tube/"+name, name)
    m.material("Butyl", rgb("292a2b"), .58, .0, 1120., (.79, .56), .015)
    m.material("Chalk", rgb("ffd454"), .89, 0., 930.)
    m.finish(["Butyl"], tile_mm=56, pattern="moulded")
    profile = CrossSection.circle(SECTION, 64) - CrossSection.circle(SECTION-.95, 64)
    shell = (profile.translate((RADIUS, 0)).revolve(12, 360/COUNT)
             .rotate((0, 0, -180/COUNT)).translate((-RADIUS, 0, 0)))
    m.part("Wall", shell, "Butyl")
    offset = RADIUS*(cos(HALF)-1)
    m.capsule_collider("Jacket", (offset, 0, 0), SECTION, 2*RADIUS*sin(HALF), "Butyl", axis="Y")
    smooth_turns(m, "Wall")
    if valve:
        size_stamp(m)
        for metal in ("Brass", "Steel", "Ink"):
            m.material(metal, *MATERIALS[metal])
        # Valve stem is a hollow brass tube. Nut, cap and vulcanised base follow the same link.
        root = lathe([(0, 16), (11, 16), (11, 18), (8, 21), (6, 25), (5, 29), (0, 29)])
        m.part("Boot", root.rotate((0, -90, 0))-shell, "Butyl")
        stem = shaft(-44., 0, 0, 3.9, 30) - shaft(-44., 0, 0, 2.9, 32)
        m.part("Stem", stem, "Brass")
        m.part("DustCap", shaft(-60., 0, 0, 5.5, 13)-shaft(-55., 0, 0, 4., 9.), "Ink")
        m.detail("Thread", union(shaft(-31-i*.83, 0, 0, 4.23, .37) for i in range(28)), "Steel")
        m.detail("Ferrule", shaft(-30, 0, 0, 6., 2.2), "Brass")
        m.detail("CapRibs", union(box(-60, 0, 5.45, 11, .8, .7).rotate((i*18, 0, 0))
                                  for i in range(20)), "Ink")
        m.capsule_collider("Stem", (-39., 0, 0), 5.5, 44., "Brass")
        smooth_turns(m, "Boot", "Stem", "DustCap")
    m.export(NOTES, SOURCES)


def bend(stage, parent, child, index):
    """Resting end frames coincide. No link can move independently of its two neighbours."""
    joint = UsdPhysics.Joint.Define(stage, f"/Tube/Flex{index:02}")
    joint.CreateBody0Rel().SetTargets([parent.GetPath()])
    joint.CreateBody1Rel().SetTargets([child.GetPath()])
    joint.CreateCollisionEnabledAttr(False)
    x, y = RADIUS*(cos(HALF)-1), RADIUS*sin(HALF)
    joint.CreateLocalPos0Attr(Gf.Vec3f(x, y, 0)*.001)
    joint.CreateLocalPos1Attr(Gf.Vec3f(x, -y, 0)*.001)
    joint.CreateLocalRot0Attr(Gf.Quatf(Gf.Rotation(Gf.Vec3d.ZAxis(), 180/COUNT).GetQuat()))
    joint.CreateLocalRot1Attr(Gf.Quatf(Gf.Rotation(Gf.Vec3d.ZAxis(), -180/COUNT).GetQuat()))
    for axis in "XYZ":
        lock = UsdPhysics.LimitAPI.Apply(joint.GetPrim(), "trans"+axis)
        lock.CreateLowAttr(1.)
        lock.CreateHighAttr(-1.)
        turn = UsdPhysics.LimitAPI.Apply(joint.GetPrim(), "rot"+axis)
        turn.CreateLowAttr(-26.)
        turn.CreateHighAttr(26.)
        # USD angular drive units are per degree. Torque stiffness and damping
        # are estimates for 38 mm of a lightly inflated flexible tube.
        spring = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "rot"+axis)
        spring.CreateTypeAttr("force")
        spring.CreateTargetPositionAttr(0.)
        spring.CreateStiffnessAttr((.25 if axis == "Y" else .43)*pi/180)
        spring.CreateDampingAttr(.0038*pi/180)


def tube():
    section(False)
    section(True)
    tyre = Assembly("cycle_tube", "Tube")
    arcs = []
    for i in range(COUNT):
        angle = i*2*pi/COUNT
        position = (RADIUS*cos(angle), RADIUS*sin(angle), 0)
        arc = tyre.body(f"Arc{i:02}", position, "Arc" if i else "Valve")
        UsdGeom.XformCommonAPI(arc).SetRotate(Gf.Vec3f(0, 0, 360*i/COUNT))
        _physx(arc, "RigidBody", sleepThreshold=0., angularDamping=.9, linearDamping=.12,
               maxDepenetrationVelocity=.3)
        arcs.append(arc)
    for i, arc in enumerate(arcs):
        bend(tyre.stage, arc, arcs[(i+1)%COUNT], i)
    tyre.root.CreateAttribute("tube:radius", Sdf.ValueTypeNames.Double).Set(RADIUS*.001)
    tyre.root.CreateAttribute("tube:section", Sdf.ValueTypeNames.Double).Set(SECTION*.001)
    tyre.save(NOTES, SOURCES)


def basin():
    m = Model("wash_basin", "Basin")
    m.material("Enamel", rgb("deebe9"), .31, .01, 7850., (.43, .35), .035)
    m.material("Teal", rgb("28636b"), .22, .21, 7850., (.43, .35), .035)
    m.material("Rubber", *MATERIALS["Rubber"])
    m.material("Water", (.94, .984, 1.), .017, 0., 998.)
    m.finish(["Enamel", "Teal"], tile_mm=114, pattern="screen")
    m.finish(["Rubber"], tile_mm=33)
    surface = UsdShade.Shader.Get(m.looks, "/Looks/Water/Surface")
    surface.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(.041)
    surface.CreateInput("ior", Sdf.ValueTypeNames.Float).Set(1.333)
    # The mass comes from the closed volume. At runtime the free surface
    # refracts the submerged rubber. The enamel hides the other boundaries.
    water = UsdShade.Material.Get(m.looks, "/Looks/Water")
    optics = UsdShade.Shader.Define(m.looks, "/Looks/Water/Transmission")
    optics.SetSourceAsset(Sdf.AssetPath("OmniGlass.mdl"), "mdl")
    optics.SetSourceAssetSubIdentifier("OmniGlass", "mdl")
    optics.CreateInput("thin_walled", Sdf.ValueTypeNames.Bool).Set(False)
    optics.CreateInput("glass_color", Sdf.ValueTypeNames.Color3f).Set((.966, .994, 1.))
    optics.CreateInput("depth", Sdf.ValueTypeNames.Float).Set(.068)
    optics.CreateInput("glass_ior", Sdf.ValueTypeNames.Float).Set(1.333)
    optics.CreateInput("frosting_roughness", Sdf.ValueTypeNames.Float).Set(.002)
    water.CreateSurfaceOutput("mdl").ConnectToSource(optics.CreateOutput("out", Sdf.ValueTypeNames.Token))
    m.gloss(["Enamel", "Teal"], roughness=.245)
    foot = lathe([(126, 0), (135, 0), (136, 1), (136, 4), (125, 4), (125, 1)])
    m.part("Pad", foot, "Rubber")
    annular_contacts(m, "Pad", 125, 135, 0., 4., "Rubber", n=28)
    wall = lathe([(0, 4), (143, 4), (149, 5), (153, 8), (156.2, 15), (165.2, 94),
                  (164, 94), (155, 15.5), (152, 9), (148, 6.5), (143, 5.2), (0, 5.2)], 128)
    m.part("Bowl", wall, "Enamel")
    m.convex_collider("Base", disk(0, 0, 4.6, 149, 1.2, 28), "Enamel")
    roll = lathe([(164, 94), (164, 96), (165, 98), (169, 99), (172, 97), (173, 94),
                  (171, 92), (169, 93), (169, 95), (167, 95), (166, 94)], 128)
    m.part("RolledEdge", roll, "Teal")
    annular_contacts(m, "Lip", 164., 173., 93., 99., "Teal", n=40)
    # Sloped facets follow the opening all the way down into the bowl.
    for i in range(40):
        a = 2*pi*i/40
        m.collider(f"Wall{i}", (159.4*cos(a), 159.4*sin(a), 50), (2., 26., 90.), "Enamel",
                   angles=(0, 6.55, 9*i))
    for i, z in enumerate((80, 84)):
        r = 156.2+(z-15)*9/79
        m.detail(f"Stripe{i}", ring(r+.24, .4, 1.55, 128).translate((0, 0, z)), "Teal")
    # Close the volume for mass and resolve capillary rings on the top face.
    profile = [(0, 5.21), (142, 5.21), (147.8, 6.6), (151.8, 9.1), (154.8, 15.6), (160.4, 65.)]
    profile.extend((r, 65.) for r in range(158, -1, -2))
    m.part("Water", lathe(profile, 384), "Water")
    smooth_turns(m, "Bowl", "Pad", "RolledEdge", "Water")
    m.export(["Enamelled steel basin filled to 65 mm. The water charge adds its mass to the vessel.",
              "Buoyancy and drag drive the moving waterline. Small optical waves have no feedback on contact forces.",
              ESTIMATES], SOURCES)


def crayon():
    holder = Model("chalk_holder", "Stand")
    for k in ("Steel", "Rubber", "Charcoal"):
        holder.material(k, *MATERIALS[k])
    holder.finish(["Steel", "Charcoal"], tile_mm=65, pattern="brushed")
    holder.part("Base", disk(0, 0, 1.5, 30., 3), "Rubber")
    holder.part("Cup", lathe([(0, 3), (30, 3), (31.5, 5), (31.5, 11), (30, 13),
                              (18, 13), (16, 16), (16, 29), (15, 30), (13.3, 30), (13.3, 7), (0, 7)]),
                "Charcoal")
    holder.part("Liner", disk(0, 0, 8, 13, 2), "Rubber")
    holder.detail("Edge", ring(31.8, .5, 1.8).translate((0, 0, 8.2)), "Steel")
    holder.convex_collider("Sole", disk(0, 0, 1.5, 30., 3), "Rubber")
    holder.convex_collider("Socket", disk(0, 0, 5, 30., 4), "Charcoal")
    holder.convex_collider("Seat", disk(0, 0, 8, 13, 2), "Rubber")
    annular_contacts(holder, "Foot", 13.3, 31, 7., 13., "Charcoal", n=24)
    annular_contacts(holder, "Throat", 13.3, 16, 13., 30., "Charcoal", n=24)
    smooth_turns(holder, "Cup", "Liner", "Base")
    holder.export(["Weighted desk stand. The socket has a soft floor and an open centre.", ESTIMATES], STOCK)

    m = Model("tyre_chalk", "Chalk")
    m.material("Wax", rgb("ffda45"), .81, .0, 940., (.68, .53), .005)
    m.material("Grip", rgb("efae2e"), .52, .02, 990., (.84, .67), .035)
    m.material("Ink", *MATERIALS["Ink"])
    m.finish(["Grip", "Ink", "Wax"], tile_mm=55)
    tip = lathe([(0, 0), (4.8, 0), (5.5, 1), (6, 4), (6, 16), (0, 16)])
    m.part("Nib", tip, "Wax")
    m.convex_collider("Nib", tip, "Wax")
    jacket = lathe([(0, 16), (7, 16), (10.5, 20), (10.5, 87), (10, 88), (0, 88)])
    m.part("Sleeve", jacket, "Grip")
    m.convex_collider("Sleeve", jacket, "Grip")
    top = lathe([(0, 88), (11., 88), (11., 95), (10, 96), (0, 96)])
    m.part("Cap", top, "Ink")
    m.convex_collider("Cap", top, "Ink")
    for i, z in enumerate((22, 25, 79, 82)):
        m.detail(f"Band{i}", ring(10.61, .32, 1.3).translate((0, 0, z)), "Ink")
    m.detail("Ribs", union(box(10.5, 0, 62, .62, .85, 29).rotate((0, 0, 10*i))
                            for i in range(36)), "Grip")
    for i in range(4):
        letters = place(text_solid("TYRE", 4.2, .35), (-10.51, 0, 36), "-x", 90.)
        m.detail(f"Brand{i}", letters.rotate((0, 0, 90*i)), "Ink")
    smooth_turns(m, "Nib", "Sleeve", "Cap")
    m.export(["Wax transfer is local to the exposed end of the crayon.", ESTIMATES], SOURCES)


def build():
    tube()
    basin()
    crayon()


if __name__ == "__main__":
    build()
