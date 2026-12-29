"""An inverted plant dolly with four independent, unpowered two-axis casters."""

import numpy as np

from .craft import ABS, BEECH, ESTIMATES, STEEL, disk, lathe, rgb, smooth_turns, text_solid
from .instrument_parts import Assembly
from .model import Manifold, Model, box, plate

# A construction reference, not a replica. These are 45 mm twin-bearing casters.
REFERENCE = (
    "https://www.accesscasters.com/lpxa-vpa-50g-blickle-stainless-steel-swivel-caster-2-inch-rubber.aspx"
)
POSITIONS = {"NearLeft": (-68, 94), "NearRight": (-68, -94), "FarLeft": (68, 94), "FarRight": (68, -94)}


def steel(m):
    m.material("Zinc", rgb("A9ACAD"), 0.34, 0.86, 7850, (0.4, 0.31), bounce=0.02)
    m.coating("Slot", rgb("414143"), 0.41, 0.62)
    m.finish(["Zinc"], tile_mm=58, pattern="brushed")


def deck():
    m = Model("plant_dolly/Deck", "Deck")
    m.material("Beech", rgb("BF8E57"), 0.56, 0, 705, (0.55, 0.43))
    m.material("Strip", rgb("BD905F"), 0.6, 0, 705, (0.55, 0.43))
    m.finish(["Beech", "Strip"], pattern="wood", tile_mm=268)
    steel(m)
    for i in range(5):
        x = (i - 2) * 56.0
        shade = "Beech" if i % 2 == 0 else "Strip"
        m.part("Slat" + str(i), plate(x, 0.0, 7.0, 52.0, 294.0, 14.0, 3.0, 1.25), shade)
        m.collider("Slat" + str(i), (x, 0.0, 7.0), (52.0, 294.0, 14.0), shade)
    for j, y in enumerate((94.0, -94.0)):
        m.part("Brace" + str(j), plate(0.0, y, 22.0, 269.0, 83.0, 16.0, 3.2, 1.2), "Strip")
        m.collider("Brace" + str(j), (0.0, y, 22.0), (269.0, 83.0, 16.0), "Strip")
    for index, (name, (x, y)) in enumerate(POSITIONS.items()):
        m.part(name, plate(x, y, 31.25, 46.0, 42.0, 2.5, 4.0, 0.5), "Zinc")
        m.collider(name, (x, y, 31.25), (46.0, 42.0, 2.5), "Zinc")
        m.part("Race" + name, disk(x, y, 33.25, 14.0, 1.5), "Zinc")
        m.convex_collider("Race" + name, disk(x, y, 33.25, 14.0, 1.5, 28), "Zinc")
        for k, (u, v) in enumerate([(1, 1), (1, -1), (-1, 1), (-1, -1)]):
            px, py = x + u * 17.0, y + v * 15.0
            label = name + str(k)
            head = lathe([(0.0, 0.0), (3.4, 0.0), (3.4, 0.92), (2.68, 1.75), (0.0, 1.75)], 32)
            m.detail("Screw" + label, head.translate((px, py, 32.5)), "Zinc")
            drive = box(0.0, 0.0, 0.0, 0.72, 4.15, 0.09) + box(0.0, 0.0, 0.0, 4.15, 0.72, 0.09)
            m.detail(
                "Slot" + label, drive.rotate((0, 0, k * 27 + 13 * index)).translate((px, py, 34.24)), "Slot"
            )
    m.export(
        [
            ESTIMATES,
            "Bevelled slats, two braces and four galvanized plates. The unloaded deck rests on its own weight.",
        ],
        [BEECH, STEEL, REFERENCE],
    )


def across(x, y, z, r, w, segments=48):
    """Cylinder about the axle, along local Y."""
    return disk(0.0, 0.0, 0.0, r, w, segments).rotate((90.0, 0.0, 0.0)).translate((x, y, z))


def fork():
    m = Model("plant_dolly/Fork", "Fork")
    steel(m)
    m.part("Swivel", disk(0, 0, 2, 13.9, 4.0), "Zinc")
    m.convex_collider("Swivel", disk(0, 0, 2, 13.9, 4.0, 28), "Zinc")
    ring = lathe([(13.86, 0.42), (14.1, 0.42), (14.3, 0.71), (14.3, 1.33), (13.86, 1.4)])
    m.detail("Seam", ring, "Slot")
    ribs = [box(13.97, 0, 2.7, 0.24, 0.5, 1.55).rotate((0, 0, k * 6)) for k in range(60)]
    m.detail("Knurl", Manifold.compose(ribs), "Zinc")
    m.part("Crown", plate(-5, 0.0, 5.25, 28.0, 24.7, 2.5, 2.0, 0.32), "Zinc")
    m.collider("Crown", (-5.0, 0.0, 5.25), (28.0, 24.7, 2.5), "Zinc")
    for side, sign in enumerate((-1, 1)):
        y = 11.2 * sign
        piece = Manifold.batch_hull([box(-8.0, y, 7.3, 20.0, 2.25, 1.6), across(-20.0, y, 34.0, 8.4, 2.25)])
        m.part("Arm" + str(side), piece, "Zinc")
        m.convex_collider("Arm" + str(side), piece, "Zinc")
        cap = across(-20.0, 13.325 * sign, 34.0, 5.8, 2.0, 6)
        m.part("Nut" + str(side), cap, "Zinc")
        m.convex_collider("Nut" + str(side), cap, "Zinc")
        m.detail("Axle" + str(side), across(-20.0, 14.48 * sign, 34.0, 3.4, 0.34), "Slot")
        m.detail("Dimple" + str(side), across(-20.0, 14.66 * sign, 34.0, 1.64, 0.18), "Zinc")
    m.part("Pin", across(-20, 0, 34.0, 3.2, 20.15), "Zinc")
    smooth_turns(m, "Pin", "Arm0", "Arm1", "Swivel")
    m.export(
        [
            ESTIMATES,
            "20 mm trail, stamped cheeks and a steel pin. The bearing constrains the pin inside the rotating hub.",
        ],
        [STEEL, REFERENCE],
    )


def wheel():
    m = Model("plant_dolly/Wheel", "Wheel")
    m.material("Tread", rgb("37373A"), 0.7, 0.0, 1120, (0.78, 0.6), bounce=0.035)
    m.material("Hub", rgb("B0B4B5"), 0.42, 0.0, 1080, (0.43, 0.3))
    m.finish(["Tread", "Hub"], tile_mm=35)
    m.coating("Marker", rgb("E8DCC4"), 0.58)
    m.coating("Rubber", rgb("242527"), 0.86)
    tyre = lathe(
        [
            (15.0, -8.75),
            (20.8, -8.75),
            (21.97, -8.13),
            (22.5, -6.78),
            (22.5, 6.78),
            (21.97, 8.13),
            (20.8, 8.75),
            (15.0, 8.75),
        ],
        80,
    ).rotate((90, 0, 0))
    m.part("Rubber", tyre, "Tread")
    # The convex bearing surface spans the recessed hub. The fork retains the
    # wheel and the housing protects the shaft from contact with a fingertip.
    m.convex_collider("Tread", across(0.0, 0.0, 0.0, 22.5, 17.5, 48), "Tread")
    hub = lathe(
        [
            (3.45, -9.64),
            (6.8, -9.64),
            (7.55, -7.6),
            (13.51, -7.6),
            (14.04, -9.05),
            (15.0, -9.05),
            (15.0, 9.05),
            (14.04, 9.05),
            (13.51, 7.6),
            (7.55, 7.6),
            (6.8, 9.64),
            (3.45, 9.64),
        ],
        80,
    )
    for j in range(6):
        hub -= disk(10.38, 0.0, 0.0, 2.27, 30.0, 32).rotate((0, 0, 60 * j + 6))
    m.part("Core", hub.rotate((90, 0, 0)), "Hub")
    smooth_turns(m, "Core", "Rubber")
    for j, s in enumerate((-1, 1)):
        code = text_solid("45", 2.54).rotate((-90 * s, 0.0, 0.0)).translate((0.0, s * 8.765, 18.25))
        m.detail("Size" + str(j), code, "Marker", angle=0)
    # Molded diagonal tread ribs and an inspection paint witness running across the crown.
    ribs = [
        box(0.0, 0.0, 22.49, 0.57, 12.7, 0.09).rotate((0, 0, 5.0)).rotate((0, 15 * i, 0)) for i in range(24)
    ]
    m.detail("Grooves", Manifold.compose(ribs), "Rubber")
    witness = lathe([(22.47, -5.6), (22.575, -5.6), (22.575, 5.6), (22.47, 5.6)], 96).rotate((90, 0, 0))
    m.detail("Mark", witness ^ box(-5.0, 0.0, 22.0, 2.68, 13.0, 4.0), "Marker")
    m.export(
        [
            ESTIMATES,
            "Nominal 45 mm wheel. The paint witness and size print turn with the hub. No motor or tread deformation.",
        ],
        [ABS, REFERENCE],
    )


def tag():
    m = Model("repair_tag", "Tag")
    m.material("Red", rgb("C03125"), 0.45, 0.0, 1050, (0.45, 0.32), bounce=0.04)
    m.finish(["Red"], tile_mm=49)
    m.coating("Ink", rgb("FFF2C9"), 0.53)
    raw = plate(0.0, 0.0, 0.0, 100.0, 76.0, 6.0, 7.0, 0.7) - plate(0.0, 0.0, 0.0, 76.0, 56.0, 9.0, 3.0)
    m.part("Body", raw, "Red")
    for i, s in enumerate((-1.0, 1.0)):
        m.collider("End" + str(i), (44.0 * s, 0.0, 0.0), (12.0, 56.0, 6.0), "Red")
        m.collider("Rail" + str(i), (0.0, 33.0 * s, 0.0), (100.0, 10.0, 6.0), "Red")
        marks = [box(0.0, v, 0.0, 8.35, 2.2, 0.05).rotate((0, 0, 0)) for v in np.arange(-23.0, 24.0, 5.6)]
        if i == 0:
            m.detail(
                "Label",
                text_solid("SERVICE", 5.85).rotate((0, 0, -90)).translate((-44.0, 0.0, 3.0)),
                "Ink",
                angle=0,
            )
        else:
            m.detail("Bars", Manifold.compose(marks).translate((44.0, 0.0, 3.0)), "Ink")
    smooth_turns(m, "Body")
    m.export(
        [
            ESTIMATES,
            "Reusable 6 mm moulded service tag. Slips over the wheel and surrounds the mounting without a latch.",
        ],
        [ABS],
    )


def build():
    deck()
    fork()
    wheel()
    tag()
    m = Assembly("plant_dolly", "Dolly")
    body = m.body("Deck")
    for name, (x, y) in POSITIONS.items():
        fork_body = m.body("Fork" + name, [x, y, 34.0], "Fork")
        wheel_body = m.body("Wheel" + name, [x - 20.0, y, 68.0], "Wheel")
        m.bearing(
            "Swivel" + name,
            body,
            fork_body,
            "Z",
            [x, y, 34.0],
            [-float("inf"), float("inf")],
            angular=True,
            damping=0.005,
            max_force=0.02,
        )
        m.bearing(
            "Axle" + name,
            fork_body,
            wheel_body,
            "Y",
            [-20.0, 0.0, 34.0],
            [-float("inf"), float("inf")],
            angular=True,
            damping=0.0008,
            max_force=0.016,
        )
    m.save(
        [
            ESTIMATES,
            "Two passive revolute bearings per wheel. A jam is represented by small angular play on just the affected bearing. No actuator propels the deck.",
        ],
        [REFERENCE, BEECH],
    )


if __name__ == "__main__":
    build()
