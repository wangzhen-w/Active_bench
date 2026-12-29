"""A clamped door on a padded repair stand and an illuminated line board."""

from math import atan2, degrees, hypot

from manifold3d import CrossSection, Manifold, Mesh64
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdPhysics, UsdShade

from code_assets_gen.curves import tube
from code_assets_gen.lighting import radiance
from .craft import ESTIMATES, disk, lathe, rgb, smooth_turns, text_solid
from .instrument_parts import MATERIALS, STOCK, prism
from .model import Model, box, plate
from .trim import place, ring, screws

SOURCES = [
    "https://www.eastwood.com/images/library/16185Q.pdf#page=2",
    "https://americandentspecialists.com/why-we-use-light-boards-in-paintless-dent-repair/",
    "https://www.mdtools.co.uk/product/folding-panel-stand/",
    *STOCK,
]


def sheet_height(x, y):
    z = 802.-.000156*x**2 - .000023*y**2
    z += 5.*np.exp(-((x-248)/18.)**2)-7.*np.exp(-((x+210)/24.)**2)
    z -= 13.*np.exp(-(((x-193)/40.)**2+((y+318)/79.)**2)**1.75)
    z -= 6.*np.exp(-np.maximum(0., 502.-abs(y))/4.)
    return z


def panel():
    """Closed cover with a pressing at the sill and a recess behind the handle.

    Keep a two millimetre sampling pitch in the part of the skin used for
    inspection. The painted surface and triangle contact shape share this grid.
    """
    xx = np.unique(np.r_[np.linspace(-236, -176, 16), np.arange(-176, 124, 2), np.arange(124, 313, 4)])
    yy = np.unique(np.r_[np.linspace(-512, -205, 54), np.arange(-205, 206, 2), np.linspace(205, 512, 54)])
    x, y = np.meshgrid(xx, yy)
    # The leading (hinge) edge is straighter than the trailing shut line.
    y = y*(1.-.028*((x-50)/310)**2) + .00009*(x+131)**2
    x = x+(.000055*(y-39)**2)*np.clip((-x-130)/106., 0., 1.)
    radius = np.maximum(0., abs(y)-471.)/41.
    x -= np.sign(x-20)*17*radius**3
    z = sheet_height(x, y)
    v = np.c_[x.ravel(), y.ravel(), z.ravel()]
    back = v.copy()
    back[:, 2] = 702.
    index = np.arange(z.size).reshape(x.shape)
    a, b = index[:-1, :-1].ravel(), index[:-1, 1:].ravel()
    c, d = index[1:, 1:].ravel(), index[1:, :-1].ravel()
    front = np.vstack((np.c_[a, b, c], np.c_[a, c, d]))
    edge = np.r_[index[0, :-1], index[:-1, -1], index[-1, :0:-1], index[:0:-1, 0]]
    nxt = np.roll(edge, -1)
    count = len(v)
    tri = np.vstack((front, front[:, ::-1]+count, np.c_[edge, edge+count, nxt],
                     np.c_[nxt, edge+count, nxt+count]))
    return Manifold(Mesh64(np.vstack((v, back)), tri.astype(np.uint64)))


def trim_strip(x, y, z, width, length, thickness, radius):
    # Bend the extrusion around the door. Long triangles connecting just the
    # ends would cut through the crown of the sheet.
    def conform(points):
        xyz = points.copy()
        xyz[:, 2] += sheet_height(xyz[:, 0], xyz[:, 1])
        return xyz

    blank = plate(x, y, z, width, length, thickness, radius, min(.45, .28*thickness))
    return blank.refine_to_length(24.).warp_batch(conform)


def hardware(m):
    for i, (x, y) in enumerate([(-109, 509), (176, 520)]):
        m.detail(f"MountingPlate{i}", place(plate(0, 0, 0, 93, 50, 16, 5, 2),
                                           (x, y, 740), side="y"), "Paint")
        hinge = disk(0, 0, 0, 12, 49).rotate((0, 90, 0)).translate((x, y+14, 740))
        m.detail(f"Hinge{i}", hinge, "Steel")
        pin = disk(0, 0, 0, 5, 57).rotate((0, 90, 0)).translate((x, y+14, 740))
        m.detail(f"Pin{i}", pin, "Chrome")
        screws(m, f"HingeBolt{i}", [(x+k, y+8, 740) for k in (-35, 35)], "Steel", "Rubber",
               radius=6., side="y")
    m.detail("Striker", place(plate(0, 0, 0, 77, 58, 14, 6), (152, -504, 743), side="-y"), "Steel")
    m.detail("Catch", place(plate(0, 0, 0, 41, 21, 1.8, 3), (142, -511, 745), side="-y"), "Seals")
    screws(m, "LatchBolt", [(176, -511, 728), (176, -511, 756), (125, -511, 728)], "Chrome", "Seals",
           radius=5, side="-y")


def pressing(m):
    cover = panel()
    m.part("Skin", cover, "Paint")
    smooth_turns(m, "Skin", angle=42)
    mesh, _, _ = m._mesh(m.root+"/Collision/Skin", cover)
    UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr("none")
    m._bind(mesh.GetPrim(), "Paint", True)
    # Closed door with the window wound down. The black inner belt and the
    # painted outer flange meet at the window channel.
    profile = [(295, -482), (679, -444), (705, -430), (720, -380), (721, 64),
               (709, 118), (672, 166), (365, 465), (295, 489)]
    outer = CrossSection([profile])
    frame = (outer-outer.offset(-37)).extrude(33).translate((0, 0, 721))
    m.part("GlassRun", frame - box(190, 0, 736, 244, 1180, 100), "Seals")
    for name, curve, z, mat in [
        ("FrontEdge", outer-outer.offset(-6), 754, "Chrome"),
        ("Gasket", outer.offset(-27)-outer.offset(-36), 754, "Rubber"),
    ]:
        m.detail(name, curve.extrude(2).translate((0, 0, z)), mat)
    # The upper window opening is empty, including the collision mesh.
    for i, (a, b) in enumerate(zip(profile, profile[1:])):
        x, y = np.mean((a, b), axis=0)
        u, v = np.subtract(b, a)
        ang = degrees(atan2(v, u))
        m.collider(f"Pillar{i}", (x-17*v/hypot(u, v), y+17*u/hypot(u, v), 737),
                   (hypot(u, v), 34, 33), "Seals", angles=(0, 0, ang))
    m.detail("Belt", trim_strip(297, 6, .85, 18, 942, 5.5, 7), "Seals")
    m.detail("BeltTrim", trim_strip(294, 6, 4.02, 6, 926, 1.3, 2), "Chrome")
    m.detail("Rocker", trim_strip(-164, 0, .9, 12, 957, 4, 5), "Seals")
    m.detail("Reveal", trim_strip(-165, 0, 3.24, 5.5, 938, 1., 2), "Chrome")
    hardware(m)
    m.detail("MirrorBase", CrossSection([[(321, 257), (457, 301), (321, 437)]]).extrude(13)
             .translate((0, 0, 748)), "Seals")
    for i, y in enumerate((279, 339, 371)):
        m.detail(f"Mount{i}", disk(346 if i != 1 else 377, y, 761, 7, 2), "Rubber")
    # The grab handle straddles the stamped recess.
    for i, y in enumerate((-411, -223)):
        m.detail(f"Seat{i}", plate(193, y, 794, 35, 38, 12, 14, 3), "Seals")
        m.detail(f"Return{i}", plate(193, y, 807, 29, 32, 25, 12, 4), "Paint")
        m.collider(f"Return{i}", (193, y, 807), (26, 28, 25), "Paint")
    m.detail("Handle", plate(193, -317, 822, 30, 218, 19, 14, 6), "Paint")
    m.detail("HandleLine", plate(199, -317, 831, 5, 175, 1.7, 2), "Chrome")
    m.detail("Lock", disk(193, -408, 831.5, 7, 1), "Chrome")
    m.detail("Slot", box(193, -408, 832, 7, 1.1, .5), "Seals")
    m.collider("Handle", (193, -317, 822), (30, 217, 20), "Paint")


def rack(m):
    # Two welded A-frames and neoprene crossbars bolted to a repair bay.
    for i, x in enumerate((-136, 236)):
        rail = disk(0, 0, 0, 24., 778).rotate((90, 0, 0)).translate((x, 0, 678))
        m.part(f"Cradle{i}", rail, "Foam")
        m.collider(f"Cradle{i}", (x, 0, 678), (36, 778, 48), "Foam")
        for j, y in enumerate((-326, 326)):
            base = disk(x, y, 5, 42, 10)
            m.part(f"Foot{i}{j}", base, "Rubber")
            m.convex_collider(f"Foot{i}{j}", base, "Rubber")
            prism(m, f"Post{i}{j}", (x, y, 332), (34, 34, 644), "Frame", 6)
            m.detail(f"Collar{i}{j}", plate(x, y, 415, 40, 40, 45, 6), "Seals")
            m.detail(f"Socket{i}{j}", plate(x, y, 642, 47, 56, 25, 7), "Steel")
            m.detail(f"Bolt{i}{j}", disk(0, 0, 0, 6, 47, 6).rotate((0, 90, 0))
                     .translate((x, y, 414)), "Steel")
            # Two short over-centre clamps bind the interior flange against the pads.
            m.detail(f"Clamp{i}{j}", plate(x, 384*np.sign(y), 690, 62, 34, 49, 6, 2), "Steel")
            m.detail(f"Latch{i}{j}", plate(x, 408*np.sign(y), 684, 20, 49, 12, 6), "Amber")
        prism(m, f"Brace{i}", (x, 0, 148), (30, 618, 24), "Frame", 2)
    for j, y in enumerate((-326, 326)):
        prism(m, f"Tie{j}", (50, y, 148), (338, 32, 24), "Frame", 3)
    screws(m, "Anchor", [(x+i, y, 10) for x in (-136, 236) for y in (-326, 326)
                           for i in (-31, 31)], "Steel", "Seals", radius=5)


def light_board(m):
    # A cantilever bolted to the rear of the stand holds a five-line diffuser.
    prism(m, "BoomFoot", (540, 326, 148), (574, 32, 24), "Frame", 3)
    prism(m, "LampPost", (843, 326, 800), (32, 32, 1328), "Frame", 4)
    prism(m, "Arm", (843, 155, 1440), (32, 310, 32), "Frame", 4)
    prism(m, "Rail", (543, -16, 1440), (632, 32, 32), "Frame", 4)
    prism(m, "Bracket", (300, -16, 1411), (84, 45, 26), "Seals", 6)
    prism(m, "Panel", (300, 0, 1385), (590, 150, 26), "Seals", 13, 3)
    for i, y in enumerate((-56, -28, 0, 28, 56)):
        m.detail(f"Strip{i}", plate(300, y, 1371, 565, 13, 2, 6, .5), "Warm" if i % 2 else "Cool")
    m.detail("Badge", plate(301, 45, 1398.2, 156, 19, .4, 4), "Amber")
    m.detail("Label", text_solid("PDR   /   5 LINE", 9, .25).translate((301, 45, 1398.4)), "Seals")
    m.detail("Grip", disk(0, 0, 0, 19, 37).rotate((0, 90, 0)).translate((843, 326, 1440)), "Amber")
    m.detail("Adapter", plate(511, 23, 1411, 92, 42, 25, 5, 3), "Seals")
    m.detail("Lead", tube([(555, 23, 1411), (575, 21, 1413), (600, 16, 1440),
                           (628, 6, 1461), (694, 0, 1462), (829, 0, 1462),
                           (847, 27, 1462), (855, 284, 1461), (865, 322, 1440),
                           (865, 335, 1383), (865, 336, 70), (872, 336, 27), (901, 336, 19)], 4),
             "Rubber", angle=45)
    for i, z in enumerate((292, 855, 1340)):
        m.detail(f"CordClip{i}", plate(849, 326, z, 47, 40, 14, 5), "Seals")
    m.detail("FloorSocket", plate(925, 336, 4, 81, 84, 8, 8), "Frame")
    m.detail("Plug", plate(920, 336, 21, 42, 29, 26, 8, 2), "Seals")


def station():
    m = Model("door_station", "Bodywork")
    for key in ("Steel", "Rubber", "Amber"):
        m.material(key, *MATERIALS[key])
    # Mean densities include the hollow posts and the cavity inside the assembled door.
    m.material("Paint", rgb("194062"), .071, .42, 347., (.49, .34))
    m.gloss(["Paint"], roughness=.035)
    m.material("Seals", rgb("252831"), .43, .04, 758., (.56, .42))
    m.material("Frame", rgb("64727e"), .34, .55, 1230., (.51, .34))
    m.material("Foam", rgb("43454b"), .88, 0., 265., (.84, .64))
    m.coating("Chrome", (.62, .64, .67), .18, .93)
    for key, tint in (("Cool", (.88, .96, 1.)), ("Warm", (1., .82, .55))):
        m.coating(key, tint, .32)
        node = UsdShade.Shader.Get(m.looks, "/Looks/"+key+"/Surface")
        node.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*tint)*9.)
    m.finish(["Frame", "Foam", "Seals", "Amber"], tile_mm=93, pattern="powder")
    pressing(m)
    rack(m)
    light_board(m)
    m.export(["Original full-size door clamped to a bolted workstation. Kinematic during inspection.",
              "The measured support is the same triangle surface as the dented paint. "
              "The as-built inertia is retained when the local dent is sampled.",
              "Closures, hollow sections, wiring and rollers are included in effective densities.",
              "Original artwork and proportions. The five diffuse strips are backed by narrow rectangular lights.",
              ESTIMATES], SOURCES)
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    root = stage.GetDefaultPrim()
    UsdPhysics.RigidBodyAPI(root).CreateKinematicEnabledAttr(True)
    root.GetAttribute("physxRigidBody:enableCCD").Set(False)
    for i, y in enumerate((-56, -28, 0, 28, 56)):
        light = UsdLux.RectLight.Define(stage, root.GetPath().AppendChild(f"Line{i}"))
        light.AddTranslateOp().Set((.300, .001*y, 1.3696))
        light.CreateWidthAttr(.565)
        light.CreateHeightAttr(.013)
        radiance(light, 8100., 3750 if i % 2 else 6050, visible=True)
    stage.GetRootLayer().Save()


def marker():
    m = Model("dent_ring", "Marker")
    m.material("Vinyl", rgb("fe532d"), .48, .0, 1080., (.83, .61), .04)
    m.coating("White", rgb("fff4d9"), .49)
    m.finish(["Vinyl"], tile_mm=42)
    rim = lathe([(20., 0.), (28., 0.), (29., 1.), (29., 4.), (28., 5.), (20., 5.), (19., 4.), (19., 1.)])
    foot = plate(-31, 0, 2.5, 18, 27, 5, 5, .8)
    m.part("Rim", rim+foot, "Vinyl")
    for j in range(16):
        a = j*22.5
        seg = box(24, 0, 2.5, 9, 9.5, 5).rotate((0, 0, a))
        m.convex_collider(f"Arc{j}", seg, "Vinyl")
    m.collider("Sole", (-31, 0, 2.5), (16, 25, 5), "Vinyl")
    prism(m, "Tab", (-31, 0, 19), (14, 24, 28), "Vinyl", 4, 1)
    m.detail("Accent", ring(26., 1.3, .14).translate((0, 0, 5)), "White")
    for i in range(3):
        m.detail(f"Rib{i}", plate(-31+i*3-3, 0, 33.25, 1.6, 16, .5, .7), "Vinyl")
    smooth_turns(m, "Rim")
    m.export(["Soft edging and raised rectangular grip. Separate inner and outer edges leave the centre open.",
              "The rim contacts the painted skin through sixteen short arc segments.", ESTIMATES], SOURCES)


def build():
    station()
    marker()


if __name__ == "__main__":
    build()
