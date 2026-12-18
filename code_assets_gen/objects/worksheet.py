"""Original A5 geometry exercises with pen strokes on a clipboard."""

from math import atan2, degrees, hypot

from .craft import ABS, ESTIMATES, STEEL, disk, text_solid
from .instrument_parts import MATERIALS
from .model import Model, box, plate, union


def line(a, b, width=.5):
    x, y = a
    dx, dy = b[0]-x, b[1]-y
    angle = degrees(atan2(dy, dx))
    return (box(0, 0, .025, hypot(dx, dy), width, .05)
            .rotate((0, 0, angle)).translate((x+dx/2, y+dy/2, 0)))


def stroke(points, width=.78):
    segments = [line(a, b, width) for a, b in zip(points, points[1:])]
    return union(segments+[disk(x, y, .025, width/2, .05, 10) for x, y in points])


def title(x, y, text, height=3.3):
    return text_solid(text, height, .05).translate((x, y, 0))


def print_sheet(m):
    # The drawing uses the usual horizontal-right, vertical-up paper coordinates.
    border = [line((-63, v), (63, v), .36) for v in (66, 10, -42, -91)]
    for y in (27, -23, -73):
        border.extend([line((5, y), (61, y), .28), line((5, y-8), (61, y-8), .28)])
    drawings = [
        stroke([(-53, 41), (-53, 19), (-17, 19), (-53, 41)]),
        stroke([(-53, 23), (-49, 23), (-49, 19)], .45),
        stroke([(-56, -17), (-45, -34), (-15, -34), (-26, -17), (-56, -17)]),
        stroke([(-45, -17), (-45, -34)], .4),
        disk(-35, -70, .025, 13, .05, 60) - disk(-35, -70, .025, 12.2, .1, 60),
        disk(-35, -70, .025, .95, .05), line((-35, -70), (-22, -70), .55),
        title(-28, 80, "GEOMETRY", 7.2), title(44, 87, "PRACTICE   04", 3.2),
    ]
    letters = [
        title(-13, 56, "1     Find the area of the triangle.", 4.2),
        title(-14, 0, "2     Calculate the shaded area.", 4.2),
        title(-18, -52, "3     Find the circumference.", 4.2),
        title(-58, 29, "6"), title(-35, 14.5, "8"), title(-42, -26, "5"),
        title(-30, -38, "12"), title(-29, -65, "3"), title(34, 77, "Name", 3.2),
    ]
    # Hand-plotted blue ballpoint answers with irregular baselines.
    ink = [
        [(7, 34), (9, 36), (12, 36), (13, 34), (7, 29), (13, 29)],
        [(18, 36), (15, 31), (21, 31.5)], [(20, 34), (19, 28.5)],
        [(7, -15), (6, -18.5), (9, -17.4), (12, -18), (11, -21), (7, -21.2)],
        [(7, -15), (12, -15)], [(16, -18), (19, -21.4)], [(19, -18), (16, -21.4)],
        [(24, -16.5), (26, -15), (25, -21)], [(30, -16), (33, -15), (35, -17), (29, -21), (35, -21)],
        [(40, -17.5), (45, -17.5)], [(40, -19.7), (45, -19.7)],
        [(53, -14.8), (50, -17), (49, -20), (52, -21.6), (54, -20), (53, -18), (50, -18)],
        [(58, -15), (56, -19), (57, -21), (60, -21), (62, -17), (61, -15), (58, -15)],
        [(10, -63), (7, -66), (6, -70), (9, -71), (12, -69), (11, -67), (7, -67)],
        [(15, -66), (24, -66)], [(18, -66), (16, -70.5)], [(22, -66), (21, -70), (23, -70.1)],
        [(42, 74), (44, 81), (46, 76), (50, 81), (49, 74)],
        [(52, 77), (51, 74), (53, 74)], [(52, 79), (52, 79.2)],
        [(58, 77), (55, 77), (54, 74), (56, 74), (58, 77), (58, 74), (60, 74.5)],
    ]
    shaded = [line((-54+i, -18), (-44+i, -33), .31) for i in range(0, 29, 3)]
    for name, parts in (("Rules", border+shaded), ("Teal", drawings), ("Ink", letters),
                        ("Blue", [stroke(points) for points in ink])):
        m.part(name, union(parts).rotate((0, 0, -90)).translate((0, 0, 5.36)), name)


def build():
    m = Model("homework_clipboard", "HomeworkClipboard")
    m.material("Navy", (.027, .064, .113), .49, .04, 1040, (.48, .36))
    m.material("Paper", (.51, .514, .502), .92, 0, 820, (.51, .38))
    m.material("Teal", (.003, .075, .073), .83, 0, 1040)
    m.material("Rules", (.14, .235, .23), .84, 0, 1040)
    m.material("Blue", (.009, .026, .268), .72, 0, 1040)
    m.material("Ink", (.006, .009, .013), .95, 0, 1040)
    for mat in ("Steel", "Rubber"):
        m.material(mat, *MATERIALS[mat])
    m.finish(["Navy"], tile_mm=35)
    m.finish(["Steel"], tile_mm=31, pattern="brushed")
    board = plate(-5, 0, 2.5, 238, 166, 5, 8, .9)
    m.part("Board", board, "Navy")
    m.convex_collider("Board", board, "Navy")
    sheets = box(0, 0, 5.18, 210, 148, .36)
    m.part("Notebook", sheets, "Paper")
    m.collider("Notebook", (0, 0, 5.18), (210, 148, .36), "Paper")
    print_sheet(m)
    # The clip is closed at the near margin. The returned steel edge can
    # take a push without putting the fingertips in the photographed area.
    lip = plate(-99, 0, 6.36, 5, 58, 2, 1.4)
    m.part("Lip", lip, "Rubber")
    m.convex_collider("Lip", lip, "Rubber")
    arch = plate(-110, 0, 8, 27, 60, 1.28, 3)
    handle = plate(-116, 0, 15.32, 14, 48, 13.36, 3)
    hinge = handle - plate(-115, 0, 15.32, 13, 53, 10.72, 2)
    m.part("Clip", arch+hinge, "Steel")
    m.part("Pads", union(disk(-116, y, 6.18, 3.5, 2.36) for y in (-24, 24)), "Navy")
    m.convex_collider("Spring", arch, "Steel")
    m.convex_collider("Handle", handle, "Steel")
    m.frame("Sheet", (0, 0, 5.41))
    m.frame("Edge", (-123, 0, 14))
    m.export([
        "Three A5 sheets on a 5 mm clipboard. The stack, printed ink and clip are bonded for this task.",
        "Assumed paper bulk density 820 kg/m³. Raised type is exaggerated to 0.05 mm for rendering.",
        "The clip uses a closed contact hull. The sheets have one collision face.", ESTIMATES,
    ], [ABS, STEEL])


if __name__ == "__main__":
    build()
