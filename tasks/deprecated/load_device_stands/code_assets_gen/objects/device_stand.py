"""Tilt stands, a slotted desk organiser and a pair of electronic devices. Dimensions in mm."""

import numpy as np
from pxr import Gf, Sdf, UsdGeom
from scipy.spatial.transform import Rotation

from .craft import ALUMINIUM, BEECH, ESTIMATES, disk, rgb, smooth_turns, text_solid
from .instrument_parts import Assembly, link
from .model import Manifold, Model, box, face, plate, union

SLOPE = -25.0


def stand():
    folder = "folding_stand"
    base = link(folder, "Base", ["Charcoal", "Rubber", "Steel"], brushed=True)
    base.part("Plinth", plate(-20, 0, 4.6, 138, 110, 6.8, 11.5, 0.75), "Charcoal")
    base.collider("Plinth", [-20, 0, 4.6], [138, 110, 6.8], "Charcoal")
    feet, cheeks, washers = [], [], []
    for i, sign in enumerate((-1, 1)):
        for j, x in enumerate((-76.0, 36.0)):
            feet.append(plate(x, sign * 42.0, 0.6, 15.0, 14.0, 1.2, 4.0, 0.24))
            base.collider(f"Rubber{i}{j}", [x, sign * 42.0, 0.6], [14.0, 13.0, 1.2], "Rubber")
        # Keep every point of the ear behind the back pad even for a wide screen.
        ear = (
            plate(0, 0, 0, 6.5, 24.25, 10, 3.16, 0.35)
            .rotate((90, 0, 0))
            .translate((0, sign * 42.0, 20.125))
        )
        ear += plate(-1.2, sign * 42.0, 11.0, 10.0, 10.0, 6.0, 2.0, 0.45)
        cheeks.append(ear)
        base.collider("Lug" + str(i), [0, sign * 42, 18.5], [6.5, 10, 21], "Charcoal")
        base.collider("Pivot" + str(i), [0, sign * 42, 30.3], [4.6, 10, 2.6], "Charcoal")
        screw = disk(0, 0, 0, 2.81, 1.35) - disk(0, 0, 0, 1.35, 3, 6)
        washers.append(screw.rotate((90, 0, 0)).translate((0, 47.675 * sign, 29.0)))
    base.part("Feet", union(feet), "Rubber")
    base.part("Ears", union(cheeks), "Charcoal")
    base.part("Socket", union(washers), "Steel")
    smooth_turns(base, "Feet", "Ears", "Socket", "Plinth")
    base.export([ESTIMATES, "Solid aluminium foot with four non-slip pads."], [ALUMINIUM])

    back = link(folder, "Back", ["Charcoal", "Rubber", "Alloy"], brushed=True)
    panel = face(0, 0, 54.0, 4.0, 64.0, 108.0, 7.0, 0.72)
    # Place the hinge barrel behind the seat. The shelf joins it along the rear edge.
    barrel = disk(0, 0, 0, 3.8, 73.6).rotate((90, 0, 0))
    back.part("HingeAndSpine", barrel + panel, "Charcoal")
    back.collider("Spine", [0, 0, 54.0], [4.0, 64.0, 108.0], "Charcoal")
    back.part("BackPad", face(3.0, 0, 56.0, 2.0, 59.0, 96.0, 6.0, 0.32), "Rubber")
    back.collider("BackPad", [3.0, 0, 56.0], [2.0, 59.0, 96.0], "Rubber")
    back.part("Shelf", plate(11.5, 0, -1.9, 17.0, 65.0, 2.2, 2.85, 0.45) - barrel, "Alloy")
    back.part("Cushion", plate(11.5, 0, -0.4, 17.0, 65.0, 0.8, 2.85, 0.15) - barrel, "Rubber")
    back.part("Stop", face(19.0, 0, 3.8, 2.0, 65.0, 7.6, 2.85, 0.34), "Rubber")
    back.collider("Ledge", [11.5, 0, -1.5], [17.0, 65.0, 3.0], "Rubber")
    back.collider("Stop", [19.0, 0, 3.8], [2.0, 65.0, 7.6], "Rubber")
    smooth_turns(back, "BackPad", "Shelf", "Stop", "HingeAndSpine")
    back.export([ESTIMATES, "The silicone pad, lip and shelf support an unclamped device."], [ALUMINIUM])
    kit = Assembly(folder, "FoldingStand")
    root = kit.body("Base")
    support = kit.body("Back", (0, 0, 29.0))
    UsdGeom.XformCommonAPI(support).SetRotate(Gf.Vec3f(0.0, SLOPE, 0.0))
    kit.bearing(
        "Tilt",
        root,
        support,
        "Y",
        (0, 0, 29.0),
        (-63.0, -17.0),
        angular=True,
        damping=0.16,
        stiffness=14.0,
        target=SLOPE,
        max_force=0.22,
    )
    kit.save(
        [
            "Passive spring return with limited torque. Same stops, neutral angle and unloaded compliance on both stands.",
            "The stand is free on the desktop. A weak hinge reaches its torque limit under a tablet.",
            "The lumped spring and viscous losses approximate the hinge. No latching or pose changes at runtime.",
        ],
        [ALUMINIUM],
    )


def organiser():
    m = Model("device_rack", "Organiser")
    m.material("Beech", rgb("C48D5C"), 0.5, 0.0, 699.0, (0.5, 0.39), bounce=0.02)
    m.material("Lining", rgb("504B45"), 0.78, 0.0, 980.0, (0.77, 0.61), bounce=0.022)
    m.finish(["Beech"], tile_mm=172.0, pattern="wood")
    m.finish(["Lining"], tile_mm=43.0)
    # The origin is directly below the centre line of the slot.
    block = plate(-26.0, 0.0, 7.0, 100.0, 358.0, 12.0, 8.0, 0.75)
    rot = Rotation.from_euler("y", SLOPE, degrees=True).as_matrix()

    def incline(solid):
        return solid.rotate((0.0, SLOPE, 0.0)).translate((0.0, 0.0, 15.0))

    def strip(name, x, z, w, h):
        pos = rot @ [x, 0, z] + [0.0, 0.0, 15.0]
        m.collider(name, pos, [w, 337.0, h], "Lining", angles=(0.0, SLOPE, 0.0))

    ledge = incline(plate(1.5, 0, -1.0, 16.0, 337.0, 2.0, 1.8, 0.22))
    upright = incline(face(-6.0, 0, 24.0, 3.5, 337.0, 48.0, 3.6, 0.35))
    front = incline(face(7.75, 0, 4.0, 3.5, 337.0, 8.0, 2.6, 0.32))
    # Extrude the slanted wood supports down to the slab. Mill the actual recess before fitting the lining.
    slot = incline(box(0.875, 0.0, 32.5, 10.25, 340.0, 65.0))
    rail = incline(box(-13.5, 0.0, 20.0, 12.0, 336.0, 50.0))
    rail += box(-18.5, 0, 18.0, 18.0, 336.0, 14.0)
    rail += box(9.6, 0, 16.3, 10.5, 336.0, 9.2)
    wood = (block + rail) - (upright + ledge + front + slot)
    m.part("Body", wood, "Beech")
    m.part("Liner", union([upright, ledge, front]), "Lining")
    m.collider("Block", [-26.0, 0.0, 7.0], [100.0, 358.0, 12.0], "Beech")
    strip("Floor", 1.5, -1.0, 16.0, 2.0)
    strip("Back", -6.0, 24.0, 3.5, 48.0)
    strip("Lip", 7.75, 4.0, 3.5, 8.0)
    m.collider(
        "Rear",
        rot @ [-13.5, 0.0, 20.0] + [0.0, 0.0, 15.0],
        [12.0, 336.0, 50.0],
        "Beech",
        angles=(0.0, SLOPE, 0.0),
    )
    m.collider("Front", [12.3, 0.0, 16.25], [4.2, 336.0, 9.2], "Beech")
    feet = []
    for i, x in enumerate((-62.0, 12.0)):
        for j, y in enumerate((-161.0, 161.0)):
            feet.append(plate(x, y, 0.5, 18.0, 18.0, 1.0, 4.0, 0.2))
            m.collider(f"Pad{i}{j}", [x, y, 0.5], [17.0, 17.0, 1.0], "Lining")
    m.part("Pads", union(feet), "Lining")
    smooth_turns(m, "Pads", "Body", "Liner")
    m.export(
        [
            ESTIMATES,
            "Single slotted wooden desk rack. The devices rest by gravity in a 10.25 mm lined groove.",
        ],
        [BEECH],
    )


def device(phone):
    w, h, mass = (73.0, 148.0, 0.180) if phone else (225.0, 154.0, 0.430)
    folder, name = ("meeting_phone", "Phone") if phone else ("meeting_tablet", "Tablet")
    m = Model(folder, name)
    # An effective bulk density includes contents, cavities and battery. The cosmetic layers add no mass.
    shell = face(0.0, 0.0, 0.0, 8.5, w, h, 8.5, 0.8)
    m.material(
        "Alloy",
        rgb("98A2AC" if phone else "536377"),
        0.32,
        0.72,
        mass * 1.0e9 / shell.volume(),
        (0.49, 0.34),
        bounce=0.023,
    )
    m.finish(["Alloy"], tile_mm=54.0, pattern="brushed")
    m.part("Body", shell, "Alloy")
    m.collider("Body", [0.0, 0.0, 0.0], [8.5, w, h], "Alloy")
    smooth_turns(m, "Body")
    for key, code, glow in [
        ("Glass", "101217", 0),
        ("Ink", "192E42", 0.13),
        ("Paper", "F7F1E3", 0.24),
        ("Ocean", "1E807D", 0.24),
        ("Accent", "E66E38", 0.24),
        ("Light", "B2C2C8", 0.24),
        ("Lens", "182332", 0),
    ]:
        tint = rgb(code)
        surface = m.coating(
            key, tint, 0.19 if key in ("Glass", "Lens") else 0.31, 0.14 if key == "Lens" else 0.0
        )
        if glow:
            surface.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(
                Gf.Vec3f(*(glow * np.array(tint)))
            )

    def screen(key, shape, ink):
        m.detail(key, shape.rotate((90, 0, 90)), ink, angle=0)

    def lettering(key, word, x, y, height, max_width, ink):
        s = text_solid(word, height, 0.019)
        width = s.bounding_box()[3] - s.bounding_box()[0]
        screen(key, s.scale((min(1.0, max_width / width), 1.0, 1.0)).translate((x, y, 4.344)), ink)

    screen("Bezel", plate(0.0, 0.0, 4.266, w - 0.86, h - 0.86, 0.06, 8.0, 0.016), "Glass")
    width, height = (w - 6, h - 10) if phone else (w - 14, h - 14)
    screen("Panel", plate(0.0, 0.0, 4.31, width, height, 0.027, 5.4), "Ink" if phone else "Paper")
    if phone:
        lettering("Status", "09:41", 0, 44, 10.4, 48.0, "Paper")
        screen("Avatar", disk(0, 10, 4.334, 12.0, 0.02), "Ocean")
        lettering("Initial", "R", 0.0, 10.0, 11.0, 18.0, "Paper")
        lettering("Room", "ROOM    1", 0, -10.0, 3.4, 45.0, "Paper")
        screen("HangUp", disk(0, -41.0, 4.337, 6.55, 0.025), "Accent")
        screen(
            "Symbol",
            union(
                [
                    plate(x, -41.0 + y, 4.371, a, b, 0.02, 0.37)
                    for x, y, a, b in [(0, 0.5, 7.0, 1.0), (-3.0, -0.35, 1.2, 2.0), (3.0, -0.35, 1.2, 2.0)]
                ]
            ),
            "Paper",
        )
    else:
        lettering("Heading", "DESIGN REVIEW", -34.0, 47.0, 11.2, 112.0, "Ink")
        lettering("Subtitle", "STUDIO    /    MONDAY", -62.0, 30.0, 4.0, 55.0, "Ocean")
        lines = [
            box(-90 + q * 0.5, 17 - i * 5.3, 4.335, q, 1.4, 0.02)
            for i, q in enumerate([76, 82, 48, 0, 73, 88, 70, 43])
            if q
        ]
        screen("Text", Manifold.compose(lines), "Light")
        screen("Poster", plate(55.0, -2.0, 4.335, 77.0, 113.0, 0.02, 3.0), "Ocean")
        screen("Sun", disk(59.0, 16.0, 4.359, 23.0, 0.02), "Accent")
        lettering("Page", "01", 59, -30.0, 9.0, 38.0, "Paper")
        screen("Footer", box(-73.0, -53.0, 4.335, 33.0, 2.0, 0.02), "Accent")
    screen("Camera", disk(0.0, h * 0.5 - 2.75, 4.34, 1.15, 0.06), "Lens")
    # Recessed rear lens, antenna bands and speaker openings, all within a fraction of a millimetre.
    screen("CameraRing", disk(w / 2 - 12.0, h / 2 - 12.0, -4.28, 5.6, 0.08), "Glass")
    screen("Optics", disk(w / 2 - 12.0, h / 2 - 12.0, -4.34, 3.76, 0.06), "Lens")
    screen("Flash", disk(w / 2 - 24.0, h / 2 - 12.0, -4.28, 1.5, 0.07), "Paper")
    screen(
        "Antenna",
        Manifold.compose([box(x, 0, -4.265, 1.2, h - 1.8, 0.038) for x in (-w / 2 + 18.0, w / 2 - 18.0)]),
        "Light",
    )
    speakers = [
        disk(0.0, 0.0, 0.0, 0.64, 0.12, 20).translate((0.0, s * (12.0 + j * 2.0), -h * 0.5))
        for s in (-1, 1)
        for j in range(7)
    ]
    m.detail("Speaker", Manifold.compose(speakers), "Glass")
    m.detail("Port", plate(0.0, 0.0, -h * 0.5, 3.0, 8.9, 0.12, 1.38), "Glass")
    m.export(
        [
            ESTIMATES,
            "The electronics and battery are included in a homogeneous mass model.",
            "Single rigid housing with a dry glass-to-finger contact approximation and an original, static meeting display.",
            "The rounded bezel, lens and port detail are visual only.",
        ],
        [],
    )


def build():
    stand()
    organiser()
    for phone in (False, True):
        device(phone)


if __name__ == "__main__":
    build()
