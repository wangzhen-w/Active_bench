"""Worktop stock, a lined job tray and a double-sided craft mat. All dimensions in mm."""

import numpy as np

from .craft import BEECH, ESTIMATES, rgb, smooth_turns, text_solid
from .model import Model, Manifold, box, plate

PMMA = "https://www.plexiglas.de/files/plexiglas-content/pdf/technische-informationen/222-7-PLEXIGLAS-Resist-EN.pdf#page=2"


def blank(thickness):
    m = Model(f"acrylic_blank/{thickness}", "Blank")
    m.material("Opal", rgb("EFEEE8"), 0.27, 0.0, 1180.0, (0.32, 0.245), bounce=0.02)
    m.finish(["Opal"], pattern="acrylic", tile_mm=78.0, seed=7741)
    m.part("Stock", plate(0, 0, 0, 120.0, 75.0, thickness, 0.56, 0.105), "Opal")
    m.collider("Stock", (0.0, 0.0, 0.0), (120.0, 75.0, thickness), "Opal")
    smooth_turns(m, "Stock")
    m.export(
        [
            ESTIMATES,
            "Opaque cast PMMA, deburred edges. The small chamfer is omitted from the contacts.",
            "Rigid stock with dry friction. Static cling, bending and any protective film are omitted.",
        ],
        [PMMA],
    )


def mat():
    m = Model("cutting_mat", "Mat")
    m.material("Vinyl", rgb("225B59"), 0.71, 0.0, 1270.0, (0.8, 0.65), bounce=0.015)
    m.material("Backing", rgb("254343"), 0.75, 0.0, 1260.0, (0.79, 0.66), bounce=0.02)
    m.coating("Print", rgb("9BC4B8"), 0.69)
    m.coating("HalfTone", rgb("4B8883"), 0.66)
    m.coating("Score", rgb("366460"), 0.67)
    m.finish(["Vinyl", "Backing"], tile_mm=104, seed=596)
    for label, z in [("Backing", 1.0), ("Vinyl", 3.0)]:
        m.part(label, plate(0.0, 0.0, z, 280.0, 400.0, 2.0, 5.0, 0.24), label)
        m.collider(label, [0.0, 0.0, z], [280.0, 400.0, 2.0], label)
    # A centimetre grid. The two directions have separate, very thin printed films.
    for major in [True, False]:
        w = 0.55 if major else 0.285
        mat = "Print" if major else "HalfTone"
        lines = [
            box(x, 0.0, 4.01, w, 360.0 + w, 0.02)
            for x in range(-120, 121, 10)
            if (x % 50 == 0 or abs(x) == 120) == major
        ]
        lines += [
            box(0.0, y, 4.03, 240.0 + w, w, 0.02)
            for y in range(-180, 181, 10)
            if (y % 50 == 0 or abs(y) == 180) == major
        ]
        m.detail(mat, Manifold.compose(lines), mat, angle=0)
    ticks, labels = [], []
    for i in range(181):
        length = 4.3 if i % 5 == 0 else 1.9
        y = 180.0 - 2 * i
        ticks.append(box(-120.0 - length / 2, y, 4.01, length, 0.4 if i % 5 == 0 else 0.23, 0.02))
        if i % 10 == 0:
            labels.append(
                text_solid(str(i // 5), 3.6, 0.02).rotate((0, 0, -90)).translate((-129.0, y, 4.0))
            )
    labels.append(
        text_solid("CUTTING MAT     /     28 X 40 CM", 4.1, 0.02)
        .rotate((0, 0, -90))
        .translate((130.0, -129.0, 4.0))
    )
    m.detail("Ruler", Manifold.compose(ticks + labels), "Print", angle=0)
    rng = np.random.default_rng(3415)
    marks = []
    for _ in range(36):
        x, y = rng.uniform([-80.0, -135.0], [80.0, 135.0])
        angle = rng.normal(0, 3.5) + rng.choice((0, 90))
        line = box(0, 0, 0, rng.uniform(15.0, 70.0), rng.uniform(0.14, 0.33), 0.013)
        marks.append(line.rotate((0, 0, angle)).translate((x, y, 4.065)))
    m.detail("Scoring", Manifold.compose(marks), "Score", angle=0)
    m.export(
        [ESTIMATES, "Two bonded layers of flexible vinyl are treated as a single heavy rubber-backed pad."],
        [],
    )


def tray():
    m = Model("engraving_tray", "Tray")
    m.material("Beech", rgb("B88050"), 0.45, 0.0, 705.0, (0.43, 0.31))
    m.material("Felt", rgb("D69D30"), 0.87, 0.0, 340.0, (0.72, 0.55), bounce=0.015)
    m.coating("Burn", rgb("6B4226"), 0.67)
    m.finish(["Beech"], tile_mm=164, pattern="wood")
    m.finish(["Felt"], tile_mm=34, pattern="paper")
    m.part("Base", plate(0, 0, 3.0, 173.0, 135.0, 6.0, 7.0, 0.8), "Beech")
    m.collider("Base", (0, 0, 3.0), (173.0, 135.0, 6.0), "Beech")
    m.part("Liner", plate(0, 0, 7.0, 148.0, 119.0, 2.0, 3.5, 0.32), "Felt")
    m.collider("Liner", (0, 0, 7.0), (148.0, 119.0, 2.0), "Felt")
    rail = plate(0, 0, 11.0, 173.0, 135.0, 10.0, 7.0, 0.8) - plate(0.0, 0.0, 11.0, 149.0, 120.0, 16.0, 4.0)
    m.part("Rail", rail, "Beech")
    for i, s in enumerate((-1.0, 1.0)):
        m.collider("End" + str(i), [s * 80.5, 0.0, 11.0], [12.0, 120.0, 10.0], "Beech")
        m.collider("Side" + str(i), [0.0, s * 63.75, 11.0], [173.0, 7.5, 10.0], "Beech")
    m.detail(
        "Engraving",
        text_solid("ENGRAVING", 5.2, 0.035).rotate((0, 0, -90)).translate((-80.0, 0, 16.0)),
        "Burn",
        angle=0,
    )
    smooth_turns(m, "Base", "Rail", "Liner")
    m.export(
        [
            ESTIMATES,
            "Beech job tray with a replaceable felt liner. The rim is represented by four contact rails.",
        ],
        [BEECH],
    )


def build():
    for height in (3, 6):
        blank(height)
    mat()
    tray()


if __name__ == "__main__":
    build()
