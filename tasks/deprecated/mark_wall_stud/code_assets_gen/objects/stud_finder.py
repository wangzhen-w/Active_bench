"""A bench partition with a concealed steel channel and a pendulum-type magnetic finder."""

from .craft import BEECH, ESTIMATES, disk, rgb, smooth_turns, text_solid
from .instrument_parts import Assembly, MATERIALS, STOCK
from .model import Model, box, face, plate, shaft, union
from .trim import place, screws

NOTES = [
    "Original design. The bench partition has a closed cavity, a pair of painted skins and a steel C stud.",
    "The pivot allows the magnet to swing across the wall face. The channel is tall compared with its width.",
    "The magnetic pull and bearing losses are approximate. The external contact shell includes the enclosed core.",
    ESTIMATES,
]


def panel():
    m = Model("drywall_panel", "Panel")
    m.material("Plaster", rgb("e8e1ce"), .84, 0., 750., (.52, .38), .02)
    m.material("Timber", rgb("a66d42"), .53, .0, 690., (.48, .37), .035)
    m.material("White", rgb("c1c7c1"), .51, .0, 720., (.5, .4))
    m.finish(["Plaster"], pattern="powder", tile_mm=94)
    m.finish(["Timber", "White"], pattern="wood", tile_mm=217)
    for k in ("Steel", "Ink", "Rubber"):
        m.material(k, *MATERIALS[k])
    for i, x in enumerate((6, 62)):
        m.part(f"Skin{i}", box(x, 0, 285, 12, 772, 508), "Plaster")
    for i, s in enumerate((-1, 1)):
        m.part(f"End{i}", plate(34, 393*s, 285, 74, 14, 508, 2.2, .8), "Timber")
        m.part(f"Rail{i}", box(34, 0, 285+244*s, 44, 772, 20), "Timber")
    m.part("Cap", plate(34, 0, 549, 85, 816, 20, 4, 1.8), "Timber")
    m.part("Sill", plate(49, 0, 17, 124, 802, 28, 4, 1.2), "White")
    m.part("Pads", union(plate(49, y, 1.5, 118, 130, 3, 9, .4) for y in (-310, 310)), "Rubber")
    m.part("Bead", face(-3, 0, 41, 6, 770, 20, 2, .7), "White")
    screws(m, "Trim", [(-3, y, z) for y in (-393, 393) for z in (94, 467)], "Steel", "Ink", side="-x")
    channel = (box(34, 0, 285, 44, 34, 467.9) - box(34, 1, 285, 42, 34, 492))
    m.part("Channel", channel, "Steel", "Stud")
    m.collider("Panel", (34, 0, 285), (68, 772, 508), "Plaster")
    for i, s in enumerate((-1, 1)):
        m.collider(f"End{i}", (34, 393*s, 285), (74, 14, 508), "Timber")
        m.collider(f"Pad{i}", (49, 310*s, 1.5), (117, 126, 3), "Rubber")
    m.collider("Crown", (34, 0, 549), (84, 814, 20), "Timber")
    m.collider("Skirting", (49, 0, 17), (124, 801, 28), "White")
    m.collider("Bead", (-3, 0, 41), (6, 770, 20), "White")
    # The outer finish and every fastener on the frame remain identical across all placements.
    layouts = {str(i): {"Stud": (0, y, 0)} for i, y in enumerate(range(-84, 85, 12))}
    m.export(NOTES, STOCK, layouts, variant_set="Framing")


def detector():
    m = Model("magnetic_finder/Handle", "Handle")
    for k in ("Brass", "Rubber", "Ink", "Amber"):
        m.material(k, *MATERIALS[k])
    m.finish(["Ink", "Amber"], tile_mm=44)
    m.part("Heel", plate(-41, 0, 3, 62, 57, 6, 12, 1.1), "Rubber")
    m.part("Base", plate(-41, 0, 11, 62, 57, 10, 12, 2), "Ink")
    m.part("Grip", plate(-43, 0, 67, 29, 26, 102, 5, 1), "Ink")
    m.part("Crown", plate(-34, 0, 127, 50, 26, 18, 5, 1.3), "Amber")
    m.part("Pin", shaft(-7.5, 0, 127, 3.6, 3), "Brass")
    m.collider("Heel", (-41, 0, 3), (59, 54, 6), "Rubber")
    m.collider("Base", (-41, 0, 11), (59, 54, 10), "Ink")
    m.collider("Grip", (-43, 0, 67), (28, 26, 102), "Ink")
    m.collider("Crown", (-34, 0, 127), (50, 26, 18), "Amber")
    m.detail("Grooves", union(box(-57.5, 0, z, 1.2, 15, 1.8) for z in range(36, 100, 6)), "Rubber")
    m.detail("Pivot", shaft(-59.1, 0, 127, 5.5, .5), "Brass")
    m.detail("Index", box(-57.57, 0, 105, .18, 2., 19), "Amber")
    m.frame("Pivot", (0, 0, 127))
    m.export(NOTES, STOCK)

    m = Model("magnetic_finder/Pendulum", "Pendulum")
    m.material("Enamel", rgb("ee371b"), .39, .04, 1120., (.33, .24))
    m.material("Magnet", rgb("83878b"), .33, .91, 7450., (.39, .29))
    m.material("Alloy", *MATERIALS["Alloy"])
    m.finish(["Enamel"], tile_mm=38)
    m.finish(["Alloy", "Magnet"], tile_mm=32, pattern="brushed")
    m.part("Hub", shaft(0, 0, 0, 6, 12), "Alloy")
    m.part("Rod", box(0, 0, -40, 3, 4, 68), "Alloy")
    m.part("Magnet", shaft(1.5, 0, -88, 11, 11), "Magnet")
    m.part("Cap", shaft(0, 0, -88, 14., 14)-shaft(3, 0, -88, 11, 14), "Enamel")
    m.convex_collider("Hub", shaft(0, 0, 0, 6, 12), "Alloy")
    m.collider("Rod", (0, 0, -40), (3, 4, 68), "Alloy")
    m.convex_collider("Bob", shaft(0, 0, -88, 14, 14), "Enamel")
    m.frame("Pole", (0, 0, -88))
    smooth_turns(m, "Magnet", "Cap", "Hub")
    m.export(NOTES, STOCK)
    a = Assembly("magnetic_finder", "Finder")
    grip = a.body("Handle")
    pendulum = a.body("Pendulum", (0, 0, 127))
    a.bearing("Swing", grip, pendulum, "X", (0, 0, 127), (-44, 44), angular=True, damping=.00125)
    a.save(NOTES, STOCK)


def crayon():
    m = Model("layout_crayon", "RedCrayon")
    m.material("Wax", rgb("dd1b20"), .75, 0., 935., (.49, .32), .01)
    m.material("Jacket", rgb("d03b26"), .62, 0., 960., (.75, .56), .04)
    m.material("Paper", rgb("ffefd2"), .67, 0., 960., (.58, .45))
    m.finish(["Wax", "Jacket", "Paper"], tile_mm=46)
    m.part("Sleeve", plate(-4, 0, 0, 108, 23, 22, 4, 1.2), "Jacket")
    m.collider("Sleeve", (-4, 0, 0), (107, 23, 22), "Jacket")
    end = place(disk(0, 0, 3, 8, 6), (50, 0, 0), "x")
    core = end + (shaft(59, 0, 0, 4., 8)+shaft(55.5, 0, 0, 8, 1.)).hull()
    m.part("Tip", core, "Wax")
    m.convex_collider("Tip", core, "Wax")
    m.detail("Bands", union(box(x, 0, 11.07, 3, 19, .14) for x in (-47., 40.)), "Paper")
    m.detail("Print", place(text_solid("MARK", 8, .12), (0, 0, 11), "z"), "Paper")
    m.frame("Point", (63, 0, 0))
    smooth_turns(m, "Tip")
    m.export(["Flat paper-wrapped wax lumber crayon. Only the exposed tip transfers colour.", ESTIMATES], STOCK)

    m = Model("crayon_rest", "Cradle")
    m.material("Beech", rgb("ce9e61"), .56, 0., 705., (.5, .4))
    m.material("Rubber", *MATERIALS["Rubber"])
    m.finish(["Beech"], pattern="wood", tile_mm=132)
    m.part("Base", plate(0, 0, 12, 126, 62, 20, 9, 1.6), "Beech")
    m.collider("Base", (0, 0, 12), (124, 60, 20), "Beech")
    for i, x in enumerate((-42, 42)):
        m.part(f"Foot{i}", plate(x, 0, 1, 27, 58, 2, 6, .4), "Rubber")
        m.collider(f"Foot{i}", (x, 0, 1), (26, 56, 2), "Rubber")
        m.part(f"Block{i}", plate(x, 0, 34.5, 17, 55, 25, 3, .8), "Beech")
        m.collider(f"Block{i}", (x, 0, 34.5), (17, 55, 25), "Beech")
        for j, s in enumerate((-1, 1)):
            name = f"Cheek{i}{j}"
            m.part(name, plate(x, 20*s, 50, 17, 11, 6, 1.5, .7), "Beech")
            m.collider(name, (x, 20*s, 50), (17, 11, 6), "Beech")
    m.frame("Seat", (0, 0, 58))
    m.export(["A wooden pen cradle. Centre cutout leaves room to pick up the crayon.", ESTIMATES], [BEECH])


def build():
    panel()
    detector()
    crayon()


if __name__ == "__main__":
    build()
