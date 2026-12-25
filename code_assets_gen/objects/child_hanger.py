"""Two rigid children's clothes hangers. The frame and hook remain open in collision."""

import math

import numpy as np
from pxr import UsdGeom

from .craft import ESTIMATES, rgb, smooth_turns
from .model import Manifold, Model, box, union

RADIUS = 3.6


def centreline():
    shoulders = [
        (0, 0),
        (-110, -72),
        (-114, -77),
        (-113, -81),
        (-108, -83),
        (108, -83),
        (113, -81),
        (114, -77),
        (110, -72),
        (0, 0),
    ]
    neck = [(-1, 11), (-11, 12)]
    hook = [(21.0 * np.cos(a), 27.0 + 21.0 * np.sin(a)) for a in np.radians(np.linspace(205.0, -15.0, 21))]
    return np.array([[x, y, 0.0] for x, y in shoulders + neck + hook])


def hanger(colour, tint):
    m = Model("child_hanger/" + colour, "Hanger")
    m.material("Resin", rgb(tint), 0.41, 0.0, 945, (0.38, 0.31), bounce=0.03)
    m.finish(["Resin"], tile_mm=61.0, seed=26)
    knots = centreline()
    ends = [Manifold.sphere(RADIUS, 20).translate(v) for v in knots]
    rods = []
    for i, (a, b) in enumerate(zip(knots, knots[1:])):
        rods.append(Manifold.batch_hull(ends[i : i + 2]))
        name = f"Rod{i}"
        m.capsule_collider(name, (a + b) * 0.5, RADIUS, np.linalg.norm(b - a), "Resin")
        prim = m.geometry.GetPrimAtPath(m.root + "/Collision/" + name)
        d = b - a
        UsdGeom.Xformable(prim).AddRotateZOp().Set(math.degrees(math.atan2(d[1], d[0])))
    # A short molded web stiffens the junction where the hook meets both shoulders.
    gusset = Manifold.batch_hull(
        [box(x, y, 0.0, 1.0, 1.0, 4.0) for x, y in [(0.0, 0.5), (-15.0, -9.2), (15.0, -9.2)]]
    )
    m.part("Frame", union([*rods, gusset]), "Resin")
    m.convex_collider("Web", gusset, "Resin")
    smooth_turns(m, "Frame", angle=40)
    # Raised anti-slip ribs on both shoulders.
    for s in (-1, 1):
        axis = np.array([110.0 * s, -72.0, 0.0])
        contour = []
        for t in np.linspace(0.59, 0.70, 6):
            rib = Manifold.cylinder(0.76, RADIUS + 0.225, circular_segments=20, center=True)
            contour.append(
                rib.rotate((0.0, 90.0, math.degrees(math.atan2(-72.0, s * 110.0)))).translate(t * axis)
            )
        m.detail("Grip" + str(s + 1), Manifold.compose(contour), "Resin")
    m.frame("Bar", [0.0, -83.0, 0.0])
    m.frame("Tip", knots[-1])
    m.export(
        [
            ESTIMATES,
            "One-piece 235 mm children's hanger with a 7.2 mm section. Rigid polypropylene approximation.",
            "The hook, rail and shoulders use individual capsule collisions. The fine grip ribs are visual only.",
            "No elastic spreading or inter-object latch. Both frames settle and move under gravity and contact.",
        ],
        [],
    )


def build():
    for colour, tint in [("orange", "E57027"), ("teal", "178484")]:
        hanger(colour, tint)


if __name__ == "__main__":
    build()
