"""Countertop brush, dustpan and individual whole roasted beans."""

from math import cos, pi, sin

from manifold3d import CrossSection, Manifold

from .craft import ABS, BEECH, ESTIMATES, disk, smooth_turns
from .dispatch import SILICONE
from .model import Model, box, plate, union


def section(width, profile, x=0):
    """Extrude a YZ profile along X, centred at x."""
    strip = CrossSection([profile]).extrude(width)
    return strip.rotate((90, 0, 90)).translate((x-width/2, 0, 0))


def pan():
    m = Model("crumb_pan", "CrumbPan")
    m.material("Sage", (.16, .43, .39), .38, 0., 1040, (.36, .26))
    m.material("Ivory", (.81, .76, .60), .47, 0., 1040, (.36, .26))
    m.material("Edge", (.015, .057, .059), .68, 0., 1130, (.80, .58))
    m.finish(["Sage", "Ivory", "Edge"], tile_mm=29)
    # The nose touches the worktop. The shallow moulded tray stands on two rear feet.
    nose = section(166, [(0, 0), (12, 0), (12, 2.92), (0, .28)])
    ramp = section(166, [(12, 0), (56, 10), (56, 12.6), (12, 2.92)])
    floor = section(166, [(56, 10), (126, 10), (126, 12.6), (56, 12.6)])
    rear = section(166, [(123, 12.6), (126, 12.6), (126, 43), (123, 43)])
    for name, shape, material in [
        ("Lip", nose, "Edge"), ("Ramp", ramp, "Sage"), ("Bed", floor, "Sage"), ("Rear", rear, "Sage")
    ]:
        m.part(name, shape, material)
        m.convex_collider(name, shape, material)
    for sign, side in [(-1, "Near"), (1, "Far")]:
        x = 81.5*sign
        rail = section(3, [(7, 1.82), (56, 12.6), (123, 12.6), (123, 43), (91, 43), (7, 6)], x)
        m.part(side+"Wall", rail, "Sage")
        m.convex_collider(side+"Wall", rail, "Sage")
        foot = plate(sign*71, 114, 5, 15, 22, 10, 5, .85)
        m.part(side+"Foot", foot, "Edge")
        m.convex_collider(side+"Foot", foot, "Edge")

    neck = section(24, [(126, 19), (141, 27), (141, 54), (126, 43)])
    m.part("Neck", neck, "Sage")
    m.convex_collider("Neck", neck, "Sage")
    handle = plate(0, 183, 40.5, 28, 84, 27, 8, 2.2)
    hole = disk(0, 212, 40, 5.3, 35)
    pad = union(box(x, 178, 40.5, 1.8, 43, 22) for x in (-13.1, 13.1))
    m.part("Handle", handle - hole - pad, "Ivory")
    m.part("Grip", pad, "Edge")
    # Split the tail into sectors so its hanging hole stays open to contact.
    m.convex_collider("Throat", handle ^ box(0, 146.5, 40, 40, 20, 40), "Ivory")
    m.convex_collider("Grip", handle ^ box(0, 178, 40, 40, 43, 40), "Edge")
    tail = (handle - hole) ^ box(0, 214.5, 40, 40, 30, 40)
    for i in range(12):
        rays = [(30*cos(pi*j/6), 30*sin(pi*j/6)) for j in (i, i+1)]
        sector = CrossSection([[(0, 0), *rays]]).extrude(40).translate((0, 212, 20))
        m.convex_collider(f"Loop{i}", tail ^ sector, "Ivory")
    m.frame("GripCentre", (0, 178, 40.5))
    m.frame("Floor", (0, 89.5, 12.6))
    smooth_turns(m, "Handle", "NearFoot", "FarFoot")
    m.export([
        "166 mm desktop dustpan. Shallow angled blade, open 160 mm tray, two rear pads, 12.6 mm floor height.",
        "Moulded ABS. The hand grip uses the side pads' elastomer friction over its 43 mm length.",
        "The bonded 12 mm elastomer strip tapers to 0.28 mm at the edge. No individual lip flexure.",
        ESTIMATES,
    ], [ABS, SILICONE])


def brush():
    m = Model("crumb_brush", "CrumbBrush")
    m.material("Beech", (.46, .231, .087), .43, 0., 710, (.58, .44))
    m.material("Brass", (.66, .39, .14), .29, .87, 8400, (.36, .27))
    m.material("Bristle", (.047, .024, .012), .69, 0., 615, (.39, .27))
    m.material("Tips", (.16, .082, .029), .64, 0., 615)
    m.finish(["Beech"], tile_mm=103, pattern="wood")
    m.finish(["Bristle", "Tips"], tile_mm=18, pattern="felt")
    # Small palm brush. Taper the nylon bundles into the sockets in the wooden stock.
    tufts = [[], []]
    for i in range(22):
        for j in range(5):
            x, y = (i-10.5)*3.74, (j-2)*3.7
            tuft = Manifold.cylinder(25, 1.81, 1.37, circular_segments=12)
            tufts[int((i+3*j) % 7 == 0)].append(tuft.translate((x, y, 0)))
    m.part("Bundles", union(tufts[0]), "Bristle")
    m.part("Ends", union(tufts[1]), "Tips")
    m.collider("Bristles", (0, 0, 12.5), (82, 18.4, 25), "Bristle")
    stock = plate(0, 0, 32.5, 88, 23, 15, 6, 1.6)
    ferrule = plate(0, 0, 32, 88.9, 23.9, 8, 6.45) - plate(0, 0, 32, 88, 23, 10, 6)
    m.part("Stock", stock, "Beech")
    m.part("Band", ferrule, "Brass")
    m.convex_collider("Stock", stock + ferrule, "Beech")
    handle = plate(0, 0, 59, 28, 36, 38, 8, 2.5)
    m.part("Handle", handle, "Beech")
    m.convex_collider("Handle", handle, "Beech")
    smooth_turns(m, "Stock", "Handle", "Band")
    m.frame("GripCentre", (0, 0, 59))
    m.export([
        "Compact 88 mm beech block brush with brass band and 110 dark nylon tufts.",
        "Bundles are tapered solids with estimated bulk density accounting for voids between fibres.",
        "The tightly packed bed of bristles is modelled as a single rigid contact envelope.",
        "The convex stock collider includes the 0.45 mm band and uses wood friction throughout.",
        ESTIMATES,
    ], [BEECH])


def bean():
    m = Model("coffee_bean", "CoffeeBean")
    m.material("Roast", (.061, .018, .0065), .47, 0., 530, (.42, .30), .09)
    m.finish(["Roast"], tile_mm=8, pattern="cork")
    fruit = Manifold.sphere(1, 48).scale((6.9, 4.65, 4.1)).translate((0, 0, 3.25))
    fruit -= box(0, 0, -1, 20, 20, 2)
    # Follow the crease along the curved top of the seed.
    groove = Manifold.sphere(1, 56).scale((6.4, .61, 1.5)).warp(
        lambda p: (p[0], p[1]+.34*sin(p[0]*.69), p[2]+7.03-.036*p[0]**2))
    m.part("Bean", fruit - groove, "Roast")
    m.convex_collider("Bean", fruit, "Roast")
    smooth_turns(m, "Bean")
    m.export([
        "A single large roasted bean, 13.8 by 9.3 mm. The flatter underside rests on the counter.",
        "The convex contact hull follows the shell and spans only the shallow dorsal crease.",
        "Bean dimensions, density and dry friction are estimates, with no fracture or moisture model.",
    ], [])


def build():
    pan()
    brush()
    bean()


if __name__ == "__main__":
    build()
