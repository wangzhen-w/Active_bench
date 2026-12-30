"""Free-standing monitor shelf shared by the balance and volume gauge."""

from .craft import BEECH, ESTIMATES, STEEL, slot_screws, smooth_turns
from .dispatch import SILICONE, feet, silicone
from .model import Model, plate
from .trim import surround


def build():
    m = Model("monitor_riser/standard", "MonitorRiser")
    m.finish_seed = 614241388  # Keep the shared shelf grain independent of its library path.
    m.material("Beech", (.31, .151, .062), .43, 0, 710, (.56, .41), .09)
    m.material("Graphite", (.034, .042, .051), .37, .35, 7850, (.43, .32))
    m.material("Steel", (.39, .42, .47), .28, .86, 7850)
    silicone(m)
    m.finish(["Beech"], tile_mm=380, pattern="wood")
    m.finish(["Graphite"], tile_mm=40, pattern="powder")

    # A 16 mm board on two rectangular, welded steel frames. Keep the
    # keyboard opening and both ends open in the physical model as well.
    deck = plate(0, 0, 82, 246, 420, 16, 12, 1.8)
    holes, screws = slot_screws([(x, y, 90) for y in (-184, 184) for x in (-82, 82)], 3.2)
    m.part("Shelf", deck - holes, "Beech")
    m.part("Screws", screws, "Steel")
    m.detail("Edging", surround(245, 419, 11.5, .65, .4).translate((0, 0, 74.96)), "Beech")
    m.convex_collider("Shelf", deck, "Beech")
    feet(m, 94, 184, 9)
    for side, y in enumerate((-184, 184)):
        for edge, z in enumerate((3.5, 72.5)):
            name = f"Rail{side}_{edge}"
            rail = plate(0, y, z, 212, 24, 3, 4, .55)
            m.part(name, rail, "Graphite")
            m.convex_collider(name, rail, "Graphite")
        for end, x in enumerate((-104, 104)):
            name = f"Leg{side}_{end}"
            leg = plate(x, y, 38, 3, 22, 66, 1.4)
            m.part(name, leg, "Graphite")
            m.convex_collider(name, leg, "Graphite")
    smooth_turns(m, "Shelf", "Screws")
    m.export([
        "420 x 246 x 90 mm monitor riser with a solid beech shelf and two powder-coated steel frames.",
        "Four silicone pads support the free-standing shelf. The instrument rests on the wood by gravity.",
        "Flush screws share the top collider. The welds and screw shanks are omitted.",
        ESTIMATES,
    ], [BEECH, STEEL, SILICONE])


if __name__ == "__main__":
    build()
