"""Empty inspection bottles with intact or broken neck seals, and a red reject bin."""

import numpy as np
from manifold3d import CrossSection

from .craft import disk, inlay, lathe, smooth_turns, text_solid, wrap_grain
from .dispatch import CONTACT, POLYMERS, SILICONE, feet, silicone, trim
from .model import Model, box, plate, union

ENVELOPE = "https://www.thermofisher.com/order/catalog/product/jp/en/312104-0004"
HDPE = ("https://www.ensingerplastics.com/it-it/semilavorati/prodotti-semilavorati/"
        "polietilene-tecafine-pe-300-black")


def _band(m):
    # The strip is split on the +X side. After breaking, the detached arc sits lower on the straight neck.
    # Use the same 64 angular intervals for both sectors. Cutting through
    # existing ring vertices can leave sliver triangles at float32 precision.
    profile = CrossSection([[(17.5, 75.6), (19.1, 75.6), (19.5, 76),
                             (19.5, 83.3), (19.2, 83.6), (17.5, 83.6)]])
    m.part("TamperBand", profile.revolve(52, 292.5).rotate((0, 0, 33.75)), "Orange")
    m.part("Segment", profile.revolve(12, 67.5).rotate((0, 0, -33.75)), "Orange", "Tab")
    bridges = union(box(18.4, 0, 84.05, 1.0, 1.4, .9).rotate((0, 0, 22.5*i)) for i in range(16))
    m.part("BreakawayBridges", bridges, "Orange")
    angles = np.linspace(-np.pi/16, np.pi/16, 5)
    outer = 19.5 * np.stack((np.cos(angles), np.sin(angles)), axis=1)
    dy = 17.5 * np.tan(np.pi/16)
    polygon = np.vstack(([17.5, -dy], outer, [17.5, dy]))
    segment = CrossSection([polygon]).extrude(8).translate((0, 0, 75.6))
    for i in range(16):
        group = "Tab" if i in (15, 0, 1) else ""
        m.convex_collider(f"Band{i}", segment.rotate((0, 0, 22.5*i)), "Orange", group)


def bottle():
    m = Model("inspection_bottle", "InspectionBottle")
    m.material("Body", (.772, .753, .696), .47, 0, 960, (.38, .29))
    m.material("Cap", (.017, .091, .329), .42, 0, 930, (.47, .34))
    m.material("Orange", (.97, .145, .005), .48, 0, 930, (.47, .34))
    m.material("Label", (.925, .903, .80), .67, 0, 760)
    m.material("Rule", (.043, .078, .157), .57, 0, 760)
    m.finish(["Body", "Cap", "Orange"], tile_mm=34.)
    m.finish(["Label", "Rule"], tile_mm=53., pattern="kraft")

    # Rolled heel, tapered shoulder and closed screw-cap assembly. The bottle contains no fluid.
    wall = lathe([(0, 1), (16, 1), (19, 0), (22, 0), (24, 1.7), (25, 4),
                   (25, 10), (24.85, 11), (24.85, 51), (25, 52), (25, 58),
                   (24, 60), (18.4, 64.5), (17.5, 66), (17.5, 96.5), (14, 96.5),
                   (14, 65), (15.2, 63.8), (22.9, 58.5), (23.5, 56), (23.5, 4),
                   (21, 2), (19, 2), (16, 3), (0, 3)], 64)
    m.part("Wall", wall, "Body")
    label = lathe([(24.85, 11), (25, 11), (25, 51), (24.85, 51)], 64)
    stripes = union(lathe([(24.85, z), (25, z), (25, z+h), (24.85, z+h)], 64) for z, h in (
        (14., .8), (16., .8), (44., 3.5)))
    # Identical writing panels around all four quadrants. No label marks the
    # inspection side or identifies the state of the breakaway seal.
    panel = text_solid("HDPE", 4.5, 6).rotate((90, 0, 0)).translate((0, -20, 37))
    panel += union(box(0, -23, z, 24, 7, .6) for z in (23, 29))
    panels = union(panel.rotate((0, 0, turn)) for turn in (0, 90, 180, 270))
    inlay(m, "Sleeve", label, "Label", "Rules", stripes+panels, "Rule")
    for name in ("Wall", "Sleeve", "Rules"):
        wrap_grain(m, name, 25)
    body = lathe([(0, 0), (22, 0), (24, 1.7), (25, 4), (25, 58), (24, 60), (17.5, 66), (0, 66)], 40)
    m.convex_collider("Body", body, "Body")
    m.convex_collider("Neck", disk(0, 0, 75.25, 17.5, 18.5, 40), "Body")

    _band(m)
    cap = lathe([(17.5, 84.5), (20.2, 84.5), (20.2, 97.5), (19.3, 99), (0, 99), (0, 96.5), (17.5, 96.5)], 64)
    ribs = union(box(20.3, 0, 91., .85, 1.05, 11).rotate((0, 0, 7.5*i)) for i in range(48))
    groove = lathe([(15, 99.2), (15.2, 98.6), (15.9, 98.6), (16.1, 99.2)], 64)
    m.part("Closure", (cap + ribs) - groove, "Cap")
    m.convex_collider("Closure", lathe([(0, 84.5), (20.6, 84.5), (20.6, 97.5),
                                        (19.3, 99), (0, 99)], 48), "Cap")
    smooth_turns(m, "Wall", "Sleeve", "Rules", "Closure", "TamperBand", "Segment")
    m.export([
        "Original opaque 50 x 99 mm HDPE bottle with 28 mm mouth and PP closure. Empty, nominal 125 mL scale.",
        "Envelope and resin families informed by 312104-0004. Band, finish and wall profile are project designs.",
        "The cap is locked. Threads, bridge contacts and individual grip ribs use smooth contact envelopes.",
        "Broken state displaces the 67.5 degree orange section down 8.6 mm. The remnant stays against the neck.",
        CONTACT,
    ], [ENVELOPE, HDPE, POLYMERS], {"intact": {"Tab": (0, 0, 0)},
                                     "broken": {"Tab": (0, 0, -8.6)}}, variant_set="Band")


def reject_bin():
    m = Model("reject_bin", "RejectBin")
    m.material("Red", (.72, .018, .013), .39, 0, 1040, (.58, .43))
    m.material("Ivory", (.86, .826, .71), .44, 0, 1040)
    silicone(m)
    m.finish(["Red"], tile_mm=32.)
    feet(m, 37, 37, 7.5)
    base = plate(0, 0, 12, 106, 106, 20, 18, .75)
    pocket = plate(0, 0, 15, 84, 84, 18, 7)
    air = trim(0, 0, 13, 100, 100, 12, 15, 5)
    cross = union(plate(0, 0, 6, 52, 7, .6, 3).rotate((0, 0, angle)) for angle in (-45, 45))
    warning = union(box(0, 0, 22, 8.5, 3.4, .8).rotate((0, 0, 25))
                    .translate((sign*47.5, k*10, 0)) for sign in (-1, 1) for k in range(-3, 4))
    shell = base - pocket - air
    m.part("Tub", shell - cross - warning, "Red")
    m.part("Cross", shell ^ cross, "Ivory")
    m.part("Stripes", shell ^ warning, "Ivory")
    m.convex_collider("Floor", plate(0, 0, 4, 106, 106, 4, 18, .75), "Red")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Side{i}", (47.5*sign, 0, 14), (11, 70, 16), "Red")
        m.collider(f"End{i}", (0, 47.5*sign, 14), (70, 11, 16), "Red")
        for j, other in enumerate((-1, 1)):
            corner = trim(0, 0, 14, 106, 106, 16, 18, 11) ^ box(44*sign, 44*other, 14, 18, 18, 16)
            m.convex_collider(f"Corner{i}{j}", corner, "Red")
    smooth_turns(m, "Tub", "Cross")
    m.frame("Floor", (0, 0, 6))
    m.export([
        "Original 106 mm red ABS reject bin with silicone pads and hollow double walls.",
        "Clear 84 mm square pocket with a 7 mm corner radius. Rounded corner contacts use convex sectors.",
        CONTACT,
    ], [POLYMERS, SILICONE])


def build():
    bottle()
    reject_bin()


if __name__ == "__main__":
    build()
