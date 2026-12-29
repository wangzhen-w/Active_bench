"""Build the framed workbenches in millimetres. The vintage pedestal table is a separate USD."""

from math import atan2, cos, degrees, hypot, radians, sin

from env.paths import ASSETS
from code_assets_gen.curves import tube
from code_assets_gen.objects.craft import lathe, text_solid
from code_assets_gen.objects.model import box, plate, union
from code_assets_gen.objects.trim import place
from code_assets_gen.scene_models import StaticModel, cylinder


def bench(name, frame, description, **materials):
    return StaticModel(ASSETS / "table", name, "Table",
                       dict(table_finish="white_oak", frame=frame, feet="black_rubber",
                            steel="satin_steel", trim="dark_steel", **materials),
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
    fasteners = [(-450+dx, y) for dx in (-91, 91) for y in (-276, -85, 85, 276)]
    island -= union(cylinder(x, y, 765, 6.6, 4, 32) for x, y in fasteners)
    model.part("island", island, "table_finish", collision="convexHull", tile_mm=1550, grain_y=True)
    heads = [cylinder(x, y, 763.98, 6.4, 1.96, 32) - cylinder(x, y, 764, 2.8, 2.2, 6)
             for x, y in fasteners]
    model.part("BedBolts", union(heads), "steel")
    model.part("BedSockets", union(cylinder(x, y, 763.06, 2.8, .12, 6) for x, y in fasteners), "feet")
    return [(-525, -265), (-375, -265), (-375, 265), (-525, 265)]


def control_shelf(model):
    """Controller and service loops below the three robot bases. No wiring crosses a joint."""
    xs = (-525, -375)
    # The channels saddle the round posts. Two crossmembers support a folded tray.
    rails, collars, grooves = [], [], []
    for x in xs:
        rail_stock = plate(x, 0, 114, 32, 526, 32, 2, 1.4)
        for y in (-265, 265):
            socket = cylinder(x, y, 114, 36, 38) - cylinder(x, y, 114, 33, 40)
            collars.append(socket)
            rail_stock -= cylinder(x, y, 114, 36, 48)
        rails.append(rail_stock)
        grooves.extend(box(x+dx, 0, 114, .5, 456, 5) for dx in (-16, 16))
    for y in (-187, 187):
        rails.append(plate(-450, y, 114, 118, 30, 32, 2, 1.4))
    model.part("ShelfChannels", union(rails+collars), "steel", collision="none", tile_mm=280)
    model.part("ChannelSlots", union(grooves), "trim")
    model.part("Shelf", plate(-450, 0, 132, 185, 410, 4, 6, .8), "anodised", collision="convexHull")
    model.part("Isolators", union(cylinder(x, y, 138, 13, 8) for x in (-510, -390)
                                  for y in (-113, 113)), "feet", collision="none")
    model.part("ServoBox", plate(-450, 0, 200, 162, 268, 116, 8, 2.5),
               "controller", collision="convexHull", tile_mm=210)
    model.part("LidGasket", plate(-450, 0, 249, 162.8, 268.8, 2.1, 8), "trim")
    model.part("Lid", plate(-450, 0, 254, 164, 270, 8, 9, 2), "anodised", tile_mm=250)
    model.part("LidBolts", union(cylinder(x, y, 258.8, 3.5, 1.6, 8)
                                  for x in (-520, -380) for y in (-123, 0, 123)), "steel")
    for i, (x, side) in enumerate(((-531, "-x"), (-369, "x"))):
        slits = [place(plate(0, 0, 0, 3, 20, .44, 1.4), (x, y, z), side)
                 for y in range(16, 116, 6) for z in (166, 193, 220)]
        model.part(f"DriveCooling{i}", union(slits), "trim")
        model.part(f"DrivePlate{i}", place(plate(0, 0, .25, 91, 50, .5, 3.), (x, -61, 202), side), "plate")
        px = x+(-.51 if i == 0 else .51)
        labels = [place(text_solid(label, h, .15), (px, -61, z), side)
                  for label, h, z in (("MOTION", 9, 215), ("SERVO   /   03", 5, 202))]
        labels.extend(place(box(u, 0, .09, .6+(u%5)/3, 8, .18), (px, -61, 188), side)
                      for u in range(-34, 35, 3) if u%7)
        model.part(f"DriveLabel{i}", union(labels), "trim")
    # A latch, fused inlet and two circular connectors on the operator end.
    model.part("EndCover", place(plate(0, 0, 0, 143, 84, 3., 6.), (-450, 134, 197), "y"), "trim")
    ports = [(-492, 211), (-448, 211), (-411, 211), (-479, 175), (-427, 175)]
    for key, r, length, y, mat in (("Lock", 14, 5, 138, "steel"), ("Plug", 11, 18, 149, "feet"),
                                    ("Sleeve", 7, 9, 162, "trim")):
        model.part("Drive"+key, union(cylinder(0, 0, 0, r, length, 12 if key == "Lock" else 20)
                                      .rotate((90, 0, 0)).translate((x, y, z)) for x, z in ports), mat)
    # The power feed terminates in a recessed floor outlet below the shelf.
    model.part("PowerOutlet", plate(-449, 192, 3, 130, 67, 6, 8, 1), "anodised")
    model.part("MainsPlug", plate(-427, 195, 23, 43, 37, 34, 7, 2), "feet")
    model.part("MainsLead", tube([(-427, 165, 175), (-427, 202, 171), (-427, 228, 138),
                                  (-427, 222, 86), (-427, 200, 59), (-427, 195, 38)], 4.7), "feet")
    # A low service loop and a capped service port. The loose ends converge
    # in a tied loom before fanning out into three glands under the rail.
    model.part("Patch", tube([(-479,165,175),(-478,196,175),(-458,213,182),
                              (-421,204,199),(-411,179,210),(-411,165,211)], 3.), "feet")
    model.part("ServiceCap", place(cylinder(0, 0, 3, 9, 6), (-448, 166, 211), "y"), "trim")
    for i, (x, y) in enumerate(((-492, 134), (-454, 68), (-413, 22))):
        dx = (i-1)*10
        if i == 0:
            lead = [(x, 165, 211), (x-2, 201, 215), (x, 210, 253), (x, 166, 327)]
        else:
            port = 69 if i == 1 else -76
            model.part(f"DriveNut{i}", cylinder(x, port, 263, 12, 10, 6), "steel")
            model.part(f"StrainRelief{i}", cylinder(x, port, 274, 8, 12), "trim")
            lead = [(x, port, 280), (x, port, 301), (x-12, port*.83+8, 346)]
        destination = (-525., y, 649.)
        lead.extend([(-471+dx, 41, 409), (-475+dx, 42, 448), (-498+dx, 61-i*4, 502),
                     (-520+dx, y-3., 569), (-525, y, 621), destination])
        model.part(f"DriveLead{i}", tube(lead, 4.2 if i < 2 else 3.5, steps=92), "feet")
        model.part(f"Gland{i}", cylinder(-525, y, 641, 8, 16, 10), "steel")
    model.part("CableTies", union(plate(x, y, z, 31, 12, 5, 5, 1)
                                  for x, y, z in [(-471, 41, 409), (-475, 42, 448)]), "trim")


ISLAND_FINISHES = dict(controller="warm_gray_metal", plate="beige_enamel", anodised="zinc_sheet")


def robot_island():
    model = bench("robot_island", "satin_steel",
                  "A 272 × 740 mm robot mounting platform with a wired servo cabinet.", **ISLAND_FINISHES)
    posts = mount_island(model)
    supports(model, posts, [(0, 1), (1, 2), (2, 3), (3, 0)], round_legs=True)
    control_shelf(model)
    shoes = lathe([(12, 17), (36, 17), (36, 19), (22, 26), (12, 26)], 48)
    model.part("FootCaps", union(shoes.translate((x, y, 0)) for x, y in posts), "steel")
    clamps = [cylinder(x, y, z, 34.4, 14)-cylinder(x, y, z, 33, 16)
              for x, y in posts for z in (46, 642)]
    model.part("PostCollars", union(clamps), "trim")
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
