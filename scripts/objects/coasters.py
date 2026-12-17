"""Refill a café organiser to a side mark with thick, bonded cork rounds."""

from .craft import (BEECH, ESTIMATES, disk, footpads, inlay, ink, lathe, rubber, slot_screws,
                    smooth_turns, wrap_grain)
from .model import Model, box, plate, union

CORK = "https://amorimcorksolutions.com/media/2416/corecork-brochure.pdf#page=6"


def coaster():
    m = Model("cork_round", "Coaster")
    m.material("Cork", (.48, .243, .094), .8, 0, 250, (.61, .47), .12)
    m.material("Branded", (.154, .054, .018), .72, 0, 250)
    m.finish(["Cork", "Branded"], tile_mm=74, pattern="cork")
    blank = lathe([(0, 0), (36, 0), (37, 1), (37, 9), (36, 10), (0, 10)], 96)
    brand = lathe([(31.5, 9.85), (32.7, 9.85), (32.7, 10), (31.5, 10)], 96)
    # A hot-stamped bean, split by a curved seam, common to every round.
    bean = disk(0, 0, 9.925, 10, .15).scale((.69, 1, 1))
    seam = disk(-19, 0, 10, 20., 1) - disk(-19, 0, 10, 18.8, 2)
    emblem = (bean-seam).rotate((0, 0, -28))
    inlay(m, "Round", blank, "Cork", "Ring", brand+emblem, "Branded")
    smooth_turns(m, "Round", "Ring")
    wrap_grain(m, "Round", 37)
    # Keep the two flat load-bearing faces at exactly the stock thickness after hull cooking.
    m.convex_collider("Round", disk(0, 0, 5, 37, 10, 48), "Cork")
    m.export([ESTIMATES, "74 mm espresso coaster cut from 10 mm bonded granulate, with a hot-stamped ring and bean.",
              "Nominal bulk density 250 kg/m³. Rigid approximation omits edge chamfers "
              "and local compression in contact."],
             [CORK])


def holder():
    m = Model("coaster_caddy", "Holder")
    rubber(m)
    ink(m)
    m.material("WalnutStain", (.166, .068, .028), .44, 0., 710, (.5, .34))
    m.material("Enamel", (.041, .033, .028), .37, .04, 2700, (.4, .3))
    m.material("Brass", (.68, .393, .141), .27, .86, 8500)
    m.material("Green", (.035, .872, .114), .45, 0., 1100)
    m.finish(["Enamel"], tile_mm=37, pattern="powder")
    m.finish(["Brass"], tile_mm=27, pattern="brushed")
    m.finish(["WalnutStain"], tile_mm=145., pattern="wood")
    footpads(m, 40, 32)
    base = plate(0, 0, 8, 110, 94, 12, 9, 1.)
    m.part("Base", base, "WalnutStain")
    m.collider("Base", (0, 0, 8), (110, 94, 12), "WalnutStain")
    for i, (x, y) in enumerate(((-38.5, 31.5), (38.5, 31.5), (-38.5, -31.5), (38.5, -31.5))):
        guide = plate(x, y, 44, 18, 15, 60, 2., .65)
        bore, cap = slot_screws([(x, y, 74)], radius=2.9)
        m.part(f"Rail{i}", guide-bore, "Enamel")
        m.part(f"Cap{i}", cap, "Brass")
        m.convex_collider(f"Rail{i}", guide, "Enamel")
    m.part("Ticks", union(box(-38.5, -39.035, 14+10*i, 11, .07, 1.) for i in range(1, 6)), "Ivory")
    m.part("Target", box(0, 0, 0, 14, .1, 3.), "Green", "Line")
    m.frame("Deck", (0, 0, 14))
    smooth_turns(m, "Base", *(f"Rail{i}" for i in range(4)))
    levels = {str(n): {"Line": (38.5, -39.05, 14+10*n)} for n in range(2, 6)}
    m.export([ESTIMATES, "Stained beech tray. Corner battens leave openings for the fingers on all four sides.",
              "The right front batten carries a 3 mm wide fill stripe. The left graduations are 10 mm apart.",
              "The base collider omits the outside corner radii. Surface print and fastener recesses are cosmetic."],
             [BEECH], levels, variant_set="Level")


def build():
    coaster()
    holder()


if __name__ == "__main__":
    build()
