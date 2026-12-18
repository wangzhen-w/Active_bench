"""A loose wedge, a four-legged shelf and a free-standing portable display."""

from itertools import product

from manifold3d import CrossSection

from .craft import ABS, ALUMINIUM, BEECH, ESTIMATES, STEEL, disk, slot_screws, smooth_turns
from .dispatch import SILICONE
from .instrument_parts import MATERIALS
from .model import Model, box, face, plate, union


def shelf():
    m = Model("adjustable_shelf", "AdjustableShelf")
    for mat in ("Charcoal", "Alloy", "Steel"):
        m.material(mat, *MATERIALS[mat])
    m.material("Rubber", (.68, .64, .55), .74, 0, 1120, (.92, .72))
    m.material("Beech", (.39, .22, .11), .48, 0, 710, (.56, .41), .08)
    m.finish(["Beech"], tile_mm=178, pattern="wood")
    m.finish(["Alloy"], tile_mm=44, pattern="brushed")
    m.finish(["Charcoal"], tile_mm=35, pattern="powder")
    feet = [("FrontLeft", -75, 167), ("FrontRight", -75, -167),
            ("BackLeft", 75, 167), ("BackRight", 75, -167)]
    deck = plate(0, 0, 106, 186, 396, 16, 12, 2.5)
    holes, caps = slot_screws([(x, y, 114) for _, x, y in feet], radius=3.6)
    m.part("Shelf", deck - holes, "Beech")
    m.part("CapScrews", caps, "Steel")
    m.convex_collider("Shelf", deck, "Beech")
    variants = {}
    for name, x, y in feet:
        post = disk(x, y, 57, 14, 74)
        flange = disk(x, y, 96, 16, 4)
        tube = post + flange - disk(x, y, 56, 11.5, 74)
        m.part(name+"Post", tube, "Charcoal")
        m.convex_collider(name+"Post", post, "Charcoal")
        m.convex_collider(name+"Flange", flange, "Charcoal")
        shaft = disk(x, y, 23.5, 11, 33) - disk(x, y, 26, 9, 31)
        m.part("Stem", shaft, "Alloy", name)
        m.convex_collider("Stem", disk(x, y, 23.5, 11, 33), "Alloy", name)
        shoe = disk(x, y, 5.5, 12, 3)
        m.part("Socket", shoe, "Charcoal", name)
        m.convex_collider("Socket", shoe, "Charcoal", name)
        pad = disk(x, y, 2, 10, 4)
        m.part("Sole", pad, "Rubber", name)
        m.convex_collider("Sole", pad, "Rubber", name)
        m.frame(name+"Axis", (x, y, 0))
        for travel in (5, 8):
            variants[name+str(travel)] = {name: (0, 0, travel)}
    smooth_turns(m, "CapScrews", "Shelf", *(name+"Post" for name, _, _ in feet))
    m.export([
        "396 x 186 x 114 mm beech riser. Four sliding levelling feet with 20 mm flat pads.",
        "One stem sits further into its tube. The collars are locked for the duration of the task.",
        "Colliders fill the inaccessible bores of the posts. No weld or screw threads.",
        ESTIMATES,
    ], [BEECH, STEEL, ALUMINIUM, SILICONE], variants, variant_set="Feet")


def display():
    m = Model("portable_display", "PortableDisplay")
    for name in ("Rubber", "Alloy", "Ink", "Charcoal", "Green"):
        m.material(name, *MATERIALS[name])
    m.material("Glass", (.016, .022, .033), .22, .12, 2470, (.48, .34))
    m.finish(["Alloy"], tile_mm=40, pattern="brushed")
    m.finish(["Charcoal"], tile_mm=45, pattern="powder")
    pads = []
    for i, (x, y) in enumerate(product((-42, 42), (-55, 55))):
        pad = plate(x, y, 1, 13, 18, 2, 3)
        pads.append(pad)
        m.convex_collider(f"Pad{i}", pad, "Rubber")
    m.part("Cushions", union(pads), "Rubber")
    base = plate(0, 0, 5, 108, 142, 6, 13, 1.8)
    m.part("Foot", base, "Alloy")
    m.convex_collider("Foot", base, "Alloy")
    column = plate(23, 0, 65, 14, 43, 114, 4, 1)
    cable = face(23, 0, 31, 24, 26, 16, 7)
    m.part("Pillar", column - cable, "Alloy")
    m.convex_collider("Pillar", column, "Alloy")
    hub = face(7, 0, 108, 18, 39, 28, 6)
    m.part("Hub", hub, "Charcoal")
    m.convex_collider("Hub", hub, "Charcoal")
    case = face(-9, 0, 113, 14, 318, 190, 7, 1.5)
    screen = face(-15.45, 0, 116, 1.1, 304, 174, 2.5)
    core = face(-9, 0, 113, 9, 313, 185, 5)
    vents = union(face(-3, y, 55, 4, 2, 17, .95) for y in range(-125, 126, 5))
    m.part("Housing", case - core - vents - screen, "Charcoal")
    m.part("RearLining", box(-4.65, 0, 55, .3, 255, 21), "Ink")
    m.part("LCD", screen, "Glass")
    m.convex_collider("Display", case, "Charcoal")
    m.part("Status", face(-16.06, -133, 23, .12, 3, 1.6, .72), "Green")
    m.export([
        "A sleeping 14 inch secondary display with a brushed pedestal and four silicone pads.",
        "The monitor rests freely on the shelf. The locked hub is one solid with the pedestal.",
        "The glass, cable aperture, status lamp and ventilation slots share the enclosing hull.",
        "Glass density is estimated at 2470 kg/m³. The LCD and PCB stacks are simplified.", ESTIMATES,
    ], [ALUMINIUM, ABS, SILICONE])


def wedge():
    m = Model("furniture_wedge", "FurnitureWedge")
    m.material("Terra", (.86, .16, .033), .56, 0, 1110, (.76, .53))
    m.finish(["Terra"], tile_mm=32)
    # A 1:7 taper, 1 mm at the leading edge, 14 mm where it enters the grip.
    profile = CrossSection([[(10, 0), (101, 0), (101, 1), (10, 14)]])
    slope = profile.extrude(28).rotate((90, 0, 0)).translate((0, 14, 0))
    ramp = slope ^ plate(55, 0, 8, 92, 28, 16, 2)
    grip = plate(-1, 0, 12, 22, 28, 24, 4, 1)
    # Recessed traction lines leave the contacts on the continuous outer taper.
    grooves = union(box(x, 0, 1 + (101-x)/7, 1.2, 24, .86) for x in range(15, 99, 4))
    flute = union(box(x, 0, 24, 1.3, 22, 1.7) for x in range(-7, 8, 4))
    m.part("Tread", (ramp - grooves) + (grip - flute), "Terra")
    m.convex_collider("Grip", grip, "Terra")
    m.convex_collider("Taper", ramp, "Terra")
    m.frame("Toe", (101, 0, 1))
    m.frame("Handle", (0, 0, 13))
    m.export([
        "Small moulded furniture levelling wedge with a raised grip. The flat side rests on the desk.",
        "TPE-like compound. Bulk density and friction are estimates. Local compression is omitted.",
        "The ramp collider spans the shallow tread grooves.", ESTIMATES,
    ], [SILICONE])


def build():
    shelf()
    display()
    wedge()


if __name__ == "__main__":
    build()
