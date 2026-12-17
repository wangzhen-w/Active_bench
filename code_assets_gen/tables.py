"""Build the framed workbenches in millimetres. The vintage pedestal table is a separate USD."""

from math import atan2, degrees, hypot

from env.paths import ASSETS
from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import box, plate, union
from code_assets_gen.scene_models import StaticModel, cylinder


def bench(name, frame, description):
    return StaticModel(ASSETS / "table", name + "_table", "Table",
                       dict(table_finish="white_oak", frame=frame, feet="black_rubber",
                            steel="satin_steel", trim="dark_steel"),
                       description + " Work surface Z = 0.765 m. Static frame with levelling feet.")


def rail(a, b, z=682, width=44, height=66):
    """Rectangular hollow-section frame, welded between the top plates."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    bar = plate(0, 0, z, hypot(dx, dy), width, height, 3, 1.5)
    return bar.rotate((0, 0, degrees(atan2(dy, dx)))).translate(
        ((a[0]+b[0])/2, (a[1]+b[1])/2, 0))


def supports(model, centres, edges, *, round_legs=False, brace=False):
    """Each post runs from a rubber pad and adjustment screw to a welded mounting plate."""
    uprights, sockets, fasteners, pads, welds = [], [], [], [], []
    for x, y in centres:
        pads.append(cylinder(x, y, 6, 38, 12))
        sockets.extend([cylinder(x, y, 14.5, 36, 5), cylinder(x, y, 24, 10, 14),
                        cylinder(x, y, 35, 18, 8, 6)])
        if round_legs:
            leg = cylinder(x, y, 344, 33, 610)
        else:
            leg = plate(x, y, 344, 62, 62, 610, 6, 1)
        uprights.append(leg)
        welds.append(plate(x, y, 711, 110, 110, 8, 9, 1))
        # Exposed bolt heads below the four corners of the top mounting plate.
        for dx in (-41, 41):
            for dy in (-41, 41):
                fasteners.append(cylinder(x+dx, y+dy, 704, 7, 6, 6))
    bars = [rail(centres[i], centres[j]) for i, j in edges]
    if brace:
        for i, j in ((0, 1), (2, 3), (3, 0)):
            bars.append(rail(centres[i], centres[j], z=186, width=34, height=48))
    model.part("Frame", union([*uprights, *bars, *welds]), "frame", collision="none")
    model.part("FloorPads", union(pads), "feet", collision="none")
    model.part("Adjusters", union(sockets), "steel", collision="none")
    model.part("Fasteners", union(fasteners), "trim")


def rectangular():
    model = bench("rectangular", "charcoal_powder_coat",
                  "A 1100 × 1400 mm four-post service bench with a braced frame.")
    model.part("tabletop", plate(-50, 0, 740, 1100, 1400, 50, 22, 3),
               "table_finish", collision="convexHull", tile_mm=1150)
    centres = [(-486, -590), (386, -590), (386, 590), (-486, 590)]
    supports(model, centres, [(0, 1), (1, 2), (2, 3), (3, 0)], brace=True)
    model.save()


def crescent():
    model = bench("annular", "warm_gray_metal",
                  "Half-ring service bench with an open rear notch and an unobstructed knee space.")
    # Revolve the edge profile to keep both lips chamfered. The inner void remains open in PhysX.
    top = lathe([(168, 715), (1097, 715), (1100, 718), (1100, 762),
                 (1097, 765), (168, 765), (165, 762), (165, 718)], 192)
    top = (top ^ box(560, 0, 740, 1120, 2300, 60)).translate((-720, 0, 0))
    model.part("tabletop", top, "table_finish", collision="none", tile_mm=1350)
    centres = [(-600, -880), (145, -358), (145, 358), (-600, 880)]
    supports(model, centres, [(0, 1), (1, 2), (2, 3)], round_legs=True)
    model.save()


def semicircular():
    model = bench("semicircular", "cream_enamel",
                  "A three-legged half-round desk with a straight rear mounting edge at X = -575 mm.")
    top = lathe([(0, 715), (857, 715), (860, 718), (860, 762), (857, 765), (0, 765)], 192)
    top = (top ^ box(450, 0, 740, 900, 1800, 60)).translate((-575, 0, 0))
    model.part("tabletop", top, "table_finish", collision="none", tile_mm=1080)
    supports(model, [(-458, -615), (157, 0), (-458, 615)], [(0, 1), (1, 2), (2, 0)],
             round_legs=True)
    model.save()


if __name__ == "__main__":
    rectangular()
    crescent()
    semicircular()
