"""Build a gravity sorter with an exchangeable guide, slide gate and receiving cup.

The track descends towards -X in the machine frame. The two slides run along Y.
All dimensions are in mm. The board, gate, carriage and ball are separate bodies.
"""

from math import asin, atan, degrees, hypot

from manifold3d import Manifold
import numpy as np
from pxr import Usd, UsdGeom, UsdLux, Vt

from .craft import disk, slot_screws, smooth_turns
from .model import Model, _physx, box, face, plate, shaft, union

ACETAL = "https://hartfordtechnologies.com/precision-balls/industrial-plastic-balls/acetal-balls/"
ALUMINIUM = "https://asm.matweb.com/search/specificmaterial.asp?bassnum=ma6061o"
ACRYLIC = "https://www.plexiglas.de/files/plexiglas-content/pdf/technische-informationen/222-7-PLEXIGLAS-Resist-EN.pdf#page=2"
RUBBER = "https://www.nationalsilicone.com/wp-content/uploads/2023/02/81-SIL-SS.pdf#page=1"
NOTES = [
    "Original tabletop gravity sorter. POM, cast acrylic, aluminium and silicone nominal densities.",
    "Colours, dry friction, restitution, joint damping and rolling loss are estimates. Rigid contacts.",
]
GRADE = .013
BED_UNDERSIDE = 100 - 5*hypot(1, GRADE)
LANES = (-52, 0, 52)


def _materials(m):
    m.material("Ivory", (.621, .575, .459), .39, 0, 1190, (.4, .3))
    m.material("Blue", (.024, .098, .317), .38, 0, 1420, (.25, .19))
    m.material("Orange", (.93, .16, .01), .36, 0, 1420, (.42, .31))
    m.material("Alloy", (.65, .68, .71), .3, .94, 2700, (.36, .25))
    m.material("Silicone", (.013, .016, .021), .77, 0, 1150, (.9, .72), .06)
    m.finish(["Ivory", "Blue", "Orange"], tile_mm=55.)


def _piece(m, name, solid, material, group=""):
    m.part(name, solid, material, group)
    m.convex_collider(name, solid, material, group)


def _sloped(x, z, width, height, y=0, depth=160):
    """Rectangular section tilted about its centre so that the top follows z + grade*x."""
    return box(0, 0, -height/2, width, depth, height).rotate(
        (0, -degrees(atan(GRADE)), 0)).translate((x, y, z + GRADE*x))


def _stand(m):
    _piece(m, "Deck", plate(-10, 0, 5.5, 410, 182, 5, 12, 1), "Blue")
    for i, x in enumerate((-177, 157)):
        for j, y in enumerate((-64, 64)):
            _piece(m, f"Foot{i}{j}", plate(x, y, 1.5, 36, 30, 3, 5, .4), "Silicone")

    for i, x in enumerate((-132, 141)):
        h = BED_UNDERSIDE+GRADE*x-8
        # A rigid portal leaves the underside accessible.
        for j, y in enumerate((-67, 67)):
            pillar = plate(0, 0, 53, 14, 18, 94, 3, .45).translate((x, y, 0))
            pillar = pillar ^ _sloped(x, BED_UNDERSIDE, 20, 96)
            pillar = pillar ^ box(x, y, 58, 20, 24, 100)
            _piece(m, f"Post{i}{j}", pillar, "Alloy")
            base = plate(x, y, 11, 24, 28, 6, 3, .6) - pillar
            m.part(f"Boot{i}{j}", base, "Blue")
            m.collider(f"Boot{i}{j}", (x, y, 11), (24, 28, 6), "Blue")
        _piece(m, f"Beam{i}", box(x, 0, 8+h-7, 12, 116, 12), "Blue")

    axles = union(shaft(0, 0, 0, 3.5, 165).rotate((0, 0, 90)).translate((x, 0, 18))
                  for x in (-186, -162))
    m.part("CarriageRails", axles, "Alloy")
    for i, x in enumerate((-186, -162)):
        m.convex_collider(f"Rail{i}", shaft(0, 0, 0, 3.5, 165).rotate((0, 0, 90))
                          .translate((x, 0, 18)), "Alloy")
    for i, y in enumerate((-84, 84)):
        end = plate(-174, y, 17, 46, 10, 18, 3, .7)
        m.part(f"Stop{i}", end-axles, "Blue")
        m.convex_collider(f"Stop{i}", end, "Blue")


def _track(m):
    # One continuous ramp and a common loading throat. The opaque cartridge
    # hides the two rails that steer the marble before it reaches the window.
    bed = _sloped(17, 100, 342, 5) - box(189, 0, 100, 2, 164, 20)
    _piece(m, "Bed", bed, "Blue")
    for i, sign in enumerate((-1, 1)):
        _piece(m, f"Throat{i}", plate(174.5, sign*12.5, 113, 21, 3, 20, 1), "Blue")
        _piece(m, f"Guide{i}", plate(-50, sign*12.5, 113, 100, 3, 20, 1.4), "Blue", "Diverter")
    _piece(m, "Backstop", plate(186, 0, 113, 2, 22, 20, .8), "Blue")

    for i, y in enumerate(LANES):
        end = 54 if y else 48
        for j, side in enumerate((-1, 1)):
            guide = plate((end-154)/2, y+side*12.5, 113, end+154, 3, 20, 1.4)
            # The downstream part hangs from the roof on both sides of the sight port.
            _piece(m, f"Channel{i}{j}", guide, "Blue")

    # The gate retracts through a slot in the +Y wall.
    for i, y in enumerate((-78, 78)):
        wall = box(17, y, 110, 342, 4, 26) - _sloped(17, 100, 350, 12)
        if y > 0:
            wall -= box(161, y, 112, 5, 7, 13)
            for n, (x, width) in enumerate(((2.25, 312.5), (175.75, 24.5))):
                m.collider(f"Wall{i}{n}", (x, y, 113), (width, 4, 20), "Ivory")
        else:
            m.collider("Wall", (17, y, 113), (342, 4, 20), "Ivory")
        m.part(f"Wall{i}", wall, "Ivory")
    _piece(m, "Endplate", box(190, 0, 110, 4, 160, 26), "Ivory")
    # Three separate outfeeds. The lip is above the travelling cup.
    for i, y in enumerate((-78, -26, 26, 78)):
        _piece(m, f"Dividers{i}", plate(-174, y, 103, 40, 4, 40, 1), "Ivory")
    _piece(m, "Lip", plate(-196, 0, 103, 4, 160, 40, 1.5), "Blue")


def _cover(m):
    # Parallel cheeks displaced 67 mm in X over a 58 mm rise. A vertical
    # overhead observer sees the outside of the hood, not the marble below.
    opening = box(-18, 0, 125, 34, 150, 8)
    filler = disk(172, 0, 125, 10.5, 10)
    roof = plate(-3, 0, 125, 392, 164, 4, 5, .6)
    pad = plate(172, 0, 125.5, 36, 30, 5, 6)
    holes, heads = slot_screws((x, y, 127) for x in (-188, -118, 78, 181) for y in (-77, 77))
    # A flush opal PMMA light guide occupies the near edge of the opening.
    # Replace the same volume of acrylic and retain the unbroken roof collider.
    lens = face(-35.75, 0, 125, 1.5, 138, 3.2, .75)
    m.material("Opal", (.81, .84, .85), .48, 0, 1190)
    m.part("Roof", roof-opening-pad-holes-lens, "Ivory")
    m.part("Diffuser", lens, "Opal")
    # Flush inspection strip under the outlet canopy, clear of the drop path.
    m.part("OutletDiffuser", plate(-189, 0, 122.55, 3.4, 144, .9, 1.2), "Opal")
    m.part("ScrewHeads", heads, "Alloy")
    m.part("LoadingRing", pad-filler, "Blue")
    for i, (x, w) in enumerate(((-117, 164), (80.25, 162.5), (187.75, 10.5))):
        m.collider(f"Roof{i}", (x, 0, 125), (w, 164, 4), "Ivory")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Ring{i}", (172, sign*46.25, 125), (21, 71.5, 4), "Blue")
        m.collider(f"RoofRim{i}", (-18, sign*78.5, 125), (34, 7, 4), "Ivory")

    def slant(x, y, width, depth):
        skew = ((1., 0., -67/58, 0.), (0., 1., 0., 0.), (0., 0., 1., 0.))
        return box(x, y, 29, width, depth, 58).transform(skew).translate((0, 0, 127))

    for i, x in enumerate((-38, 2)):
        _piece(m, f"Louver{i}", slant(x, 0, 6, 156), "Blue")
    for i, y in enumerate((-76.5, 76.5)):
        _piece(m, f"Cheek{i}", slant(-18, y, 34, 3), "Ivory")
    rim = plate(-85, 0, 186, 48, 159, 2, 4, .3)-box(-85, 0, 186, 34, 150, 5)
    m.part("Eyepiece", rim, "Orange")
    for i, side in enumerate((-1, 1)):
        m.collider(f"Trim{i}", (-85+20.5*side, 0, 186), (7, 159, 2), "Orange")
        m.collider(f"Ends{i}", (-85, 77.25*side, 186), (34, 4.5, 2), "Orange")

    # This printed diagram shows all three paths, independent of the actual insert.
    def line(a, b):
        return Manifold.batch_hull([disk(x, y, 127.07, 1.75, .14, 20) for x, y in (a, b)])

    paths = [line((143, 0), (119, 0))]
    for y in LANES:
        paths += [line((119, 0), (61, y)), line((61, y), (24, y))]
        paths += [line((24, y), (33, y+delta)) for delta in (-8, 8)]
    hub = disk(119, 0, 127.07, 6.5, .14)
    m.part("Flow", union(paths)-hub, "Blue")
    m.part("Hub", hub, "Orange")
    smooth_turns(m, "Roof", "Deck", "CarriageRails", "LoadingRing", "Hub")

    # Repeated marker groups match the narrow viewing slot to the three outlets.
    for i, y in enumerate(LANES):
        for j, (x, z) in enumerate(((-177, 127), (-105.5, 187))):
            m.part(f"Index{i}{j}", union(disk(x, y+(k-i/2)*8, z+.1, 2.3, .2)
                                        for k in range(i+1)), "Blue")


def _sight_light(m):
    """Fixed illumination inside the guide and beneath the outlet canopy."""
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    lamp = UsdLux.RectLight.Define(stage, m.root+"/SightLight")
    # Keep the effective emitting plane 3 mm in front of the diffuser to avoid
    # self-shadowing in RTX at grazing angles. Rotate -Z into +X.
    lamp.AddTranslateOp().Set((-.032, 0., .125))
    lamp.AddRotateYOp().Set(-90.)
    lamp.CreateWidthAttr(.0026)
    lamp.CreateHeightAttr(.136)
    lamp.CreateNormalizeAttr(False)
    lamp.CreateIntensityAttr(32000.)
    lamp.CreateEnableColorTemperatureAttr(True)
    lamp.CreateColorTemperatureAttr(4900.)
    outlet = UsdLux.RectLight.Define(stage, m.root+"/OutletLight")
    outlet.AddTranslateOp().Set((-.189, 0., .121))
    outlet.CreateWidthAttr(.003)
    outlet.CreateHeightAttr(.142)
    outlet.CreateNormalizeAttr(False)
    outlet.CreateIntensityAttr(11800.)
    outlet.CreateEnableColorTemperatureAttr(True)
    outlet.CreateColorTemperatureAttr(4900.)
    stage.GetRootLayer().Save()


def build_run():
    m = Model("marble_run", "Run")
    _materials(m)
    _stand(m)
    _track(m)
    _cover(m)
    m.frame("GateSlide", (161, 0, 112))
    m.frame("CupSlide", (-174, 0, 0))
    m.frame("Start", (172.05, 0, 109.04+172.05*GRADE))
    angle = degrees(asin(52/100))
    layouts = {name: {"Diverter": (148, 0, 0, yaw)}
               for name, yaw in (("middle", 0), ("near", -angle), ("far", angle))}
    m.export(NOTES + [
        "1.3% grade, 22 mm lane clearance at 52 mm pitch. Reversible 100 mm guide in a closed cartridge.",
        "Rounded guide contacts, one uninterrupted ramp, open slanted sight port and three separate chutes.",
        "Fixed guide and outlet strips, about 36 lm and 16 lm. The acrylic diffusers share the cover's density.",
        "Sliding interfaces are constrained by two passive prismatic joints. Flush trim omitted from contacts.",
    ], [ACETAL, ALUMINIUM, ACRYLIC, RUBBER], layouts, variant_set="lane")
    _sight_light(m)


def build_gate():
    m = Model("marble_gate", "Gate")
    _materials(m)
    _piece(m, "Pin", plate(0, 46, 0, 4, 112, 12, 1, .2), "Alloy")
    grip = plate(0, 115, 17, 30, 26, 54, 5, 1.2)
    arrow = box(0, 113, 43.7, 3, 13, .6)
    for s in (-1, 1):
        arrow += box(0, 0, 43.7, 3, 11, .6).rotate((0, 0, s*46)).translate((s*3.5, 119, 0))
    m.part("Grip", grip-arrow, "Orange")
    smooth_turns(m, "Grip")
    m.part("Pull", arrow, "Ivory")
    m.convex_collider("Grip", grip, "Orange")
    m.export(NOTES + [
        "Captive aluminium shutter with acetal pull. Travel 24 mm with no return spring.",
        "The grip and arrow are flush. Bar retraction clears the ball completely.",
    ], [ACETAL, ALUMINIUM, ACRYLIC])


def build_cup():
    m = Model("marble_cup", "Cup")
    _materials(m)
    block = plate(0, 0, 18, 44, 46, 16, 3, .6)
    bores = union(shaft(0, 0, 0, 3.7, 55).rotate((0, 0, 90)).translate((x, 0, 18))
                  for x in (-12, 12))
    m.part("BearingBlock", block-bores, "Blue")
    m.convex_collider("BearingBlock", block, "Blue")
    _piece(m, "Floor", plate(0, 0, 27, 54, 40, 2, 2), "Ivory")
    _piece(m, "Liner", plate(0, 0, 29, 54, 40, 2, 2), "Silicone")
    # The final drop approaches 1.2 m/s. Predict contact one 4 ms step in advance.
    liner = m.geometry.GetPrimAtPath(m.root+"/Collision/Liner")
    _physx(liner, "Collision", contactOffset=.005)
    wall = plate(0, 0, 46, 60, 46, 40, 5, .6)-plate(0, 0, 46, 54, 40, 44, 2)
    m.part("Cup", wall, "Ivory")
    for i, side in enumerate((-1, 1)):
        m.collider(f"End{i}", (28.5*side, 0, 46), (3, 46, 40), "Ivory")
        m.collider(f"Side{i}", (0, 21.5*side, 46), (54, 3, 40), "Ivory")
    _piece(m, "Strut", plate(-38, 0, 38, 16, 17, 14, 1), "Blue")
    _piece(m, "Handle", plate(-59, 0, 54, 26, 24, 50, 4, .8), "Blue")
    arrow = box(-59, 0, 79.1, 2.7, 18, .2)
    for end in (-1, 1):
        for side in (-1, 1):
            wing = box(0, 0, 79.1, 2.7, 7.5, .2).rotate((0, 0, side*end*45))
            arrow += wing.translate((-59+2.4*side, 6.3*end, 0))
    m.part("Travel", arrow, "Ivory")
    smooth_turns(m, "Cup", "Handle", "BearingBlock", "Floor")
    m.export(NOTES + [
        "Carriage runs on two 7 mm aluminium rails. Passive slide constraints replace internal bearing contacts.",
        "54 x 40 mm clear mouth, hard side walls and a 2 mm silicone catch pad. 36 mm clear depth.",
    ], [ACETAL, ACRYLIC, RUBBER])


def build_ball():
    m = Model("acetal_marble", "Marble")
    m.material("Citrus", (.97, .68, .023), .24, 0, 1420, (.25, .19), .25)
    m.finish(["Citrus"], tile_mm=27.)
    m.part("Ball", Manifold.sphere(9, 128), "Citrus")
    mesh = UsdGeom.Mesh.Get(m.geometry, m.root+"/Visuals/Ball")
    normals = np.asarray(mesh.GetPointsAttr().Get())/.009
    mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals.astype("float32")))
    mesh.SetNormalsInterpolation("vertex")
    sphere = UsdGeom.Sphere.Define(m.geometry, m._path("", "Collision", "Ball"))
    sphere.CreateRadiusAttr(.009)
    m._bind(sphere.GetPrim(), "Citrus", True)
    m.export([
        "Precision 18 mm POM marble with a true sphere collider. Density 1.42 g/cc.",
        "Rolling loss approximated by 1.1 per second angular damping. Friction and restitution are estimates.",
        "Low sleep threshold (1e-7 J/kg) to avoid freezing during the initial slow roll on the shallow bed.",
    ], [ACETAL])
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", angularDamping=1.1, sleepThreshold=1e-7)
    stage.GetRootLayer().Save()


def build():
    build_run()
    build_gate()
    build_cup()
    build_ball()


if __name__ == "__main__":
    build()
