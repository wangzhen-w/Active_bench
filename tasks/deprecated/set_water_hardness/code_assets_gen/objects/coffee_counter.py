"""A small coffee machine in its water setup menu and the kit supplied with it."""

from pxr import Sdf, UsdGeom, UsdShade

from .craft import (ABS, ESTIMATES, STEEL, annular_contacts, disk, footpads, lathe,
                    rgb, rubber, smooth_turns, text_solid)
from .instrument_parts import Assembly, link
from .model import Model, box, face, plate, union
from .trim import place


# These manuals document the four red squares and menu workflow. The body,
# controls, stand and all graphics are original, with no manufacturer branding.
STRIP_GUIDE = "https://www.documents.philips.com/assets/20210424/d73df920bad14b588fa6ad1401292a4c.pdf#page=16"
MENU_GUIDE = "https://www.documents.philips.com/assets/20210513/07c72f25de6e46b0901fad2700aa19ea.pdf#page=17"


def top(text, height, xyz):
    return text_solid(text, height, .08).rotate((0, 0, -90)).translate(xyz)


def panel():
    m = link("espresso_machine", "Case", ("Steel", "Ink", "Rubber"), brushed=True)
    m.coating("Ivory", rgb("fcf5df"), .54)
    # Bulk densities integrate the pump, heater, tank, electronics and air.
    m.material("Pine", rgb("235456"), .34, .24, 461., (.48, .37))
    m.material("Black", rgb("292d2a"), .46, .03, 390., (.45, .29))
    m.material("Window", rgb("18252f"), .30, .09, 1250.)
    m.finish(["Pine", "Black"], tile_mm=72, pattern="powder")
    m.finish(["Ink", "Rubber"], tile_mm=37)
    footpads(m, 105, 75, (25, 25, 5))

    # The shelf is open at the front. Leave real space for a demitasse.
    base = plate(0, 0, 14, 252, 192, 18, 21, 1.6)
    m.part("Plinth", base, "Ink")
    m.convex_collider("Plinth", base, "Ink")
    tray = plate(-74.5, 0, 26, 101, 184, 6, 18, 1)
    cutouts = union(plate(x, y, 26, 4.2, 66, 8, 2.) for x in range(-111, -30, 10) for y in (-37, 37))
    m.part("Grate", tray-cutouts, "Steel")
    m.convex_collider("Grate", tray, "Steel")
    tower = plate(52, 0, 79, 148, 192, 112, 19, 1.3)
    back = face(-22, 0, 80, 4, 158, 107, 9)
    m.part("Tower", tower-back, "Pine")
    m.part("SplashGuard", back-tray, "Black")
    m.convex_collider("Tower", tower, "Pine")
    m.collider("Guard", (-23, 0, 81), (2, 156, 103), "Black")
    for i, side in enumerate((-1, 1)):
        # Raised ribs, moulded service panel and a rear inlet.
        ribs = union(box(58, side*96, z, 73., .35, 1.3) for z in range(44, 75, 4))
        m.detail(f"Vents{i}", ribs, "Ink")
        m.detail(f"Trim{i}", box(7, side*96, 79, .85, .4, 107), "Ink")
    m.detail("Inlet", face(126, 0, 48, 1., 37, 18, 3), "Ink")
    m.detail("Pins", union(box(126.6, y, 48, .3, 2., 6.) for y in (-7, 7)), "Steel")

    # Twin spouts and the group head project down from the control fascia.
    head = plate(-75, 0, 127, 64, 78, 16, 17, 2.)
    m.part("Group", head, "Black")
    m.convex_collider("Group", head, "Black")
    for i, y in enumerate((-15, 15)):
        nozzle = lathe([(5, 107), (7, 107), (7.8, 108.5), (7.8, 115),
                        (10., 116), (10., 119), (5., 119)]).translate((-76, y, 0))
        m.part(f"Nozzle{i}", nozzle, "Steel")
        m.convex_collider(f"Nozzle{i}", nozzle, "Steel")

    gasket = plate(0, 0, 136., 248, 190, 2, 19)
    m.part("Gasket", gasket, "Black")
    m.collider("Gasket", (0., 0., 136.), (244., 184., 2.), "Black")
    trim = plate(-1, 0, 139., 254, 193, 4, 21, .75)
    core = plate(-1, 0, 139., 248, 187, 4., 19)
    m.part("Trim", trim-core, "Steel")
    m.part("Partition", core, "Black")
    m.convex_collider("Trim", trim, "Steel")
    cap = plate(-1, 0, 167., 254, 192, 52, 21., 3.)
    screen = plate(-20, 0, 192, 62, 166, 2, 6, .4)
    # Clearance around the two guided keys. Each key has its own spring.
    sockets = union(disk(-84, y, 193, 17.8, 20) for y in (-50, 50))
    m.part("Cowl", cap-sockets-screen, "Pine")
    m.convex_collider("Cowl", cap, "Pine")
    m.part("Screen", screen, "Window")
    m.detail("Wordmark", place(text_solid("ESPRESSO", 8, .1), (-128., 0., 166.), "-x"), "Ivory")
    for i, y in enumerate((-50, 50)):
        ring = disk(-84, y, 193.22, 19, .44) - disk(-84, y, 193.22, 17.8, 1.)
        m.detail(f"Bezel{i}", ring, "Steel")
    hopper = plate(68, 0, 194, 93, 158, 2, 16)
    lid = plate(68, 0, 197, 93, 158, 4, 16, .7)
    m.part("Seal", hopper, "Rubber")
    m.part("Hopper", lid, "Black")
    m.convex_collider("Hopper", hopper+lid, "Black")
    handle = plate(68., 0, 202, 12, 78, 6, 4, .75)
    m.part("LidGrip", handle, "Black")
    m.convex_collider("LidGrip", handle, "Black")
    m.detail("Caption", top("WATER HARDNESS", 8., (-3., 0., 193.03)), "Ivory")
    for i in range(4):
        y = 54.-36.*i
        m.detail(f"Digit{i}", top(str(i+1), 12., (-21., y, 193.03)), "Ivory")
        lamp = f"Bar{i}"
        m.coating(lamp, rgb("485662"), .4)
        m.detail(lamp, plate(-38, y, 193.12, 8, 27, .20, 2), lamp)
    m.coating("Status", rgb("203e3d"), .48)
    m.detail("Saved", top("SAVED", 6.7, (-84., 0, 193.06)), "Status")
    smooth_turns(m, "Cowl", "Tower", "Trim", "Plinth", "Hopper", "Nozzle0", "Nozzle1")
    m.export([
        "Compact countertop coffee maker ready for initial setup. External power is outside the model.",
        "The heater compartment, idle control electronics and empty hopper are lumped volumes.",
        "The shelf is open. Grate slots, nozzles and key recesses are simplified in the hulls.",
        ESTIMATES,
    ], [ABS, STEEL, MENU_GUIDE])


def machine():
    panel()
    for name, text in (("Plus", "+"), ("Accept", "OK")):
        m = link("espresso_machine", name, ("Ivory", "Ink"))
        key = disk(0, 0, 0, 17., 10)
        mark = top(text, 9. if name == "Accept" else 15., (0., 0., 4.92))
        m.part("Key", key-mark, "Ivory")
        m.part("Legend", mark, "Ink")
        m.convex_collider("Key", key, "Ivory")
        smooth_turns(m, "Key")
        m.export(["34 mm moulded actuator with an inset symbol.", ESTIMATES], [ABS])
    coffee = Assembly("espresso_machine", "CoffeeMaker")
    case = coffee.body("Case")
    for name, y in (("Plus", 50.), ("Accept", -50.)):
        pivot = (-84., y, 194.)
        key = coffee.body(name, pivot)
        coffee.bearing(name+"Guide", case, key, "Z", pivot, (-3., 0.), stiffness=840., damping=3., target=.25)
    coffee.save(["Spring loaded keys for cycling through the four values and confirming the setting."],
                [MENU_GUIDE])


def cup():
    m = Model("water_tumbler", "Tumbler")
    m.material("Ceramic", rgb("e7e7dc"), .22, 0., 2330., (.56, .38))
    m.material("Blue", rgb("265978"), .21, 0., 2330.)
    m.material("Water", (.64, .87, .95), .033, 0., 998.)
    m.finish(["Ceramic", "Blue"], tile_mm=66, pattern="powder")
    m.gloss(["Ceramic", "Blue"], roughness=.082)
    # A thin dielectric free surface keeps the white ceramic visible.
    # The full liquid volume is retained for inertia only.
    surface = UsdShade.Shader.Get(m.looks, "/Looks/Water/Surface")
    surface.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(.26)
    surface.CreateInput("ior", Sdf.ValueTypeNames.Float).Set(1.333)
    m.gloss(["Water"], roughness=.044, ior=1.333)
    porcelain = lathe([(32., 0), (37., 0), (38., 1.), (38., 3.), (42., 4.), (44., 8.),
                       (44., 83.), (43.4, 84.5), (42., 85), (40., 84.6), (39.5, 83.),
                       (39.5, 12.), (38., 10.), (0., 10.), (0., 4.), (31., 4.), (31., 1.)])
    m.part("Bowl", porcelain, "Ceramic")
    for i, (z, h) in enumerate(((72., .8), (78., 3.6))):
        m.detail(f"Stripe{i}", lathe([(43.95, z), (44.1, z), (44.1, z+h), (43.95, z+h)]), "Blue")
    m.convex_collider("Foot", disk(0, 0, 5, 37, 10), "Ceramic")
    annular_contacts(m, "Wall", 39.5, 44., 7., 84.7, "Ceramic", n=24)
    m.part("Charge", lathe([(0., 10.03), (37.97, 10.03), (39.45, 12.), (39.45, 70.8),
                            (39., 70.25), (38., 70.), (0., 70.)]), "Water")
    UsdGeom.Imageable(m.geometry.GetPrimAtPath(m.root+"/Visuals/Charge")).MakeInvisible()
    m.detail("Meniscus", lathe([(0., 69.95), (39.46, 69.95), (39.46, 70.83),
                                (39., 70.25), (38., 70.), (0., 70.)]), "Water")
    m.frame("Level", (0, 0, 70))
    smooth_turns(m, "Bowl", "Charge")
    m.export([
        "White glazed tumbler with a 79 mm bore, filled to 70 mm above the foot.",
        "Quasi-static water surface. The tester displaces about two millilitres with negligible level change.",
        "Optics use a translucent free surface with a meniscus, without bulk refraction or caustics.",
        ESTIMATES,
    ], [STRIP_GUIDE])


def tester():
    m = Model("hardness_tester", "Tester")
    m.material("Backing", rgb("fffbed"), .62, 0., 1230., (.45, .37))
    m.material("Orange", rgb("ef9736"), .54, .02, 860., (.81, .63))
    m.finish(["Backing", "Orange"], tile_mm=41)
    # A disposable indicator sticks to a stiff blade. The gripped tab stays dry.
    blade = box(0, 0, 31., 1.8, 18, 62)
    m.part("Blade", blade, "Backing")
    m.collider("Blade", (0, 0, 31.), (2.35, 18., 62.), "Backing")
    for i in range(4):
        z = 8+12*i
        name = f"Pad{i}"
        m.material(name, rgb("329b60"), .86, 0., 540.)
        m.part(name, box(-1.14, 0, z, .48, 10., 10.), name)
        m.frame(f"Patch{i}", (-1.38, 0., z))
    grip = plate(0, 0, 91., 14., 18., 58., 3., .8)
    m.part("Grip", grip, "Orange")
    m.convex_collider("Grip", grip, "Orange")
    for i, sign in enumerate((-1, 1)):
        ribs = union(box(sign*7, 0., z, .45, 10., .48) for z in range(81, 112, 3))
        m.detail(f"Ribs{i}", ribs, "Orange")
    m.detail("Arrow", place(text_solid("▼", 4., .11), (-7., 0., 71.), "-x"), "Backing")
    m.export([
        "A single-use reagent strip on a rigid backing with a moulded tab.",
        "Each wetted patch develops independently. Elapsed time for colour development is compressed.",
        ESTIMATES,
    ], [STRIP_GUIDE, ABS])


def holder():
    m = Model("test_strip_holder", "Holder")
    m.material("Cream", rgb("ece5cf"), .43, 0., 1080., (.49, .36))
    m.material("Teal", rgb("25494c"), .39, 0., 1120., (.46, .29))
    rubber(m)
    m.finish(["Cream", "Teal", "Rubber"], tile_mm=46)
    footpads(m, 31, 39, (16, 13, 2))
    m.part("Base", plate(0, 0, 5., 87., 104., 6., 7., .9), "Teal")
    m.collider("Base", (0, 0, 5.), (84., 100., 6.), "Teal")
    m.part("Deck", plate(0, 0, 10., 86., 103., 4., 7., .7), "Cream")
    m.collider("Deck", (0, 0, 10.), (84., 100., 4.), "Cream")
    x = 28.
    tube = plate(x, 0., 43., 19., 36., 62., 4., .8) - box(x, 0., 43., 5.8, 22., 63.)
    m.part("Socket", tube, "Cream")
    for i, sign in enumerate((-1., 1.)):
        m.collider(f"Side{i}", (x+sign*6.2, 0., 43.), (6.6, 32., 62.), "Cream")
        m.collider(f"Stop{i}", (x, sign*14.5, 43.), (6., 7., 62.), "Cream")
    m.frame("Slot", (x, 0., 12.))
    m.coating("Red", rgb("d9233e"), .64)
    m.coating("Green", rgb("329b60"), .64)
    for i in range(4):
        y = 33.-22.*i
        m.detail(f"Level{i}", top(str(i+1), 6.5, (-35., y, 12.)), "Teal")
        for j in range(4):
            m.detail(f"Cell{i}{j}", box(-24.+9*j, y, 12.06, 7.25, 7.25, .12),
                     "Red" if j <= i else "Green")
    m.detail("Heading", top("HARDNESS", 4.5, (12., 0., 12.)), "Teal")
    m.export(["Printed comparison card built into the slotted drip stand.", ESTIMATES], [STRIP_GUIDE, ABS])


def build():
    machine()
    cup()
    tester()
    holder()


if __name__ == "__main__":
    build()
