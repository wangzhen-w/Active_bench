"""Small soup pans, a draining stand, a kitchen magnet and a single-zone induction hob."""

from math import cos, radians, sin, sqrt

from manifold3d import Manifold
import numpy as np
from pxr import Gf, Sdf

from .craft import ABS, ALUMINIUM, ESTIMATES, STEEL, disk, footpads, lathe, metal, rgb, rubber, smooth_turns, text_solid
from .model import Model, box, plate, union
from .trim import ring, surround

PAN = "https://www.korkmazmalaysia.com/products/korkmaz-minika-stainless-steel-pot-induction-compatible-made-in-turkey"
LAYER = "https://parasexim.com/wp-content/uploads/2025/03/stainless-steel-brochure.pdf"
INDUCTION = "https://media3.bosch-home.com/Documents/9001498976_B.pdf#page=10"
MAGNET = "https://www.unimagnet.com/ferrite-disc-magnet-18-mm-h-3-mm-strength-340-g_z474/"
SOUVENIR = "https://www.hollandwinkel.nl/en/souvenirs/magnets-and-openers/magnet-polystone-3d-cheese-board-holland.html"


def pan():
    m = Model("mini_casserole", "Casserole")
    metal(m)
    m.material("SeaGlass", rgb("168c87"), .25, 0., 7850, (.48, .36))
    m.material("Grip", rgb("2c383b"), .56, 0., 1120, (.98, .79))
    m.material("Satin", rgb("bcc3c4"), .34, .89, 7800, (.40, .32))
    m.material("Bowl", rgb("bfc1bf"), .46, .77, 7900, (.38, .28))
    m.finish(["Steel", "Satin", "Bowl"], tile_mm=68, pattern="brushed")
    m.finish(["SeaGlass"], tile_mm=68, pattern="glaze")
    m.finish(["Grip"], tile_mm=50)
    m.gloss(["SeaGlass"], roughness=.14)
    # Stainless cap, aluminium diffuser and the spun liner. Only the cap alloy changes.
    m.part("Cap", lathe([(0, 0), (58, 0), (59.5, .6), (59.5, 2.3), (58.9, 2.3),
                         (58.9, .8), (58, .6), (0, .6)], 96), "Satin")
    m.part("Core", lathe([(0, .6), (58, .6), (58.9, .8), (58.9, 2.3), (0, 2.3)], 96), "Aluminium")
    m.part("Liner", lathe([(0, 2.3), (59.5, 2.3), (62.5, 3.5), (64, 5.5), (64.55, 8),
                           (64.55, 60), (64, 60), (64, 8), (63.5, 5.8), (62, 4), (59.3, 2.9),
                           (0, 2.9)], 96), "Bowl")
    m.part("Jacket", lathe([(64.55, 8), (65, 8), (65, 60), (64.55, 60)], 96), "SeaGlass")
    lip = [(66+2*cos(radians(a)), 60+2*sin(radians(a))) for a in range(0, 181, 15)]
    m.part("Lip", lathe([*lip, (65, 60), (66.5, 59.25), (68, 59.25)], 96), "Steel")
    smooth_turns(m, "Cap", "Liner", "Jacket", "Lip")
    # The bowl stays open. Sectors overlap only at their common radial planes.
    # Use the flat footprint. A bevel in the same thin hull can replace the level
    # underside with a cone during convex reduction, making a seated pan rock.
    m.convex_collider("Base", disk(0, 0, 1.45, 58, 2.9, 32), "Satin", cook_scale=5)
    for i in range(24):
        arc = np.radians([15*i, 15*i+7.5, 15*i+15])
        profile = [(58, 2.3), (62, 3.2), (64.9, 7.7), (65, 9), (64, 9)]
        heel = [[r*cos(a), r*sin(a), z] for a in arc for r, z in profile]
        m.convex_collider(f"Heel{i}", Manifold.hull_points(heel), "Steel", cook_scale=6)
        wall = [[r*cos(a), r*sin(a), z] for a in arc for r in (64, 65) for z in (8, 60)]
        m.convex_collider(f"Side{i}", Manifold.hull_points(wall), "SeaGlass", cook_scale=6)
        bead = [[r*cos(a), r*sin(a), z] for a in arc for r in (64, 68) for z in (59.4, 61.7)]
        m.convex_collider(f"Rim{i}", Manifold.hull_points(bead), "Steel", cook_scale=5)
    for side, sign in (("Left", 1), ("Right", -1)):
        # The grips have a faceted octagonal section and a broad central flat.
        centre = (0, sign*100, 43)
        radius = 14/cos(radians(22.5))
        profile = [(0, -21.5), (11.4, -21.5), (14.6, -19.3), (radius, -17), (radius, 17),
                   (14.6, 19.3), (13.2, 20.8), (11.4, 21.5), (0, 21.5)]
        grip = lathe(profile, 8).rotate((0, 0, 22.5)).rotate((-90*sign, 0, 0)).translate(centre)
        m.part(side+"Handle", grip, "Grip")
        m.convex_collider(side+"Handle", grip, "Grip", cook_scale=3)
        trim = ring(9., 1.2, .24).rotate((-90*sign, 0, 0)).translate((0, sign*121.5, 43))
        m.detail(side+"EndRing", trim, "Satin")
        neck = plate(0, 0, 43, 22, 16.5, 12, 2, 1).translate((0, sign*70.25, 0))
        neck -= disk(0, 0, 43, 65, 16, 96)
        m.part(side+"Tang", neck, "Steel")
        m.collider(side+"Tang", (0, sign*71.5, 43), (21, 14, 11), "Steel")
        for j in (-1, 1):
            cap = disk(0, 0, 0, 3.1, 1.35, 24).rotate((90, 0, 0)).translate((j*6, sign*63.05, 43))
            m.detail(side+("A" if j < 0 else "B")+"Rivet", cap, "Steel")
        m.frame(side+"Grip", centre)
    m.frame("Foot", (0, 0, 0))
    m.export([ESTIMATES, "Original 13 cm casserole, interpolating the Minika 12 and 14 cm sizes.",
              "Liner, heat diffuser and 0.6 mm cap follow representative sandwich construction. "
              "Ferritic and austenitic cap variants have the same effective density and optical finish. "
              "Bowl sectors retain the cavity. Contact approximates the rolled rim and omits the rivet relief."],
             [PAN, LAYER, INDUCTION, STEEL, ALUMINIUM])


def drainer():
    m = Model("pan_drainer", "Drainer")
    metal(m)
    rubber(m)
    m.material("Enamel", rgb("f3e7d0"), .33, 0., 1030, (.5, .41))
    m.material("Mat", rgb("d3c4a9"), .68, 0., 1090, (.66, .49), .02)
    m.finish(["Enamel", "Mat", "Rubber"], tile_mm=88)
    m.finish(["Steel"], tile_mm=75, pattern="brushed")
    footpads(m, 96, 49, (24, 17, 7))
    base = plate(0, 0, 12, 232, 126, 10, 12, 1.4)
    m.part("Basin", base, "Enamel")
    m.convex_collider("Basin", base, "Enamel")
    mat = plate(0, 0, 18, 222, 116, 2, 8, .36)
    m.part("Liner", mat, "Mat")
    m.collider("Liner", (0, 0, 18), (222, 116, 2), "Mat")
    rim = plate(0, 0, 20, 232, 126, 6, 12) - plate(0, 0, 20, 223, 117, 9, 8)
    m.part("Edge", rim, "Enamel")
    for i, s in enumerate((-1, 1)):
        m.collider(f"End{i}", (113.75*s, 0, 20), (4.5, 106, 6), "Enamel")
        m.collider(f"Edge{i}", (0, 60.75*s, 20), (212, 4.5, 6), "Enamel")

    # All stand dimensions derive from the bottom plane of a pot resting at 40 degrees.
    angle = 40
    def here(x, y, z):
        a = radians(angle)
        return (x*cos(a)+z*sin(a), y, 96-x*sin(a)+z*cos(a))

    for i, s in enumerate((-1, 1)):
        # Sleeved rests bear on the outer part of the flat bottom, leaving the middle open.
        rail = plate(0, 0, 0, 53, 8, 8, 2, 1).rotate((0, angle, 0)).translate(here(0, s*46, -4.))
        m.part(f"Rest{i}", rail, "Rubber")
        m.convex_collider(f"Rest{i}", rail, "Rubber")
        # A pair of short rubber-capped pegs supports the lower curved wall.
        x = sqrt(70**2 - 29**2)
        bumper = disk(0, 0, 0, 5, 34, 32).rotate((0, angle, 0)).translate(here(x, s*29, 28))
        m.part(f"Stop{i}", bumper, "Rubber")
        m.convex_collider(f"Stop{i}", bumper, "Rubber")
        for key, (u, v, h), shape in (
            ("Rest", here(20, s*46, -5), rail), ("Stop", here(x, s*29, 27), bumper)
        ):
            length = h-19
            leg = disk(u, v, 19+length/2, 2.9, length, 32) - shape
            m.part(f"{key}Stem{i}", leg, "Steel")
            m.convex_collider(f"{key}Stem{i}", leg, "Steel")
            m.detail(f"{key}Ring{i}", ring(5.4, 2.5, 1.).translate((u, v, 19)), "Steel")
    m.frame("Seat", (0, 0, 96))
    m.frame("Tray", (0, 0, 19))
    m.export([ESTIMATES, "Pot rests on two silicone strips and two lower bumpers. "
              "Moulded tray, non-magnetic wire and liner approximate a countertop dish rack."],
             [STEEL, ABS])


def magnet():
    m = Model("cheese_magnet", "Cheese")
    m.material("Gouda", rgb("ffbe26"), .42, 0., 620, (.65, .48), .02)
    m.material("Ferrite", rgb("373334"), .58, .16, 4900, (.58, .43), .02)
    m.finish(["Gouda", "Ferrite"], tile_mm=38)
    # A small hollow novelty magnet. Flat on the bottom, sloped on the magnetic side.
    a = radians(50)
    n = np.array([cos(a), 0., sin(a)])
    pole = np.array([8.5, 0., 18.])
    r = 2.2
    corners = [(-31+r, r), (8.5+(18-r)*np.tan(a)-(r+.18)/cos(a), r),
               (8.5+(r-18)*np.tan(a)-(r+.18)/cos(a), 36-r), (-31+r, 36-r)]
    ball = Manifold.sphere(r, 16)
    body = Manifold.batch_hull([ball.translate((x, y, z)) for x, z in corners for y in (-13.8, 13.8)])
    disc = disk(0, 0, 0, 9, 3, 48).rotate((0, 40, 0)).translate(pole-1.5*n)
    dimples = [(-30.7, -8, 9, 5.2), (-30.2, 6, 16, 4.6), (-31., -4, 27, 4.1),
               (-31., 10, 30, 2.2), (-31., 10, 4.8, 2.5), (-31., -11, 19, 2.2),
               (-23, -6.5, 35.9, 4.8), (-19, 6, 35.8, 3.6), (-26, 9, 36.1, 2.7)]
    for sign in (-1, 1):
        dimples.extend([(-23, 16*sign, 27, 4.), (8, 16*sign, 7, 3.9), (-25, 16*sign, 5, 2.8)])
    carved = body - union(Manifold.sphere(rad, 24).translate((x, y, z)) for x, y, z, rad in dimples)
    m.part("Wedge", carved-disc, "Gouda")
    m.convex_collider("Wedge", body, "Gouda")
    m.part("Disc", disc, "Ferrite")
    m.convex_collider("Disc", disc, "Ferrite", cook_scale=5)
    m.frame("Pole", pole)
    m.frame("DiscCentre", pole-1.5*n)
    smooth_turns(m, "Wedge", "Disc")
    m.export([ESTIMATES, "Original cheese-shaped kitchen souvenir. Bulk plastic density includes the hollow interior. "
              "Small moulded dimples are omitted from contact. An 18 x 3 mm disc is set into the sloping back.",
              "The task approximates a 2.1 N normal pull on thin steel, below the rated thick-plate pull. "
              "Contact friction carries the tangential load. No joint or position correction."],
             [MAGNET, SOUVENIR, ABS])


def hob():
    m = Model("induction_hob", "InductionHob")
    metal(m)
    rubber(m)
    m.material("Cream", rgb("ece4cf"), .41, 0., 480, (.5, .38))
    m.material("Glass", rgb("161c22"), .23, .08, 2480, (.42, .33))
    m.material("Print", rgb("d8d9ce"), .36, .05, 1300)
    m.finish(["Cream", "Rubber"], tile_mm=96)
    m.finish(["Glass"], tile_mm=180, pattern="screen")
    m.finish(["Steel"], tile_mm=70, pattern="brushed")
    led = m.coating("Indicator", (.034, .06, .05), .3)
    led.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.))
    footpads(m, 88, 73, (25, 23, 8))
    for name, z, w, d, h, r, bevel, mat in (
            ("Underside", 12, 212, 178, 8, 15, 1, "Rubber"),
            ("Case", 33, 220, 184, 34, 17, 2.8, "Cream"),
            ("Gasket", 51, 216, 180, 2, 16, .3, "Rubber"),
            ("Top", 54, 220, 184, 4, 17, .6, "Glass")):
        body = plate(0, 0, z, w, d, h, r, bevel)
        m.part(name, body, mat)
        if name == "Gasket":
            # The sealing strip is sandwiched between the case and glass.
            m.collider(name, (0, 0, z), (w-10, d-10, h), mat)
        elif name == "Top":
            m.convex_collider(name, plate(0, 0, z, w, d, h, r), mat, cook_scale=3)
        else:
            m.convex_collider(name, body, mat)
    for side in (-1, 1):
        vents = union(plate(-69+6*j, 0, 0, 2.8, 14, .24, 1.36)
                      for j in range(25)).rotate((90, 0, 0)).translate((0, side*92, 31))
        m.detail("Vent"+str(int(side > 0)), vents, "Rubber")
    m.detail("PanGuide", ring(75, 1.2, .06, 128).translate((21, 0, 56)), "Print")
    m.detail("InnerGuide", ring(70.5, .55, .06, 128).translate((21, 0, 56)), "Print")
    m.detail("Cross", union([box(21, 0, 56.03, 16, .8, .06), box(21, 0, 56.03, .8, 16, .06)]), "Print")
    m.detail("Name", text_solid("INDUCTION", 5).rotate((0, 0, -90)).translate((50, 0, 56.07)), "Print")
    m.detail("PanelEdge", surround(34, 148, 7, .6, .06).translate((-81, 0, 56)), "Print")
    m.detail("PanIcon", (surround(9, 14, 2, 1.4, .1) + box(6., 0, .05, 1.3, 16, .1)
                         + box(7.5, 0, .05, 2., 6, .1)).translate((-81, 0, 56)), "Print")
    m.detail("Ready", surround(22, 31, 6, 3., .08).translate((-81, 0, 56)), "Indicator")
    m.detail("ZoneLight", ring(80.5, 2.5, .075, 128).translate((21, 0, 56)), "Indicator")
    for name, y in (("Less", 30), ("More", -30), ("Power", -58), ("Timer", 58)):
        icon = ring(9, .8, .06)
        if name in ("More", "Less"):
            icon += box(0, 0, .03, 1, 9, .06)
            if name == "More":
                icon += box(0, 0, .03, 9, 1, .06)
        else:
            icon += ring(4.5, .8, .06) + box(3, 0, .03, 6, 1, .06)
            if name == "Timer":
                icon += box(0, 1.5, .03, 1, 3, .06)
        m.detail(name, icon.translate((-81, y, 56)), "Print")
    m.frame("Zone", (21, 0, 56))
    m.export([ESTIMATES, "Single-zone compact hob in cookware detection mode. Effective case density includes the "
              "coil and electronics. External power, thermal response and operation of the touch controls are omitted.",
              "A low-power pan indicator is driven by the area of nearby magnetic base over the coil, "
              "independent of controller state and success tolerances."], [INDUCTION, ABS])


def build():
    pan()
    drainer()
    magnet()
    hob()


if __name__ == "__main__":
    build()
