"""Two flush registers, a curved deflector and a receipt caught in a spring clip."""

import numpy as np
from manifold3d import CrossSection, FillRule

from .craft import ABS, BEECH, ESTIMATES, rgb, text_solid
from .instrument_parts import Assembly, MATERIALS, STOCK
from .model import Model, box, plate, union
from .trim import place, screws

NOTES = [
    "Original register and snap-on deflector dimensions. The space below both grilles is dark.",
    "Both rectangular openings have the same finish. The collars and ducts below the floor are omitted.",
    "The folded shop receipt has two light paper sections. Fold elasticity and loss are estimates.",
    "Its printed face has negligible mass. The spring clip is modelled closed.",
    ESTIMATES,
]


def registers():
    m = Model("floor_registers", "Registers")
    m.material("Oak", rgb("b17f5a"), .61, .0, 690., (.5, .4))
    m.material("Cream", rgb("d4d5ca"), .44, .13, 2700., (.48, .33))
    for mat in ("Rubber", "Ink", "Steel", "Charcoal"):
        m.material(mat, *MATERIALS[mat])
    m.finish(["Oak"], pattern="wood", tile_mm=183)
    m.finish(["Cream", "Charcoal"], pattern="powder", tile_mm=77)
    m.part("Pads", union(plate(x, y, 1.5, 29, 37, 3, 5, .4) for x in (-66, 66) for y in (-156, 156)), "Rubber")
    for i, (x, y) in enumerate((x, y) for x in (-66, 66) for y in (-156, 156)):
        m.collider(f"Foot{i}", (x, y, 1.5), (28, 36, 3), "Rubber")
    floor = plate(0, 0, 16, 192, 388, 26, 6, 1)
    for i, y in enumerate((-90, 90)):
        floor -= box(0, y, 23, 88, 124, 40)
        frame = plate(0, y, 31, 116, 152, 4, 5, .7)-box(0, y, 31, 88, 124, 10)
        m.part(f"Flange{i}", frame, "Cream")
        m.part(f"Liner{i}", box(0, y, 5, 88, 124, 4), "Ink")
        m.collider(f"Liner{i}", (0, y, 5), (88, 124, 4), "Ink")
        m.frame(f"Vent{i}", (0, y, 33))
        for j, sign in enumerate((-1, 1)):
            m.collider(f"Long{i}{j}", (51*sign, y, 31), (14, 150, 4), "Cream")
            m.collider(f"Short{i}{j}", (0, y+69*sign, 31), (88, 14, 4), "Cream")
        screws(m, f"Fasteners{i}", [(x, y+d, 33) for x in (-50, 50) for d in (-67, 67)],
               "Steel", "Charcoal", radius=2.8)
        m.part(f"Bridge{i}", union(box(0, y+d, 18, 88, 4, 4) for d in (-40, 40)), "Charcoal")
        for j, d in enumerate((-40, 40)):
            m.collider(f"Bridge{i}{j}", (0, y+d, 18), (88, 4, 4), "Charcoal")
        slats = []
        for j, x in enumerate(range(-40, 41, 10)):
            slats.append(plate(x, y, 26, 4, 124, 12, .8, .5))
            m.collider(f"Louvre{i}_{j}", (x, y, 26), (4, 124, 12), "Cream")
        m.part(f"Louvres{i}", union(slats), "Cream")
    m.part("Floor", floor, "Oak")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"FloorEdge{i}", (70*sign, 0, 16), (52, 386, 26), "Oak")
        m.collider(f"FloorEnd{i}", (0, 173*sign, 16), (88, 42, 26), "Oak")
    m.collider("FloorCentre", (0, 0, 16), (88, 56, 26), "Oak")
    m.detail("Boards", union(box(x, 0, 29, .65, 386, .08) for x in (-72, 72)), "Charcoal")
    m.export(NOTES, STOCK+[BEECH])


def deflector():
    m = Model("vent_deflector", "Deflector")
    m.material("Teal", rgb("428a8e"), .45, .025, 1040., (.52, .42))
    for mat in ("Rubber", "Ivory"):
        m.material(mat, *MATERIALS[mat])
    m.finish(["Ivory", "Teal"], tile_mm=78)
    # A rolled bend joining the back of the hood to its overhead lip.
    t = np.linspace(np.pi, np.pi/2, 7)
    arc = np.stack([np.cos(t), np.sin(t)], axis=1)
    outer = np.array([-1., 3.])+arc*51.
    inner = np.array([-1., 3.])+arc*49.
    band = CrossSection([np.vstack((outer, inner[::-1]))], FillRule.EvenOdd)
    m.part("Bend", band.extrude(134).rotate((90, 0, 0)).translate((0, 67, 0)), "Teal")
    for i, (a, b) in enumerate(zip(outer[:-1], outer[1:])):
        x, z = (a+b)/2-arc[i:i+2].mean(axis=0)
        angle = -np.degrees(np.arctan2(*(b-a)[::-1]))
        m.collider(f"Bend{i}", (x, 0, z), (np.linalg.norm(b-a), 134, 2), "Teal", angles=(0, angle, 0))
    m.part("Visor", box(25.5, 0, 53, 53, 134, 2), "Teal")
    m.collider("Visor", (25.5, 0, 53), (53, 134, 2), "Teal")
    cheek = CrossSection([np.vstack((outer, [[52., 54.], [52., 3.]]))], FillRule.EvenOdd)
    for i, sign in enumerate((-1, 1)):
        side = cheek.extrude(2).rotate((90, 0, 0)).translate((0, 68*sign+1, 0))
        m.part(f"Cheek{i}", side, "Teal")
        m.convex_collider(f"Cheek{i}", side, "Teal")
        m.part(f"Foot{i}", plate(0, 68*sign, 1.5, 88, 10, 3, 2, .4), "Rubber")
        m.collider(f"Foot{i}", (0, 68*sign, 1.5), (87, 10, 3), "Rubber")
    m.part("Handle", plate(10, 0, 71, 30, 23, 34, 5, 1.6), "Ivory")
    m.collider("Handle", (10, 0, 71), (29, 23, 34), "Ivory")
    m.detail("Ribs", union(box(10, y, z, 17, .52, 1.) for y in (-11.5, 11.5) for z in (66, 70, 74, 78)), "Teal")
    m.export(NOTES, [ABS])


def receipt():
    m = Model("clipped_receipt/Clip", "Clip")
    for mat in ("Amber", "Rubber", "Steel", "Ink"):
        m.material(mat, *MATERIALS[mat])
    m.finish(["Amber"], tile_mm=33)
    for name, centre, dim, radius, mat in (
            ("Pad", (-2, 0, 1.5), (50, 32, 3), 5, "Rubber"),
            ("LowerJaw", (-2, 0, 8), (50, 32, 10), 5, "Amber"),
            ("UpperJaw", (-2, 0, 18), (50, 32, 10), 5, "Amber"),
            ("Tail", (-6, 0, 36), (31, 24, 26), 3, "Amber")):
        m.part(name, plate(*centre, *dim, radius, .65), mat)
        m.collider(name, centre, dim, mat)
    m.detail("Stripes", union(box(-6, y, z, 18, .5, 1) for y in (-12, 12) for z in range(31, 46, 4)), "Rubber")
    screws(m, "AxleA", [(2, -16, 13)], "Steel", "Ink", side="-y", radius=4.1)
    screws(m, "AxleB", [(2, 16, 13)], "Steel", "Ink", side="y", radius=4.1)
    m.export(NOTES, STOCK+[ABS])
    for name in ("Paper", "End"):
        m = Model("clipped_receipt/"+name, name)
        m.material("Paper", rgb("fffbed"), .89, 0., 570., (.47, .32))
        m.material("Type", rgb("373946"), .74, 0., 1020.)
        m.finish(["Paper"], tile_mm=57, pattern="powder")
        m.part("Slip", box(23, 0, 0, 46, 57, .16), "Paper")
        m.collider("Slip", (23, 0, 0), (45.9, 56.9, .16), "Paper")
        if name == "Paper":
            lines = (("CORNER SHOP", 9, 3.8), ("Milk       2.40", 23, 2.7), ("Bread      1.65", 30, 2.7),
                     ("Cereal     3.50", 37, 2.7))
        else:
            lines = (("TOTAL  7.55", 11, 4.), ("THANK YOU", 37, 2.8))
            m.detail("Bars", union(box(24.5, -17+j*1.55, .09, 10, .25+.23*(j % 4), .02)
                                   for j in range(23)), "Type")
        m.detail("Print", union(place(text_solid(line, h, .025), (x, 0, .08), roll=-90.)
                                for line, x, h in lines), "Type")
        m.export(NOTES, STOCK)
    a = Assembly("clipped_receipt", "Receipt")
    root = a.body("Clip")
    paper = a.body("Paper", (23, 0, 13))
    tip = a.body("End", (69, 0, 13))
    a.bearing("Fold", root, paper, "Y", (23, 0, 13), (-60, 65), angular=True, stiffness=.00064, damping=.000037)
    a.bearing("Curl", paper, tip, "Y", (46, 0, 0), (-49, 49), angular=True, stiffness=.00045, damping=.000021)
    a.save(NOTES, STOCK)


def build():
    registers()
    deflector()
    receipt()


if __name__ == "__main__":
    build()
