"""An open model cabinet with independently switched miniature downlights."""

from itertools import permutations

from manifold3d import CrossSection, Manifold
from pxr import Gf, UsdLux

from code_assets_gen.lighting import radiance
from .craft import ABS, BEECH, ESTIMATES, STEEL, disk, footpads, front_print, lathe, rgb, smooth_turns
from .instrument_parts import Assembly, front, link, prism
from .model import Model, box, plate, shaft, union
from .trim import ring, screws, surround


def sailboat(m):
    """A painted hull on a pair of feet with two canvas sails."""
    name = "Sailboat"
    hull = Manifold.batch_hull([plate(0, 0, 10, 64, 16, 2, 7),
                                plate(2, 0, 23, 97, 31, 2, 15)])
    stand = union(disk(x, 0, 4.5, 3, 9) for x in (-20, 20))
    m.part("Stand", stand, "Brass", name)
    m.part("Hull", hull, "Marine", name)
    m.part("Deck", plate(2, 0, 25, 97, 31, 2, 15), "Ivory", name)
    m.part("Mast", disk(-7, 0, 67, 1.35, 82), "Brass", name)
    m.part("Boom", shaft(-24.7, 0, 32, 1, 32.69), "Brass", name)
    jib = front(CrossSection([[(0, 0), (43, 0), (0, 62)]]).extrude(1.5), -5, .75, 29)
    main = front(CrossSection([[(-34, 0), (0, 0), (0, 67)]]).extrude(1.5), -9, .75, 33)
    m.part("Jib", jib, "Ochre", name)
    m.part("Mainsail", main, "Ivory", name)
    flag = front(CrossSection([[(-20, 3.5), (0, 0), (0, 7)]]).extrude(1), -8.35, .5, 100.5)
    m.part("Pennant", flag, "Vermilion", name)
    m.detail("Regatta", front_print("24", 8, (-20, -.75, 51)), "Marine", name)
    m.detail("Portlights", union(front(disk(x, 0, .1, 2, .2), 0, -14.6, 21) for x in (-15, 0, 15)),
             "Ivory", name)
    for x in (-20, 20):
        m.collider("Foot"+str(x+20), (x, 0, 4.5), (5, 5, 9), "Brass", name)
    m.convex_collider("Hull", hull + plate(2, 0, 25, 97, 31, 2, 15), "Marine", name)
    m.convex_collider("Jib", jib, "Ochre", name)
    m.convex_collider("Mainsail", main, "Ivory", name)
    m.collider("Mast", (-7, 0, 67), (2.7, 2.7, 82), "Brass", name)


def locomotive(m):
    """A steam tank engine, side-on, on a short brass track."""
    name = "Train"
    track = union(box(0, y, 1, 102, 3, 2) for y in (-15, 15))
    m.part("Rails", track, "Brass", name)
    m.part("Underframe", plate(0, 0, 18, 98, 24, 12, 3, .7), "Vermilion", name)
    wheels, hubs = [], []
    for x in (-30, 0, 30):
        for sign in (-1, 1):
            wheel = front(disk(0, 0, 0, 12.5, 6), x, sign*15, 14.5)
            wheels.append(wheel)
            hubs.append(front(disk(0, 0, 0, 6.8, 1.), x, sign*18.5, 14.5))
            m.convex_collider(f"Wheel{x+30}_{sign+1}", wheel, "Tyre", name)
    m.part("Tyres", union(wheels), "Tyre", name)
    m.part("Hubs", union(hubs), "Brass", name)
    m.detail("Rods", union(front(plate(0, 0, 0, 68, 4.4, 1., 2), 0, sign*19.5, 14.5)
                           for sign in (-1, 1)), "Vermilion", name)
    cab = box(-29, 0, 44, 31, 23, 40)
    window = front(plate(0, 0, 0, 17, 16, 28, 2), -29, 0, 50)
    roof = plate(-29, 0, 66, 38, 32, 4, 3, 1.)
    boiler = shaft(14, 0, 38, 14, 55)
    flue = lathe([(0, 48), (6, 48), (6, 55), (10, 66), (10, 69),
                  (8, 69), (4, 56), (4, 53), (0, 53)]).translate((28, 0, 0))
    m.part("Cab", cab-window, "Pine", name)
    m.part("Roof", roof, "Tyre", name)
    m.part("Boiler", boiler, "Pine", name)
    m.part("Chimney", flue-boiler, "Tyre", name)
    m.part("SmokeBox", shaft(43, 0, 38, 14, 3), "Brass", name)
    m.detail("Bands", union(shaft(x, 0, 38, 14.25, 2.6) - shaft(x, 0, 38, 13.95, 3)
                            for x in (-6, 14)), "Brass", name)
    m.detail("SideNumber", front_print("7", 9, (-29, -11.5, 34)), "Ivory", name)
    m.collider("Track", (0, 0, 1), (102, 32, 2), "Brass", name)
    m.collider("Frame", (0, 0, 18), (98, 24, 12), "Vermilion", name)
    m.convex_collider("Cab", cab+roof, "Pine", name)
    m.convex_collider("Boiler", shaft(15.5, 0, 38, 14, 58), "Pine", name)
    m.convex_collider("Chimney", flue, "Tyre", name)


def biplane(m):
    """A red two-decker on a brass pedestal, turned to show its propeller."""
    name = "Plane"
    body = lathe([(0, -46), (3.2, -46), (7, -14), (10, 8), (10, 29), (8, 31), (0, 31)])
    body = body.rotate((0, 90, 0)).translate((0, 0, 41))
    tail = front(CrossSection([[(-24, 41), (-35, 59), (-43, 59), (-44, 41)]]).extrude(3), 0, 1.5, 0)
    fin = plate(-35, 0, 42, 17, 39, 2, 8)
    wings = union(plate(10, 0, z, 25, 95, 3, 8, .7) for z in (30, 57))
    struts = union(disk(x, y, 43.5, 1.3, 24) for x in (2, 18) for y in (-35, 35))
    spindle = shaft(34, 0, 41, 3, 6)
    prop = plate(0, 0, 0, 51, 6.2, 2.8, 3).rotate((0, 90, 0))
    prop = prop.rotate((31, 0, 0)).translate((35, 0, 41))
    m.part("Fuselage", (body+tail+fin)-wings, "Vermilion", name)
    m.part("Wings", wings, "Ochre", name)
    m.part("Struts", struts, "Tyre", name)
    m.part("Propeller", spindle+prop, "Tyre", name)
    m.part("Pedestal", disk(7, 0, 14.25, 2.25, 28.5), "Brass", name)
    m.detail("Cockpit", Manifold.sphere(5, 28).scale((1.5, 1, .8)).translate((-6, 0, 47)), "Marine", name)
    for i, z in enumerate((30, 57)):
        m.convex_collider(f"Wing{i}", plate(10, 0, z, 25, 95, 3, 8), "Ochre", name)
    m.convex_collider("Fuselage", body, "Vermilion", name)
    m.convex_collider("Tail", tail+fin, "Vermilion", name)
    m.convex_collider("Propeller", spindle+prop, "Tyre", name)
    m.collider("Stand", (7, 0, 14.25), (4.5, 4.5, 28.5), "Brass", name)


def cabinet():
    m = Model("model_showcase", "ModelShowcase")
    m.material("Walnut", rgb("895639"), .45, 0, 700, (.56, .38))
    m.material("Navy", rgb("2a3b45"), .84, 0, 520, (.55, .43))
    m.material("Brass", (.77, .47, .15), .33, .88, 8500, (.38, .27))
    m.material("Tyre", rgb("262729"), .74, 0, 1050, (.90, .72))
    m.material("Rubber", rgb("151713"), .72, 0, 1100, (.93, .71))
    shades = dict(Marine="2068a1", Vermilion="bb3929", Pine="10846f", Ochre="ffb426", Ivory="faf2d1")
    for name, color in shades.items():
        m.material(name, rgb(color), .37, .01, 1060, (.48, .35))
    m.finish(["Walnut"], tile_mm=150, pattern="wood")
    m.finish(["Navy", *shades], tile_mm=29)
    footpads(m, 173, 41)
    prism(m, "Base", (0, 0, 9), (394, 116, 14), "Walnut", 5, 1)
    prism(m, "Crown", (0, 0, 171), (394, 116, 14), "Walnut", 5, 1)
    prism(m, "Back", (0, 55, 90), (388, 6, 148), "Walnut", 1)
    prism(m, "Lining", (0, 51, 90), (388, 2, 148), "Navy")
    for i, x in enumerate((-189, -63, 63, 189)):
        prism(m, f"Upright{i}", (x, -3, 90), (10, 106, 148), "Walnut", 1.5, .5)
    for i, x in enumerate((-126, 0, 126)):
        prism(m, f"Plinth{i}", (x, 0, 21), (110, 95, 10), "Navy", 5, .7)
        m.detail(f"Trim{i}", surround(110.3, 95.3, 5.2, .29, .75).translate((x, 0, 19.5)), "Brass")
        prism(m, f"Strip{i}", (x, -28, 162), (82, 13, 4), "Ivory", 1.6)
        emitter = UsdLux.RectLight.Define(m.geometry, f"/ModelShowcase/Light{i}")
        emitter.AddTranslateOp().Set(Gf.Vec3d(.001*x, -.028, .158))
        emitter.CreateWidthAttr(.078)
        emitter.CreateHeightAttr(.010)
        radiance(emitter, 95000., 3550)
        screws(m, f"Screws{i}", [(x+dx, 58, z) for dx in (-49, 49) for z in (26, 151)],
               "Brass", "Navy", side="y")
    m.detail("Band", surround(394.26, 116.26, 5.14, .27, .68).translate((0, 0, 170)), "Brass")
    sailboat(m)
    locomotive(m)
    biplane(m)
    smooth_turns(m, "Hull", "Deck", "Mast", "Cab", "Tyres", "Hubs", "Boiler", "Chimney",
                 "SmokeBox", "Fuselage", "Wings", "Propeller")
    names = ("Sailboat", "Train", "Plane")
    orders = {str(i): {n: (x, -3, 26, -48 if n == "Plane" else 0)
                       for x, n in zip((-126, 0, 126), order, strict=True)}
              for i, order in enumerate(permutations(names))}
    m.export(["Original tabletop collection. The three scale models are fixed to their stands.",
              "The lamp housings and three separately paired warm-white LED strips move with the case.",
              "Light output, lining and bulk model densities are estimates. Fine fittings use simplified colliders.",
              ESTIMATES], [BEECH, ABS], orders, variant_set="Order")


def remote():
    folder = "lighting_remote"
    m = link(folder, "Case", ("Rubber", "Ink", "Steel", "Ivory"))
    m.finish(["Ink"], tile_mm=31, pattern="powder")
    shell = plate(0, 0, 10, 146, 51, 16, 16, 2)
    pad = plate(0, 0, 1, 141, 46, 2, 14, .4)
    weight = plate(0, 0, 4.5, 98, 34, 3, 8)
    keys = (-43, 0, 43)
    openings = union(disk(x, 0, 15, 15.6, 14) for x in keys)
    m.part("Pad", pad, "Rubber")
    m.part("Battery", weight, "Steel")
    m.part("Housing", shell-weight-openings, "Ink")
    m.convex_collider("Housing", shell, "Ink")
    m.convex_collider("Pad", pad, "Rubber")
    m.detail("Seam", surround(146.28, 51.28, 16.14, .26, .67).translate((0, 0, 7.5)), "Rubber")
    m.detail("Trim", union(ring(16.8, .82, .16).translate((x, 0, 18)) for x in keys), "Steel")
    smooth_turns(m, "Housing", "Pad")
    m.export(["Wireless lamp handset. Metal insert represents battery ballast and backing plate.",
              "The plunger wells are inside the outer housing collider below the depressed keys.",
              ESTIMATES], [STEEL, ABS])
    m = link(folder, "Key", ("Ivory", "Ink"))
    key = lathe([(0, -4), (15, -4), (15, 2.6), (14.6, 3.6), (13.55, 4), (0, 4)])
    icon = (ring(7.1, 1.65, .12) - box(0, 6, 0, 5.6, 7, 1)) + plate(0, 5.9, .06, 1.8, 7, .12, .8)
    m.part("Plunger", key, "Ivory")
    m.detail("Power", icon.rotate((0, 0, -90)).translate((0, 0, 4)), "Ink")
    m.convex_collider("Plunger", key, "Ivory")
    smooth_turns(m, "Plunger")
    m.export(["Spring-return 30 mm lighting control with a printed power symbol.", ESTIMATES], [ABS])
    assy = Assembly(folder, "LightingRemote")
    base = assy.body("Case")
    for i, x in enumerate(keys):
        location = (x, 0, 18.5)
        key = assy.body(f"Key{i}", location, "Key")
        assy.bearing(f"Slide{i}", base, key, "Z", location, (-3.2, 0),
                     stiffness=675., damping=2.8, target=.25)
    assy.save(["Three identical self-returning keys, independently paired by radio."], [ABS])


def build():
    cabinet()
    remote()


if __name__ == "__main__":
    build()
