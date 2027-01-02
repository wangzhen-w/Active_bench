"""Whole-bean dispenser with a transparent dosing drawer and a spring-return lever."""

from manifold3d import Manifold
from pxr import Gf, UsdLux

from code_assets_gen.lighting import radiance
from .arcade_cabinet import glazing, glow
from .craft import ABS, ESTIMATES, STEEL, disk, front_print, rgb, smooth_turns
from .instrument_parts import MATERIALS, Assembly, front, link, prism
from .model import Model, _physx, box, plate, shaft, union
from .trim import place, screws, surround

FOLDER = "coffee_doser"
FEEDER = (165.1, 0., 112.)
PIVOT = (31., -72., 83.)
LANES = (-10., 0., 10.)


def bean_logo():
    grain = disk(0, 0, .08, 6, .16, 32).scale((1.42, 1., 1.))
    seam = union(plate(x, y, .08, 9, 1.26, 1., .6).rotate((0, 0, tilt))
                 for x, y, tilt in ((-4., -.32, 5), (4., .32, 5)))
    return (grain-seam).rotate((0, 0, -24))


def drawer(m):
    """The lower drawer stays docked in its cradle, directly below the lip of the feed tray."""
    glazing(m, "Clear", (.95, .976, .99), .04, 1180)
    prism(m, "DrawerBase", (-1, 0, 14), (22, 40, 4), "Cream", 2., .4)
    prism(m, "Pane", (-11, 0, 55.5), (2, 36, 79), "Clear")
    for i, sign in enumerate((-1, 1)):
        prism(m, f"Window{i}", (-1, sign*19, 55.5), (22, 2, 79), "Clear")
        prism(m, f"Trim{i}", (-9., sign*21, 55.5), (6, 2, 79), "Alloy")
        # Fixed edge lighting under the two trim strips, facing into the
        # drawer. It stays on independently of the lever and fill level.
        led = UsdLux.RectLight.Define(m.geometry, f"/Housing/WindowLight{i}")
        led.AddTranslateOp().Set(Gf.Vec3d(-.009, sign*.01795, .0555))
        led.AddRotateXOp().Set(-90.*sign)
        led.CreateWidthAttr(.0016)
        led.CreateHeightAttr(.071)
        radiance(led, 10500., 4700)
    m.coating("Opal", (.94, .89, .77), .53)
    glow(m, "Opal", (1., .9, .74), 1.25)
    m.detail("Backing", box(9.96, 0, 55.5, .09, 36, 79), "Opal")
    m.detail("Lines", union(box(-12.055, 0, z, .12, 36, 1.05) for z in (43.5, 51.5)), "Gold")
    m.detail("Band", union(box(-12.06, sign*15.5, 47.5, .13, 4.9, 8) for sign in (-1, 1)), "Gold")
    m.detail("Ticks", union(box(-12.06, 16, z, .13, 3.7, .56) for z in (23.5, 33.5, 61.5, 71.5, 81.5)),
             "Dark")
    m.frame("DrawerFloor", (0, 0, 16))
    m.frame("FillBand", (0, 0, 47.5))


def housing():
    m = Model(FOLDER+"/Housing", "Housing")
    for name in ("Steel", "Alloy", "Rubber"):
        m.material(name, *MATERIALS[name])
    for name, tint in (("Cream", "f1e8ce"), ("Pine", "27665e"), ("Dark", "2a2c2a"), ("Gold", "ffb327")):
        m.material(name, rgb(tint), .39, .04, 1050., (.48, .33))
    m.finish(["Pine", "Dark", "Cream"], tile_mm=52)
    m.finish(["Alloy", "Steel"], tile_mm=41, pattern="brushed")
    m.material("Guide", rgb("554e45"), .45, .0, 1150., (.27, .16), .025)
    sole = plate(85, -19, 1, 295, 129, 2, 16, .4)
    base = plate(85, -19, 7, 300, 134, 10, 18, 1.)
    ballast = plate(114, -14, 7, 202, 90, 5, 7)
    m.part("Sole", sole, "Rubber")
    m.part("Deck", base-ballast, "Dark")
    m.part("Ballast", ballast, "Steel")
    m.collider("Sole", (85, -19, 1), (283, 117, 2), "Rubber")
    m.convex_collider("Deck", base, "Dark")
    m.detail("Trim", surround(300.3, 134.3, 18.15, .24, 1.6).translate((85, -19, 6)), "Alloy")
    body = plate(117.5, 0, 57, 215, 76, 90, 12, 1.2)
    cavity = plate(117.5, 0, 57, 207, 68, 83, 8)
    m.part("Case", body-cavity, "Pine")
    m.convex_collider("Case", body, "Pine")
    drawer(m)
    # The lever pivot is on the user's right. Both parts are connected by a hinge.
    boss = front(disk(0, 0, 0, 12., 26.), 31., -51., 83.)
    m.part("LeverBoss", boss, "Alloy")
    m.convex_collider("LeverBoss", boss, "Alloy")
    screws(m, "Back", [(225, y, z) for y in (-17, 17) for z in (33, 82)], "Steel", "Dark", side="x")

    # A shallow magazine with three guideways. The comb runs in slots between the keepers.
    prism(m, "Shelf", (115, 0, 107), (220, 39, 10), "Guide")
    for i, y in enumerate((-15.5, -5., 5., 15.5)):
        prism(m, f"Rail{i}", (115, y, 116.5), (220, 1, 9), "Guide")
        prism(m, f"Strip{i}", (115, y, 122.), (220, 4.6, 2.), "Guide")
    for i, sign in enumerate((-1, 1)):
        prism(m, f"Chute{i}", (-2.5, sign*19, 113.5), (15, 2, 37), "Cream")
        prism(m, f"Cheek{i}", (107.5, sign*36, 118), (235, 4, 32), "Pine")
    prism(m, "Spout", (-12, 0, 114.5), (4., 76, 39), "Pine")
    prism(m, "Back", (227, 0, 118), (4., 76, 32), "Pine")
    lid = plate(107.5, 0, 137.5, 243, 78, 7, 9, 1.)
    m.part("Cover", lid, "Alloy")
    m.convex_collider("Cover", lid, "Alloy")
    hopper = plate(117, 0, 147, 196, 66, 12, 11, 1.8)
    m.part("Hatch", hopper, "Dark")
    m.convex_collider("Hatch", hopper, "Dark")
    m.detail("HatchLip", surround(193, 63, 10., 1.2).translate((117, 0, 153)), "Pine")
    m.detail("Bean", place(bean_logo(), (-14., 0, 120.), "-x"), "Gold")
    m.detail("Lettering", front_print("BEANS", 7.4, (0, -14., 106.5)).rotate((0, 0, -90)), "Cream")
    m.detail("Grille", union(front(plate(x, 0, 0, 3., 29., .21, 1.35), 0, -38., 45)
                             for x in range(130, 199, 8)), "Dark")
    smooth_turns(m, "Deck", "Case", "Cover", "Hatch", "LeverBoss")
    m.export(["Small whole-bean doser. The measuring drawer is docked and the upper magazine is covered.",
              "The 8 mm gold band spans roughly one bean width. Side guides and a lip constrain the falling beans.",
              "Two fixed LED strips and a frosted backlight illuminate the drawer. Radiance is estimated.",
              "Metal ballast represents the motor. Thin glass optics. The sole uses an inset box for contact.",
              ESTIMATES], [STEEL, ABS])


def lever():
    m = link(FOLDER, "Lever", ("Ivory", "Alloy", "Steel", "Ink", "Amber"), brushed=True)
    boss = front(disk(0, 0, 0, 11.5, 16), 0, 0, 0)
    paddle = plate(-96., 0, 0, 34, 35, 10, 10, 1.6)
    arm = plate(-45, 0, 0, 76., 13, 6, 3, .85)
    m.part("Pivot", boss, "Steel")
    m.part("Stem", arm-boss-paddle, "Alloy")
    m.part("Paddle", paddle, "Ivory")
    m.convex_collider("Pivot", boss, "Steel")
    m.convex_collider("Stem", arm, "Alloy")
    m.convex_collider("Paddle", paddle, "Ivory")
    m.detail("Logo", bean_logo().rotate((0, 0, -90)).translate((-96., 0., 5)), "Ink")
    m.detail("Inset", surround(30., 31., 8., 1.1).translate((-96., 0., 5.)), "Amber")
    screws(m, "Cap", [(0, -8., 0)], "Alloy", "Ink", side="-y", radius=5.)
    m.frame("Press", (-96., 0., 5.))
    smooth_turns(m, "Pivot", "Paddle", "Stem")
    m.export(["Side lever with a spring-return hinge and a bean icon on the thumb pad.", ESTIMATES], [ABS, STEEL])


def feeder():
    m = link(FOLDER, "Comb", ("Ivory", "Steel"), brushed=True)
    prism(m, "Bar", (0, 0., 15.), (8, 32., 6.), "Steel", 1., .4)
    for i, y in enumerate(LANES):
        prism(m, f"Finger{i}", (0., y, 6.25), (6, 4.4, 11.5), "Ivory", .4)
    m.export(["Three fingers on a common motor-driven carriage advance a layer of beans.", ESTIMATES], [STEEL, ABS])


def bean():
    m = Model(FOLDER+"/Bean", "Bean")
    m.material("Roast", rgb("67351e"), .375, .02, 690., (.39, .24), .035)
    m.material("Crease", rgb("24130c"), .63, .0, 690.)
    m.finish(["Roast"], tile_mm=6.)
    shape = Manifold.sphere(1, 26).scale((4.36, 4.10, 4.03))
    crease = shaft(.05, 0, 3.54, .75, 10.).rotate((0, 0, 7))
    m.part("Grain", shape-crease, "Roast")
    m.part("Furrow", (shape ^ crease) ^ box(0, 0, 0, 11, 9, 6.5), "Crease")
    # Falling 90 mm takes the bean about 5 mm in its last 4 ms tick.
    # Predict contact early and cap overlap correction at 1.6 mm/tick so
    # resolving a crowded landing cannot launch a bean through the window.
    m.capsule_collider("Bean", (0., 0., 0.), 4.1, .3, "Roast", contact_offset_mm=1.6)
    smooth_turns(m, "Grain", "Furrow", angle=42)
    m.export(["Round roasted peaberry with a split face. Its rounded capsule approximates the rolling contact.",
              "Size, bulk density and rolling losses are estimates. All beans are independent rigid bodies.",
              ESTIMATES], [])


def build():
    housing()
    lever()
    feeder()
    bean()
    a = Assembly(FOLDER, "CoffeeDoser")
    body = a.body("Housing")
    control = a.body("Lever", PIVOT)
    comb = a.body("Comb", FEEDER)
    a.bearing("Hinge", body, control, "Y", PIVOT, (-11.5, 0.), angular=True,
              stiffness=.95, damping=.032, target=2.6)
    a.bearing("Feed", body, comb, "X", FEEDER, (-151.5, 0.), stiffness=450., damping=5., max_force=.4)
    for row in range(18):
        for lane, y in enumerate(LANES):
            grain = a.body(f"Bean{3*row+lane:02}", (10.8+row*8.64, y, 116.16), "Bean")
            _physx(grain, "RigidBody", sleepThreshold=.00003, angularDamping=2.4,
                   maxDepenetrationVelocity=.4, solverPositionIterationCount=20, solverVelocityIterationCount=4)
    a.save(["Whole-bean metering in three channels. The lever starts a geared feeder with a finite stopping distance.",
            "Only the motor target changes during operation. Gravity and contact deliver the beans."], [ABS])


if __name__ == "__main__":
    build()
