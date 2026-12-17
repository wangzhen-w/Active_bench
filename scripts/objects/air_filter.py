"""Serviceable desktop air cleaner, pleated cartridges and a two-bay service stand."""

from manifold3d import CrossSection

from .craft import (ABS, ESTIMATES, disk, footpads, front_print, inlay, ink, print_variants,
                    rubber, slot_screws, smooth_turns, text_solid)
from .model import Model, _physx, box, plate, union

DIRECTION = "https://www.filtrete.com/3M/en_US/filtrete/about-us/how-to-install-an-air-filter/"
NOTES = [ESTIMATES, "Original desktop appliance. The printed arrow follows the airflow convention.",
         "This is a mechanical service task. No powered blower, filtration, air or electrical simulation."]
SOURCES = [DIRECTION, ABS]


def finishes(m):
    ink(m)
    rubber(m)
    m.material("Graphite", (.046, .045, .041), .42, .04, 1040, (.46, .32))
    m.material("Almond", (.731, .691, .589), .37, .015, 1040, (.46, .32))
    m.material("Pull", (.901, .244, .034), .37, .0, 1040, (.46, .32))
    m.material("Sage", (.237, .331, .161), .44, 0., 1040, (.46, .32))
    m.finish(["Almond", "Graphite", "Pull", "Sage"], tile_mm=32.)


def arrow(size, depth):
    xy = [(-.50, -.11), (.06, -.11), (.06, -.28), (.50, 0), (.06, .28), (.06, .11), (-.50, .11)]
    return CrossSection([xy]).scale((size, size)).extrude(depth)


def cleaner():
    m = Model("air_cleaner", "Cleaner")
    finishes(m)
    m.material("Alloy", (.56, .58, .6), .29, .86, 2700, (.43, .29))
    footpads(m, 51, 44, (20, 15, 2))
    base = plate(0, 0, 8, 134, 116, 12, 12, 1.)
    m.part("Base", base, "Graphite")
    m.convex_collider("Base", base, "Graphite")
    bed = plate(0, 0, 15.5, 92, 20, 3, 2, .3)
    m.part("Socket", bed, "Rubber")
    # Flat seating land against the cassette's flat bottom. Cooking this
    # 3 mm gasket as a convex mesh can reduce the manifold to one corner.
    m.collider("Socket", (0, 0, 15.5), (92, 20, 3), "Rubber")
    socket = m.geometry.GetPrimAtPath(m.root+"/Collision/Socket")
    _physx(socket, "Collision", contactOffset=.0004)
    # Continuous pocket through the top. Both grille arrays are stationary.
    envelope = plate(0, 0, 52, 134, 116, 76, 12, 1.2)
    case = envelope - plate(0, 0, 54, 92, 20, 82, 1.7)
    cavity = plate(0, 0, 52, 124, 106, 68, 8) - box(0, 0, 52, 100, 27, 70)
    vents = []
    for x in range(-48, 49, 6):
        bar = plate(0, 0, 0, 3.8, 56, 120, 1.8).rotate((90, 0, 0)).translate((x, 0, 52))
        vents.append(bar)
    cuts, screws = slot_screws([(x, y, 90) for x in (-55, 55) for y in (-42, 42)])
    seam = plate(0, 0, 16.4, 135, 117, .85, 12.5) - plate(0, 0, 16.4, 133, 115, 2, 11.5)
    inlay(m, "Shell", case-cavity-union(vents)-cuts, "Almond", "Waist", seam, "Graphite")
    m.part("Screws", screws, "Alloy")
    for i, sign in enumerate((-1, 1)):
        half = sign*34
        m.convex_collider(f"Plenum{i}", envelope ^ box(0, half, 52, 136, 48, 80), "Almond")
        m.collider(f"End{i}", (sign*56.5, 0, 52), (21, 20, 76), "Almond")
        # Internal frames, screens and fixed impellers behind the safety grilles.
        screen = box(0, sign*15, 52, 105, 1, 60)
        openings = [box(x, sign*15, 52, 4.5, 2, 56) for x in range(-48, 49, 6)]
        axle = disk(0, 0, 0, 4, 39).rotate((90, 0, 0)).translate((0, sign*33.5, 52))
        m.part(f"Screen{i}", screen-union(openings)-axle, "Graphite")
        fan = disk(0, 0, 0, 30, 7) - disk(0, 0, 0, 28, 9)
        fan += disk(0, 0, 0, 9, 12)
        for j in range(7):
            fan += plate(18.2, 0, 0, 22, 7, 3, 2).rotate((26, 0, 0)).rotate((0, 0, 360*j/7))
        fan = fan.rotate((90, 0, 0)).translate((0, sign*33.5, 52)) + axle
        m.part(f"Impeller{i}", fan, "Graphite")
    # White panel faces +X, hidden on the far end. Reversing the cartridge does not change this cue.
    panel = plate(0, 0, 0, 64, 30, .16, 2).rotate((90, 0, 90)).translate((67.08, 0, 49))
    arrows = {name: arrow(38, .16).rotate((0, 0, angle)).translate((0, 3, 0))
              .rotate((90, 0, 90)).translate((67, 0, 49))
              for name, angle in (("positive", 0), ("negative", 180))}
    print_variants(m, "Airflow", panel, arrows, "Ivory", "Carbon")
    m.part("Caption", text_solid("AIR FLOW", 4).rotate((90, 0, 90)).translate((67.16, 0, 38)), "Carbon")
    m.part("Service", text_solid("FILTER", 6).translate((0, -28, 90)), "Carbon")
    smooth_turns(m, "Shell", "Waist", "Base", "Screws", "Socket")
    m.frame("Seat", (0, 0, 17))
    m.export(NOTES + ["92 x 20 x 73 mm socket with a resilient pad represented by a rigid friction surface.",
                      "The gasket collider retains its planar support face and omits the rounded outer edges.",
                      "Ribs and narrow grille slots use the uncut outer collision envelope."], SOURCES)


def cartridge(used):
    m = Model("spent_filter" if used else "clean_filter", "Cartridge")
    finishes(m)
    color = (.181, .14, .088) if used else (.835, .787, .681)
    m.material("Fibre", color, .83, .0, 275, (.53, .39))
    m.finish(["Fibre"], tile_mm=38., pattern="filter")
    frame = plate(0, 0, 38, 88, 16, 76, 1.8, .65) - box(0, 0, 38, 80, 19, 68)
    m.part("Moulding", frame, "Graphite" if used else "Almond")
    # A folded nonwoven sheet sits between the inner rails.
    top = [(-40+2*i, 6.55*(-1)**i) for i in range(41)]
    edge = top + [(x, y-1.15) for x, y in reversed(top)]
    paper = CrossSection([edge[::-1]]).extrude(68).translate((0, 0, 4))
    m.part("Pleats", paper, "Fibre")
    # Retain the full-height bearing surface. Convex cooking can lose the 0.65 mm bevel.
    m.collider("Cassette", (0, 0, 38), (88, 16, 76), "Graphite" if used else "Almond")
    grip = plate(0, 0, 89, 31, 14, 26, 3, .8)
    m.part("Grip", grip, "Graphite" if used else "Pull")
    m.convex_collider("Grip", grip, "Graphite" if used else "Pull")
    for sign, name in ((1, "A"), (-1, "B")):
        pad = plate(0, 0, 0, 21, 15, 1.4, 2, .2).rotate((90, 0, 0)).translate((0, sign*7.7, 90))
        m.part("Pad"+name, pad, "Rubber")
        m.convex_collider("Pad"+name, pad, "Rubber")
    if used:
        m.part("Label", text_solid("USED", 5).translate((0, 0, 102)), "Ivory")
    else:
        m.part("Direction", arrow(11, .1).rotate((0, 0, 90)).translate((0, 0, 102)), "Carbon")
        m.part("Inlet", front_print("IN", 3., (29, -8, 74)), "Carbon")
    smooth_turns(m, "Grip", "Moulding", "PadA", "PadB")
    m.export(NOTES + ["88 x 16 x 76 mm removable frame with a 26 mm pull tab.",
                      "The full-height contact box omits the 0.65 mm chamfer and grooves in the pleated fibre."],
             SOURCES)


def caddy():
    m = Model("filter_caddy", "Caddy")
    finishes(m)
    footpads(m, 95, 25)
    base = plate(0, 0, 6, 224, 72, 8, 6, .8)
    m.part("Deck", base, "Graphite")
    m.convex_collider("Deck", base, "Graphite")
    for x, key, color, word in ((-54, "Supply", "Sage", "NEW"), (54, "Return", "Almond", "USED")):
        dock = plate(x, 0, 23, 102, 30, 26, 4, .45) - plate(x, 0, 23, 94, 21, 28, 2)
        m.part(key, dock, color)
        for sign, end in ((1, "A"), (-1, "B")):
            m.collider(key+"Wall"+end, (x, 12.75*sign, 23), (98, 4.5, 26), color)
            m.collider(key+"End"+end, (x+49*sign, 0, 23), (4, 21, 26), color)
        m.part(key+"Label", text_solid(word, 7).translate((x, -24, 10)), "Ivory")
        m.frame(key+"Seat", (x, 0, 10))
    smooth_turns(m, "Deck", "Supply", "Return")
    m.export(NOTES + ["Both sockets have open tops and independent wall colliders."], SOURCES)


def build():
    cleaner()
    cartridge(False)
    cartridge(True)
    caddy()


if __name__ == "__main__":
    build()
