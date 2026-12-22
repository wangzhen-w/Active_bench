"""Build the framed workbenches in millimetres. The vintage pedestal table is a separate USD."""

from math import atan2, cos, degrees, hypot, radians, sin

from env.paths import ASSETS
from code_assets_gen.curves import tube
from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import box, plate, union
from code_assets_gen.scene_models import StaticModel, cylinder


def bench(name, frame, description):
    return StaticModel(ASSETS / "table", name, "Table",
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
    if brace:
        fittings(model, centres)


def fittings(model, centres):
    """Bolt-on angle tabs, zinc shoes and a strain-relieved service loop behind the rear rail."""
    shoes, tabs, heads = [], [], []
    for x, y in centres:
        shoes.append(lathe([(12, 17), (36, 17), (36, 19), (22, 25),
                           (12, 25)], 40).translate((x, y, 0)))
        for z in (50, 641):
            tabs.append(plate(x, y, z, 65, 65, 14, 5, 1) - box(x, y, z, 62, 62, 18))
        for z in (175, 197, 665, 698):
            sign = 1 if y > 0 else -1
            # The upper rail is narrower than the leg. Put its bolts through
            # solid stock beyond the rounded end of the extrusion.
            dx = (16 if x < 0 else -16) if z > 649 else 0
            outer = 22 if z > 649 else 31
            washer = cylinder(0, 0, 0, 10, 2, 20)
            head = cylinder(0, 0, 0, 7.8, 6, 6)
            heads.extend([washer.rotate((90, 0, 0)).translate((x+dx, y+sign*(outer+1), z)),
                          head.rotate((90, 0, 0)).translate((x+dx, y+sign*(outer+5), z))])
    model.part("FootCaps", union(shoes), "steel")
    model.part("PostCollars", union(tabs), "trim")
    model.part("RailBolts", union(heads), "steel")
    # The clip and grommet are on the rear edge. Both leads remain below the work surface.
    model.part("CableEntry", cylinder(0, 0, 0, 15, 7).rotate((0, 90, 0))
               .translate((-602, -37, 740)), "trim")
    model.part("Ferrule", cylinder(0, 0, 0, 9, 17).rotate((0, 90, 0))
               .translate((-614, -37, 740)), "feet")
    lead = tube([(-620,-37,740), (-646,-37,731), (-661,-41,674), (-653,-67,511),
                 (-573,-142,407), (-403,-295,356), (-190,-455,398), (-124,-551,545),
                 (-128,-589,614)], 5.8)
    model.part("PowerLead", lead, "feet")
    model.part("ServiceBox", plate(-133, -590, 629, 248, 58, 40, 7, 2), "frame")
    model.part("CableGlands", union(cylinder(x, -590, 606, 10, 10, 8)
                                    for x in (-219, -128, -49)), "steel")
    model.part("BoxCap", plate(-133, -590, 609, 249, 59, 3, 6, 1), "trim")
    model.part("CapScrews", union(cylinder(x, -590+dy, 606.5, 3.5, 2, 16)
                                 for x in (-244, -22) for dy in (-19, 19)), "steel")
    # Cable enters the hollow rear rail via a strain relief below the mounting plate.
    model.part("StrainRelief", cylinder(0, 0, 0, 11, 13, 16).rotate((0, 90, 0))
               .translate((-458, -548, 665)), "trim")
    model.part("Supply", tube([(-219,-590,606), (-226,-590,570), (-340,-588,526),
                               (-416,-568,561), (-432,-553,622), (-441,-548,656),
                               (-457,-548,665)], 4.4), "feet")


def rectangular():
    model = bench("rectangular_table", "charcoal_powder_coat",
                  "A 1100 × 1400 mm four-post service bench with a braced frame.")
    model.part("tabletop", plate(-50, 0, 740, 1100, 1400, 50, 22, 3),
               "table_finish", collision="convexHull", tile_mm=1550, grain_y=True)
    centres = [(-486, -590), (386, -590), (386, 590), (-486, 590)]
    supports(model, centres, [(0, 1), (1, 2), (2, 3), (3, 0)], brace=True)
    model.save()


def mount_island(model):
    """The same three mounting locations work with or without a surrounding counter."""
    island = plate(-450, 0, 740, 272, 740, 50, 80, 3)
    model.part("island", island, "table_finish", collision="convexHull", tile_mm=1550, grain_y=True)
    return [(-525, -265), (-375, -265), (-375, 265), (-525, 265)]


def robot_island():
    model = bench("robot_island", "warm_gray_metal",
                  "A 272 × 740 mm robot mounting platform. No worktop in front of the arms.")
    supports(model, mount_island(model), [(0, 1), (1, 2), (2, 3), (3, 0)], round_legs=True)
    model.save()


def crescent():
    """A 180 degree service counter and an independent central table for all three arms."""
    model = bench("annular_table", "warm_gray_metal",
                  "Half ring R400–840 mm about the camera pedestal, with a separate robot island.")
    # Keep the void open, including in PhysX. The bases at y = 0 and ±300
    # sit on the island. No hidden floor connects it to the serving counter.
    top = lathe([(403, 715), (837, 715), (840, 718), (840, 762),
                 (837, 765), (403, 765), (400, 762), (400, 718)], 256)
    top = (top ^ box(430, 0, 740, 860, 1700, 60)).translate((-450, 0, 0))
    model.part("tabletop", top, "table_finish", collision="none", tile_mm=1550, grain_y=True)
    centres = [(-450+645*cos(radians(a)), 645*sin(radians(a))) for a in (-80, -27, 27, 80)]
    centres.extend(mount_island(model))
    supports(model, centres, [(0, 1), (1, 2), (2, 3), (4, 5), (5, 6), (6, 7), (7, 4)],
             round_legs=True)
    model.save()


def semicircular():
    model = bench("semicircular_table", "cream_enamel",
                  "A three-legged half-round desk with a straight rear mounting edge at X = -575 mm.")
    top = lathe([(0, 715), (857, 715), (860, 718), (860, 762), (857, 765), (0, 765)], 192)
    top = (top ^ box(450, 0, 740, 900, 1800, 60)).translate((-575, 0, 0))
    model.part("tabletop", top, "table_finish", collision="none", tile_mm=1550, grain_y=True)
    supports(model, [(-458, -615), (157, 0), (-458, 615)], [(0, 1), (1, 2), (2, 0)],
             round_legs=True)
    model.save()


if __name__ == "__main__":
    rectangular()
    crescent()
    robot_island()
    semicircular()
