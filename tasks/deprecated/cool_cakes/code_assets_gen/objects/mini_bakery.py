"""Two small loaf tins, a baking sheet, a cooling rack and a pair of cake testers."""

import numpy as np
from manifold3d import Manifold

from .craft import (BEECH, ESTIMATES, STEEL, disk, footpads, lathe, rgb, rubber, smooth_turns)
from .model import Model, box, plate, union
from .trim import surround


TESTING = "https://www.kingarthurbaking.com/recipes/rosemary-asiago-olive-bread-recipe"
COOLING = "https://www.kingarthurbaking.com/recipes/cornbread-recipe"


def mini_cake():
    m = Model("mini_loaf", "Loaf")
    m.material("Pan", rgb("555963"), .42, .56, 2700., (.52, .38))
    m.material("Edge", rgb("b3b8c1"), .32, .79, 2700., (.46, .33))
    m.material("Sponge", rgb("bd6d2d"), .73, 0., 455., (.13, .08), .02, spring=(7.5, .34))
    m.material("Gold", rgb("d98a35"), .72, 0., 420.)
    m.material("Split", rgb("f7c971"), .81, 0., 390.)
    m.material("Toast", rgb("a75229"), .68, 0., 435.)
    m.finish(["Pan"], tile_mm=45, pattern="powder")
    m.finish(["Edge"], tile_mm=26, pattern="brushed")
    # Use the porous height field for an open crumb. The edge of the pan
    # and the hard base are separate from the compliant centre.
    m.finish(["Sponge", "Gold", "Split", "Toast"], tile_mm=65, pattern="cork")
    pan = plate(0, 0, 20, 94, 58, 40, 8, .65)
    well = plate(0, 0, 22, 91.6, 55.6, 41.2, 6.8, .42)
    m.part("Pan", pan-well, "Pan")
    m.collider("Base", (0, 0, .7), (89, 54, 1.4), "Pan")
    m.part("Roll", surround(97., 61., 9.5, 2.7, 2.4).translate((0, 0, 40)), "Edge")
    for i, sign in enumerate((-1., 1.)):
        m.collider(f"Side{i}", (0, sign*28.4, 20.7), (83, 1.2, 38.6), "Pan")
        m.collider(f"End{i}", (sign*46.4, 0., 20.7), (1.2, 47, 38.6), "Pan")
        m.collider(f"Lip{i}", (0, sign*29.15, 41.2), (86, 2.7, 2.4), "Edge")
        m.collider(f"Rim{i}", (sign*47.15, 0., 41.2), (2.7, 50, 2.4), "Edge")

    # Turn a low, split crown out of a rounded loaf. Its surface detail is
    # independent of the thermal state below the crust.
    inside = plate(0, 0, 19.8, 91.3, 55.3, 36.8, 7., .44)
    m.part("Cake", inside, "Sponge")
    crown = Manifold.batch_hull([
        plate(0, 0, z, w, d, .25, r)
        for w, d, z, r in ((91.3, 55.3, 38.325, 7.), (91., 55., 41., 7.5),
                           (87., 51., 45., 10.), (78., 44., 48., 13.),
                           (62., 34., 50., 14.), (42., 18., 51., 8.))])
    # A meandering ridge along the steam split, edged by lightly toasted crumb.
    rng = np.random.default_rng(233)
    crests = []
    for x in np.linspace(-29., 28., 15):
        y = 1.8*np.sin(x/6.) + rng.normal(0, .55)
        z = 50.4 - (x/19.)**2 + rng.uniform(-.3, .5)
        scale = (4.8, rng.uniform(2.2, 4.2), rng.uniform(2.6, 3.8))
        crests.append(Manifold.sphere(1., 16).scale(scale).translate((x, y, z)))
    split = union(crests)
    m.part("Crust", (crown-split).simplify(.012), "Gold")
    m.part("Crack", split.simplify(.012), "Split")
    toast = []
    for y in (-12., 12.):
        for x in np.linspace(-28., 29., 8):
            centre = (x+rng.uniform(-1.7, 1.7), y+rng.uniform(-3.2, 3.2), 50.35-(x/34.)**2)
            toast.append(Manifold.sphere(1., 12).scale((1.9, 1., .82)).translate(centre))
    m.detail("ToastedFlecks", union(toast), "Toast")
    m.collider("Sponge", (0., 0., 26.2), (89., 54., 49.6), "Sponge", contact_offset_mm=.32)
    m.frame("Centre", (0., 0., 51.))
    smooth_turns(m, "Pan", "Crust", "Crack")
    m.export([
        "Individual cake baked directly in a 94 by 58 mm aluminium tin. The pan and baked shell move together.",
        "A compliant volume represents penetration of the crumb by a narrow tester. The pan remains rigid.",
        "A moist centre can coat a tester. Crumb recoil, cooking during the test and the tiny loss of mass are omitted.",
        ESTIMATES,
    ], [TESTING, COOLING])


def cake_tester():
    m = Model("cake_probe", "Tester")
    m.material("Shaft", rgb("2b2c30"), .34, .71, 7600., (.16, .11))
    m.material("Handle", rgb("b8703f"), .58, .02, 690., (.77, .61))
    m.material("Ferrule", rgb("b2b3bb"), .34, .88, 7690., (.4, .28))
    m.finish(["Shaft", "Ferrule"], tile_mm=27, pattern="brushed")
    m.finish(["Handle"], tile_mm=42, pattern="wood")
    m.coating("Batter", rgb("ffdc89"), .27)
    point = lathe([(0., 0.), (.55, .22), (1., .75), (1.8, 3.8), (1.8, 61.), (0., 61.)])
    m.part("Probe", point, "Shaft")
    m.capsule_collider("Probe", (0, 0, 30.5), 1.8, 57.4, "Shaft", axis="Z", contact_offset_mm=.37)
    collar = lathe([(0, 61.), (5.4, 61.), (7.9, 61.7), (7.9, 68.), (0, 68.)])
    m.part("Collar", collar, "Ferrule")
    m.convex_collider("Collar", collar, "Ferrule")
    handle = plate(0, 0, 92., 18., 18., 48., 5., .92)
    m.part("Grip", handle, "Handle")
    m.convex_collider("Grip", handle, "Handle")
    m.detail("Inlay", surround(18.2, 18.2, 5.1, .18, 1.4).translate((0, 0, 110)), "Ferrule")
    smooth_turns(m, "Probe", "Grip", "Collar")
    m.export([
        "Slender 3.6 mm dark steel probe and square beech grip. A capsule rounds the point for contact.",
        "Transferred batter is a coating, with the bulk properties of the clean tool retained.",
        ESTIMATES,
    ], [TESTING, BEECH, STEEL])


def block():
    m = Model("probe_block", "Block")
    m.material("Beech", rgb("cb945b"), .56, 0., 710., (.46, .32))
    m.material("Inlay", rgb("694530"), .53, 0., 700., (.45, .31))
    rubber(m)
    m.finish(["Beech", "Inlay"], tile_mm=65, pattern="wood")
    m.finish(["Rubber"], tile_mm=43)
    footpads(m, 93., 14., (23., 12., 3.))
    m.part("Deck", plate(0, 0, 7.5, 228., 52., 9., 8., .7), "Beech")
    m.collider("Deck", (0., 0., 7.5), (222., 48., 9.), "Beech")
    for i, x in enumerate((-70., 70.)):
        tube = plate(x, 0, 44., 36., 36., 64., 6., 1.1) - box(x, 0, 44., 11.4, 11.4, 66.)
        m.part(f"Socket{i}", tube, "Beech")
        m.part(f"Ring{i}", surround(36., 36., 6., 7.35, 11.).translate((x, 0., 76)), "Inlay")
        m.frame(f"Rest{i}", (x, 0., 15.))
        for j, sign in enumerate((-1., 1.)):
            m.collider(f"Wall{i}X{j}", (x+sign*11.85, 0, 44), (12.3, 30., 64.), "Beech")
            m.collider(f"Wall{i}Y{j}", (x, sign*11.85, 44), (11.4, 12.3, 64.), "Beech")
            m.collider(f"Seat{i}X{j}", (x+sign*14.33, 0, 81.5), (7.34, 30., 11.), "Inlay")
            m.collider(f"Seat{i}Y{j}", (x, sign*14.33, 81.5), (22., 7.34, 11.), "Inlay")
    m.export([
        "Two open sleeves with a shoulder for the ferrule and clearance for material on the point.",
        ESTIMATES,
    ], [BEECH])


def sheet():
    m = Model("baking_sheet", "Tray")
    m.material("Alloy", rgb("b9baba"), .39, .91, 2700., (.44, .35))
    m.material("Blue", rgb("277785"), .59, .01, 1150., (.81, .62))
    rubber(m)
    m.finish(["Alloy"], tile_mm=93, pattern="brushed")
    m.finish(["Blue", "Rubber"], tile_mm=61)
    footpads(m, 118., 56., (28., 12., 3.))
    body = plate(0., 0., 10., 284., 146., 14., 12., 1.) - plate(0., 0., 12., 280., 142., 14., 10.)
    m.part("Pan", body, "Alloy")
    m.collider("Base", (0., 0., 4.), (279., 141., 2.), "Alloy")
    m.part("Roll", surround(287., 149., 13.5, 3.5, 3.).translate((0., 0., 17.)), "Alloy")
    for i, sign in enumerate((-1., 1.)):
        m.collider(f"End{i}", (sign*141.5, 0., 12.), (3., 133., 16.), "Alloy")
        m.collider(f"Side{i}", (0., sign*72.25, 12.), (261., 3., 16.), "Alloy")
        grip = plate(sign*151, 0., 15., 15., 75., 11., 5., 1.2)
        m.part(f"Handle{i}", grip, "Blue")
        m.convex_collider(f"Handle{i}", grip, "Blue")
        m.detail(f"Ridges{i}", union(box(sign*151., y, 20.47, 10., 1.35, .63)
                                     for y in range(-28, 29, 4)), "Blue")
    m.frame("Surface", (0, 0, 5.))
    m.export(["Small rimmed oven tray resting on insulating pads. The central deck is two millimetres thick.",
              ESTIMATES], [COOLING])


def rack():
    m = Model("wire_cooling_rack", "Rack")
    m.material("Chrome", rgb("b2b5be"), .28, .85, 7850., (.43, .27))
    rubber(m)
    m.finish(["Chrome"], tile_mm=73, pattern="brushed")
    m.finish(["Rubber"], tile_mm=42)
    footpads(m, 126., 48., (17., 14., 5.))
    # The outer rails and short parallel bars are separate round contacts.
    for i, s in enumerate((-1., 1.)):
        for j, t in enumerate((-1., 1.)):
            leg = disk(s*126, t*48, 14.5, 3., 19.)
            m.part(f"Leg{i}{j}", leg, "Chrome")
            m.convex_collider(f"Leg{i}{j}", leg, "Chrome")
        rail = disk(0, 0, 0, 2.8, 282.).rotate((0, 90, 0)).translate((0, s*48., 26.8))
        m.part(f"Rail{i}", rail, "Chrome")
        m.capsule_collider(f"Rail{i}", (0, s*48., 26.8), 2.8, 277., "Chrome", axis="X")
    bars = []
    for i, x in enumerate(range(-135, 136, 15)):
        bars.append(disk(0, 0, 0, 1.9, 126., 20).rotate((90, 0, 0)).translate((x, 0., 31.5)))
        m.capsule_collider(f"Bar{i}", (x, 0., 31.5), 1.9, 122.2, "Chrome", axis="Y")
    m.part("Bars", union(bars), "Chrome")
    for i, x in enumerate((-70., 70.)):
        m.frame(f"Rest{i}", (x, 0., 33.4))
    m.export([
        "Stainless cooling rack. Parallel bars spaced 15 mm apart carry the pans on a real open grid.",
        ESTIMATES,
    ], [STEEL, COOLING])


def build():
    mini_cake()
    cake_tester()
    block()
    sheet()
    rack()


if __name__ == "__main__":
    build()
