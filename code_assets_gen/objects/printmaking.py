"""Fine cuts laid over solid colour blocks on the framed paper prints."""

from math import atan2, degrees, hypot

from manifold3d import CrossSection, FillRule

from .trim import place


def polygon(*points):
    return CrossSection([points], FillRule.EvenOdd)


def oval(x, y, a, b):
    return CrossSection.circle(1., circular_segments=36).scale((a, b)).translate((x, y))


def stroke(width, *points):
    """Straight, slightly overlapping cuts made with the same gouge."""
    mark = CrossSection()
    for (x, y), (u, v) in zip(points, points[1:]):
        bar = CrossSection.square((hypot(u-x, v-y)+.24*width, width), True)
        mark += bar.rotate(degrees(atan2(v-y, u-x))).translate(((x+u)*.5, (y+v)*.5))
    return mark


def overprint(m, layers, size, *, x=0., group=""):
    """Keep ink on the exposed face. Register the cuts to the same paper as the original inks."""
    canvas = CrossSection.square(size, True)
    plates = {}
    for ink, marks in reversed(layers):
        exposed = canvas ^ marks
        if not exposed.is_empty():
            plates[ink] = plates.get(ink, CrossSection()) + exposed
            canvas -= marks
    for name, plate in plates.items():
        skin = place(plate.extrude(.062), (x, 0, 0), "-x")
        m.detail(name+"Overprint", skin, name, group, angle=0)
