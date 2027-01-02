"""A monthly desk pad, tear-off jotter and three matching roller paint pens."""

from .craft import ABS, ESTIMATES, STEEL, disk, footpads, lathe, rgb, rubber, smooth_turns, text_solid
from .model import Model, box, plate, union
from .trim import place


def pen():
    m = Model("roller_marker", "Marker")
    m.material("Stone", rgb("deded7"), .49, 0, 735, (.71, .55))
    m.material("Grip", rgb("29424d"), .61, 0, 1020, (.93, .76))
    m.material("Nickel", rgb("adb2b9"), .27, .86, 7300, (.25, .18))
    m.material("Ball", rgb("8a8785"), .34, .77, 7400, (.16, .10), .01, spring=(760., 1.6))
    m.finish(["Stone", "Grip"], tile_mm=34)
    m.finish(["Nickel", "Ball"], tile_mm=31, pattern="brushed")
    m.part("Ball", lathe([(0, 0), (.69, .15), (1.3, .66), (1.6, 1.6), (1.6, 2.5), (0, 2.5)]), "Ball")
    m.capsule_collider("Ball", (0, 0, 1.8), 1.6, .4, "Ball", axis="Z", contact_offset_mm=.28)
    nose = lathe([(0, 2.5), (2.1, 2.5), (3., 4.3), (3., 7.), (5.2, 9.), (5.2, 14), (0, 14)])
    m.part("Nose", nose, "Nickel")
    m.convex_collider("Nose", nose, "Nickel", cook_scale=20.)
    for name, low, high, w, r, material in (
        ("Sleeve", 14, 40, 19.5, 5., "Stone"),
        ("Grip", 40, 83, 20., 5., "Grip"),
        ("Barrel", 83, 102, 19.7, 5., "Stone"),
        ("End", 102, 107, 20., 5., "Grip"),
    ):
        shape = plate(0, 0, (low+high)/2, w, w, high-low, r, .32)
        m.part(name, shape, material)
        m.convex_collider(name, shape, material, cook_scale=6.)
    # Each barrel can take any refill. Only the deposited ink identifies its colour.
    for sign in (1, -1):
        for d in (-1, 1):
            ribs = union(box(sign*10, d*2., z, .42, 3., .58) for z in range(45, 81, 3))
            m.detail(f"Ribs{sign+1}{d+1}", ribs, "Grip")
    m.detail("Size", text_solid("3.0", 3.2).translate((0, 0, 107.02)), "Stone")
    for k in range(4):
        mark = place(text_solid("ROLL", 2.8, .11), (-9.85, 0, 92.5), "-x", 90.)
        m.detail(f"Print{k}", mark.rotate((0, 0, 90*k)), "Grip")
    smooth_turns(m, "Ball", "Nose", "Sleeve", "Grip", "Barrel", "End")
    m.export([
        "Refillable marker, rounded square grip and 3 mm wide roller. Barrel density includes reservoir and air.",
        "A compliant point approximates axial spring travel. The exposed ball has the same steel finish on all three pens.",
        "Ink transfer is local to ball contact on paper. Rolling friction is represented by low sliding friction.",
        ESTIMATES,
    ], [ABS, STEEL])


def rack():
    m = Model("pen_organizer", "Organizer")
    m.material("Teal", rgb("387a79"), .47, 0., 1060, (.42, .34))
    m.material("Trim", rgb("e0b269"), .39, .71, 3800)
    rubber(m)
    m.finish(["Teal", "Rubber"], tile_mm=50)
    m.finish(["Trim"], tile_mm=24, pattern="brushed")
    footpads(m, 94, 18, (20., 9., 2.))
    bottom = plate(0, 0, 3, 226, 56, 2, 9, .55)
    m.part("Base", bottom, "Teal")
    m.collider("Base", (0, 0, 3), (222, 52, 2), "Teal")
    tray = plate(0, 0, 12.5, 226, 56, 17., 9, .65)
    holes = (-82, 0, 82)
    for x in holes:
        tray -= plate(x, 0, 12.5, 13, 13, 19, 1.1)
    m.part("Deck", tray, "Teal")
    m.detail("Inlay", plate(0, 0, 12.5, 226.25, 56.25, 1.65, 9.12) -
             plate(0, 0, 12.5, 225.7, 55.7, 2., 8.9), "Trim")
    for s, sign in enumerate((-1, 1)):
        m.collider(f"Rail{s}", (0, sign*17.2, 12.5), (218, 21.4, 17), "Teal")
    for i, (a, b) in enumerate(zip((-113, -75.5, 6.5, 88.5), (-88.5, -6.5, 75.5, 113))):
        m.collider(f"Seat{i}", ((a+b)/2, 0, 12.5), (b-a, 13., 17), "Teal")
    for i, x in enumerate(holes):
        body = plate(x, 0, 32, 29, 29, 22, 5, .9) - plate(x, 0, 32, 22.8, 22.8, 24, 2)
        m.part(f"Socket{i}", body, "Teal")
        for s, sign in enumerate((-1., 1.)):
            m.collider(f"Socket{i}X{s}", (x+sign*12.95, 0, 32), (3.1, 23, 22), "Teal")
            m.collider(f"Socket{i}Y{s}", (x, sign*12.95, 32), (23., 3.1, 22), "Teal")
        m.frame(f"Well{i}", (x, 0, 7))
    m.export([
        "Three open sockets. Flat shoulders rest on the tray, with room under each roller point.",
        ESTIMATES,
    ], [ABS])


def paper(name, width, height, top):
    m = Model(name, "Pad")
    m.material("Linen", rgb("243d4c"), .67, 0., 1150, (.52, .45))
    m.material("Paper", rgb("f5f1dc" if name == "month_planner" else "fff0aa"), .88, 0., 780, (.43, .35))
    m.material("Rules", rgb("9ba9aa"), .82, 0., 780)
    m.material("Type", rgb("172f40"), .81, 0., 780)
    m.material("Header", rgb("008280"), .71, 0., 780)
    m.material("Weekend", rgb("ab4532"), .82, 0., 780)
    rubber(m)
    m.finish(["Paper"], tile_mm=95, pattern="paper")
    m.finish(["Linen", "Rubber"], tile_mm=70)
    footpads(m, height/2-14, width/2-14)
    m.part("Cover", plate(0, 0, 4, height+7, width+7, 4, 4, .45), "Linen")
    m.collider("Cover", (0, 0, 4), (height+4, width+4, 4), "Linen")
    m.part("Pages", box(0, 0, (top+6)/2, height, width, top-6), "Paper")
    m.collider("Pages", (0, 0, (top+6)/2), (height, width, top-6), "Paper", contact_offset_mm=.17)
    for i, sign in enumerate((-1, 1)):
        m.detail(f"PageEdges{i}", union(box(0, sign*width/2, z, height-.1, .05, .093)
                                         for z in range(7, top)), "Rules")
    m.frame("Sheet", (0., 0., top))
    for colour, ink in (("red", "bb0727"), ("blue", "0a3ce0"), ("green", "007635")):
        m.coating(colour, rgb(ink), .78)
    return m


def calendar():
    m = paper("month_planner", 310, 262, 14)
    # +X is the top of the page. Work rightwards towards -Y.
    def lettering(text, x, y, size):
        return text_solid(text, size, .044).rotate((0, 0, -90)).translate((x, y, 14))

    rules = [box(80-40*i, 0, 14.022, .6, 294., .044) for i in range(6)]
    rules += [box(-20., 147-42*k, 14.022, 200., .53, .044) for k in range(8)]
    m.detail("Grid", union(rules), "Rules")
    m.detail("Month", lettering("JUNE", 112, 117, 12), "Header")
    m.detail("Year", lettering("2026", 112, -127, 8.8), "Type")
    m.detail("Accent", box(101, 0, 14.022, 1.35, 294, .044), "Header")
    labels = [[], []]
    for k, label in enumerate(("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")):
        labels[k >= 5].append(lettering(label, 91., 126-42*k, 5.5))
    for day in range(1, 31):
        i, j = divmod(day-1, 7)
        x, y = 60-40*i, 126-42*j
        labels[j >= 5].append(lettering(str(day), x, y, 8.))
        m.frame(f"Day{day}", (x, y, 14))
    m.detail("Dates", union(labels[0]), "Type")
    m.detail("Weekends", union(labels[1]), "Weekend")
    m.export([
        "Original June 2026 page on a linen-backed desk planner. Print stands 0.044 mm above the page.",
        "The bound sheets have one collision face and use an estimated bulk paper density.",
        ESTIMATES,
    ], [ABS])
    p = paper("canary_jotter", 78, 109, 16)
    p.detail("Rule", box(39, 0, 16.02, .54, 66, .04), "Header")
    p.detail("Heading", text_solid("NOTES", 4., .04).rotate((0, 0, -90)).translate((46, 22, 16)), "Type")
    p.export(["Small yellow scratch pad resting on a rubber-backed cover.", ESTIMATES], [ABS])


def build():
    pen()
    rack()
    calendar()


if __name__ == "__main__":
    build()
