"""Lipped ribbon reels with a real through bore and a marked vertical unwinder."""

import numpy as np
from manifold3d import CrossSection

from .craft import disk, lathe, print_variants, smooth_turns, wrap_grain
from .dispatch import ALUMINIUM, CONTACT, POLYMERS, SILICONE, feet, silicone
from .model import Model, box, plate, union

RIBBON = "https://fujiyamaribbon.com/products/fy-t-242-25mm"


def _annular_contacts(m, name, bottom, top, radius, material):
    """A circumscribed dodecagon keeps the entire 20 mm bore free of contact hulls."""
    angles = np.linspace(-np.pi/12, np.pi/12, 5)
    outer = radius * np.stack((np.cos(angles), np.sin(angles)), axis=1)
    dy = 10 * np.tan(np.pi/12)
    path = np.vstack(([10., -dy], outer, [10., dy]))
    segment = CrossSection([path]).extrude(top-bottom).translate((0, 0, bottom))
    for i in range(12):
        m.convex_collider(f"{name}{i}", segment.rotate((0, 0, 30*i)), material)


def reel():
    m = Model("ribbon_reel", "RibbonReel")
    m.material("Aubergine", (.104, .045, .103), .36, 0, 1040, (.46, .32))
    m.material("Ivory", (.907, .882, .829), .42, 0, 1040, (.47, .35))
    m.material("Ribbon", (.858, .308, .035), .48, 0, 530, (.62, .45))
    m.material("Mark", (.009, .014, .02), .50, 0, 530)
    m.finish(["Ivory", "Aubergine"], tile_mm=25)
    m.finish(["Ribbon"], tile_mm=25, pattern="ribbon")
    lower = lathe([(10.6, 0), (31.4, 0), (32, .6), (32, 2.6), (31.6, 3), (10, 3), (10, .6)], 64)
    m.part("LowerFlange", lower, "Aubergine")
    m.part("Core", lathe([(10, 3), (14, 3), (14, 28), (10, 28)], 64), "Aubergine")
    upper = lathe([(10, 28), (31.6, 28), (32, 28.4), (32, 30.4), (31.4, 31), (10, 31)], 64)
    line = lathe([(27, 30.5), (28.2, 30.5), (28.2, 31), (27, 31)], 64)
    m.part("UpperFlange", upper-line, "Aubergine")
    m.part("Rim", line, "Ivory")
    m.part("Hub", lathe([(10, 31), (17.5, 31), (17.5, 48.5), (16, 50), (10.8, 50), (10, 49.2)], 64), "Ivory")

    # Only the print on the far side changes. No corresponding mark is visible on the flange.
    m.part("WoundRibbon", lathe([(14, 3), (25.7, 3), (25.7, 28), (14, 28)], 64), "Ribbon")
    outer = lathe([(25.7, 3), (26, 3), (26, 28), (25.7, 28)], 64)
    arrow = CrossSection([[(-15, -3.4), (2, -3.4), (2, -9), (15, 0), (2, 9),
                           (2, 3.4), (-15, 3.4)]]).extrude(12)
    forward = arrow.rotate((90, 0, 90)).translate((18, 0, 15.5))
    print_variants(m, "Winding", outer, {"clockwise": forward.mirror((0, 1, 0)),
                                         "counterclockwise": forward}, "Ribbon", "Mark", wrap_radius=26)
    smooth_turns(m, "Core", "Hub", "UpperFlange", "LowerFlange", "WoundRibbon", "Rim")
    wrap_grain(m, "WoundRibbon", 26)
    wrap_grain(m, "Hub", 17.5)
    _annular_contacts(m, "Bottom", 0, 3, 32, "Aubergine")
    _annular_contacts(m, "Roll", 3, 28, 26, "Ribbon")
    _annular_contacts(m, "Top", 28, 31, 32, "Aubergine")
    _annular_contacts(m, "Hub", 31, 50, 17.5, "Ivory")
    m.export([
        "Original ABS reel. 64 mm flange OD, 20 mm through bore, 35 mm OD top hub.",
        "25 mm polyester ribbon. Approx. 5 m at 0.30 mm thickness. Packed density estimated at 530 kg/m3.",
        "Secured roll with no free end or unwinding. Only the outer feed arrow varies. Viewing convention from +Z.",
        "Four rings of convex sectors. The contact bore overestimates radius by at most 0.36 mm between tangencies.",
        CONTACT,
    ], [POLYMERS, RIBBON])


def _curved_arrow():
    angle = np.deg2rad(np.linspace(-55, 30, 29))
    xy = np.stack((np.cos(angle), np.sin(angle)), axis=1)
    tip = 43 * np.array([np.cos(np.deg2rad(56)), np.sin(np.deg2rad(56))])
    path = np.vstack((46.5*xy, 52*xy[-1], tip, 34*xy[-1], 39.5*xy[::-1]))
    return CrossSection([path]).extrude(1.2).translate((0, 0, 9.15))


def stand():
    m = Model("ribbon_stand", "RibbonStand")
    m.material("Alloy", (.55, .58, .62), .26, .94, 2700, (.40, .3))
    m.material("Deck", (.125, .062, .071), .43, .04, 2700, (.42, .32))
    m.material("Ivory", (.84, .84, .74), .47, 0, 1040)
    m.material("Ink", (.013, .022, .043), .53, 0, 1040)
    m.material("Washer", (.04, .055, .073), .42, 0, 1410, (.34, .24))
    silicone(m)
    m.finish(["Alloy"], tile_mm=27., pattern="brushed")
    m.finish(["Deck"], tile_mm=43., pattern="powder")
    feet(m, 47, 45, 8)
    deck = plate(0, 0, 6, 122, 118, 8, 11, 1.1)
    dial = lathe([(32.7, 9.4), (54, 9.4), (54, 10), (32.7, 10)], 64)
    fasteners = union(disk(x, y, 9.3, 3.2, 1.4) for x in (-48, 48) for y in (-46, 46))
    slots = union(box(x, y, 9.75, 4.9, .77, .5) for x in (-48, 48) for y in (-46, 46))
    m.part("Base", deck - dial - fasteners, "Deck")
    m.part("Fasteners", fasteners - slots, "Alloy")
    m.convex_collider("Base", deck, "Deck")
    forward = _curved_arrow()
    print_variants(m, "Feed", dial, {"clockwise": forward.mirror((0, 1, 0)),
                                     "counterclockwise": forward}, "Ivory", "Ink")
    washer = disk(0, 0, 10.75, 23, 1.5)
    pin = lathe([(0, 11.5), (7, 11.5), (7, 37.5), (5, 40), (0, 40)], 48)
    m.part("Bearing", washer, "Washer")
    m.part("Spindle", pin, "Alloy")
    m.convex_collider("Bearing", washer, "Washer")
    m.convex_collider("Spindle", pin, "Alloy")
    smooth_turns(m, "Base", "Fasteners", "Bearing", "Spindle")
    wrap_grain(m, "Spindle", 7)
    m.frame("Seat", (0, 0, 11.5))
    m.export([
        "Original free-standing aluminium unwinder. 14 mm spindle with a tapered 2.5 mm nose.",
        "Solid acetal thrust pad and silicone feet. POM-C density 1410 kg/m3.",
        "The arrow in the flush two-colour ABS ring shows the direction of the tape around the axis as viewed from +Z.",
        CONTACT,
    ], [ALUMINIUM, POLYMERS, SILICONE])


def build():
    reel()
    stand()


if __name__ == "__main__":
    build()
