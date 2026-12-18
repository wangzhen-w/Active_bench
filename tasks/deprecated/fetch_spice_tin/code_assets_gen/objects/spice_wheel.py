"""A kitchen carousel with a free revolute axle and eight removable spice tins. Dimensions in mm."""

from math import cos, radians, sin

from manifold3d import CrossSection, FillRule
from pxr import UsdGeom

from .craft import (ABS, BEECH, ESTIMATES, STEEL, disk, footpads, inlay, rubber,
                    smooth_turns, text_solid)
from .instrument_parts import Assembly
from .model import Model, box, face, plate, shaft, union

HUB = 360
RADIUS = 222
HUES = {
    "Chilli": (.77, .018, .009), "Basil": (.012, .297, .087),
    "Pepper": (.042, .038, .029), "Salt": (.036, .207, .548),
    "Cumin": (.493, .206, .015), "Clove": (.247, .072, .251),
    "Curry": (.63, .265, .014), "Sage": (.005, .213, .172),
}


def _model(path, name):
    m = Model(path, name)
    m.material("Maple", (.567, .335, .155), .4, .0, 700, (.54, .39))
    m.material("Enamel", (.016, .119, .116), .35, .03, 1070, (.41, .31))
    m.material("Brass", (.773, .509, .159), .28, .82, 8400, (.38, .27))
    m.material("Steel", (.218, .23, .224), .56, .36, 7800, (.38, .28))
    m.material("Cream", (.923, .86, .687), .46, .0, 1070, (.46, .38))
    rubber(m)
    m.finish(["Maple"], tile_mm=180, pattern="wood")
    m.finish(["Enamel", "Steel"], tile_mm=57, pattern="powder")
    return m


def stand():
    m = _model("spice_wheel/Stand", "Stand")
    footpads(m, 86, 168, (30, 32, 4))
    base = plate(0, 0, 13, 220, 400, 18, 35, 3)
    plinth = plate(0, 0, 24, 184, 353, 4, 26, 1)
    # Weighted foot and cantilevered back post allow unimpeded access to every tin.
    pieces = [
        ("Foot", base, "Maple"), ("Weight", plinth, "Steel"),
        ("Post", face(78, 0, 216, 28, 114, 380, 28, 3), "Maple"),
        ("Collar", shaft(72, 0, HUB, 38, 36), "Enamel"),
        ("PointerBase", face(-64, 0, 30, 31, 67, 8, 3), "Enamel"),
    ]
    for name, shape, mat in pieces:
        if name == "Post":
            shape -= shaft(78, 0, HUB, 38, 42)
        if name == "Collar":
            shape -= shaft(72, 0, HUB, 13, 42)
        m.part(name, shape, mat)
        m.convex_collider(name, shape, mat)
    pointer = CrossSection([[[0, 64], [-17, 34], [17, 34]]]).extrude(8).translate((0, 0, -4))
    pointer = pointer.rotate((90, 0, -90)).translate((-64, 0, 0))
    m.part("Pointer", pointer, "Brass")
    m.convex_collider("Pointer", pointer, "Brass")
    m.frame("Axle", (0, 0, HUB))
    smooth_turns(m, "Foot", "Post", "Collar", "Weight")
    m.export([ESTIMATES, "Weighted foot. The rear bearing supports the shaft, and both links can move as a unit.",
              "The brass triangle identifies the bottom station."], [BEECH, STEEL, ABS])


def drum():
    m = _model("spice_wheel/Drum", "Drum")
    parts = [
        ("Axle", shaft(43, 0, 0, 12.7, 92), "Steel"),
        ("Boss", shaft(-8, 0, 0, 60, 26) - shaft(1, 0, 0, 12.7, 8), "Maple"),
        ("Hub", shaft(-33, 0, 0, 43, 24), "Enamel"),
        ("Collar", shaft(-46.5, 0, 0, 40, 3), "Brass"),
        ("Stub", shaft(-53, 0, 0, 16, 10), "Enamel"),
        ("Handle", face(-79, 0, 0, 42, 60, 22, 6, 1), "Cream"),
    ]
    for name, shape, mat in parts:
        m.part(name, shape, mat)
        m.convex_collider(name, shape, mat)
    for side, sign in enumerate((-1, 1)):
        m.part(f"Grip{side}", plate(-79, 0, sign*12, 35, 46, 2, 4, .5), "Rubber")
        m.collider(f"Grip{side}", (-79, 0, sign*12), (35, 46, 2), "Rubber")
    m.frame("Grip", (-79, 0, 0))

    # Each square is a real pocket with four distinct side colliders. A continuous
    # convex hull here would close off the opening, or trap the tin inside.
    outer = face(6, 0, 0, 74, 72, 72, 8, 1.5)
    cavity = face(6, 0, 0, 82, 61.8, 61.8, 4)
    sleeve = outer - cavity
    line = box(-22, 0, 0, 3, 78, 78) - box(-22, 0, 0, 4, 70, 70)
    shell, trim = sleeve - line, sleeve ^ line
    back = face(45, 0, 0, 4, 71, 71, 8, .8)
    sleeves, edges, caps, spokes, braces = [], [], [], [], []
    # Brace the sleeves in pairs with an octagonal outer rail.
    apothem = RADIUS*cos(radians(22.5))
    span = 2*RADIUS*sin(radians(22.5))-69
    # Cut mating faces at the sleeve angle. The timber ends follow the hub radius.
    spoke = face(-8, 0, 121, 18, 26, 130, 4, 1.2) - shaft(-8, 0, 0, 60, 20)
    brace = face(20, 0, apothem, 14, span, 13, 3, 1)
    for angle in (-22.5, 22.5):
        brace -= outer.translate((0, 0, RADIUS)).rotate((angle, 0, 0))
    for i in range(8):
        angle = 22.5 + 45*i
        y, z = -RADIUS*sin(radians(angle)), RADIUS*cos(radians(angle))
        m.frame(f"Slot{i}", (40, y, z))
        frame = UsdGeom.Xformable(m.geometry.GetDefaultPrim().GetChild(f"Slot{i}"))
        frame.AddRotateXOp().Set(angle)
        frame.AddRotateYOp().Set(-90)
        for series, shape in ((sleeves, shell), (edges, trim), (caps, back)):
            series.append(shape.rotate((angle, 0, 0)).translate((0, y, z)))
        for j, (cy, cz, w, h) in enumerate(((0, 33.45, 72, 5.1), (0, -33.45, 72, 5.1),
                                             (-33.45, 0, 5.1, 61.8), (33.45, 0, 5.1, 61.8))):
            dy, dz = cy*cos(radians(angle))-cz*sin(radians(angle)), cy*sin(radians(angle))+cz*cos(radians(angle))
            m.collider(f"Slot{i}Wall{j}", (6, y+dy, z+dz), (74, w, h), "Enamel", angles=(angle, 0, 0))
        m.collider(f"Back{i}", (45, y, z), (4, 71, 71), "Maple", angles=(angle, 0, 0))
        arm = spoke.rotate((angle, 0, 0))
        rail = brace.rotate((angle+22.5, 0, 0))
        spokes.append(arm)
        braces.append(rail)
        m.convex_collider(f"Spoke{i}", arm, "Maple")
        m.convex_collider(f"Rail{i}", rail, "Enamel")
    for name, series, mat in (("Holders", sleeves, "Enamel"), ("Edges", edges, "Cream"),
                              ("Stops", caps, "Maple"), ("Arms", spokes, "Maple"), ("Rail", braces, "Enamel")):
        m.part(name, union(series), mat)
    smooth_turns(m, "Boss", "Hub", "Collar", "Holders", "Handle", "Stops", "Arms")
    m.export([ESTIMATES, "Rotor with eight open sleeves, a small running clearance on all four faces and a rear stop.",
              "Rubber strips on the handle are 26 mm apart. Seating frames locate the bottoms of the tins."],
             [BEECH, STEEL, ABS])


def wheel():
    stand()
    drum()
    assy = Assembly("spice_wheel", "Wheel")
    fixed = assy.body("Stand")
    rotor = assy.body("Drum", (0, 0, HUB))
    assy.bearing("Bearing", fixed, rotor, "X", (0, 0, HUB), (-177, 177),
                 angular=True, damping=1.1, max_force=.03)
    assy.save(["Freestanding kitchen rack with eight tins rotating around a horizontal axle.",
               "The rotary damper is capped at 0.03 N m. No detents, motor or automatic indexing."],
              [BEECH, ABS])


def motif(name):
    if name == "Chilli":
        pepper = CrossSection([[[-16, -7], [-6, -4], [0, 0], [4, 8], [7, 11], [13, 10],
                               [15, 7], [14, 2], [10, -4], [4, -8], [-8, -10]]], FillRule.EvenOdd)
        stem = plate(0, 0, 0, 3, 8, 2, 1.4).rotate((0, 0, 24)).translate((8, 14, 0))
        return pepper.offset(.75, circular_segments=16).extrude(2).translate((0, 0, -1)) + stem
    if name in ("Sage", "Basil"):
        leaves = [disk(0, 0, 0, 7, 2).scale((1.55, .76, 1))
                  .rotate((0, 0, -s*35)).translate((s*10, 3, 0)) for s in (-1, 1)]
        return union(leaves) + box(0, -4, 0, 2.2, 10, 2)
    return union(disk(x, y, 0, 4, 2) for x, y in ((-11, -5), (0, -5), (11, -5), (-5, 5), (6, 5)))


def tin():
    m = Model("spice_tin", "Tin")
    # Equal densities keep these sealed portions mechanically interchangeable.
    m.material("Tin", (.82, .75, .576), .41, .09, 350, (.38, .29))
    m.material("Rim", (.46, .49, .516), .29, .84, 350, (.38, .29))
    m.material("Paper", (.985, .937, .816), .44, 0, 350)
    m.material("Grip", (.016, .018, .021), .64, .0, 350, (.74, .58))
    m.finish(["Tin"], tile_mm=63, pattern="powder")
    body = plate(0, 0, 37, 60, 60, 74, 6, 1.6)
    metal = box(0, 0, 71, 65, 65, 3)
    inlay(m, "Body", body, "Tin", "Band", metal, "Rim")
    m.collider("Tin", (0, 0, 37), (60, 60, 74), "Tin")
    lid = plate(0, 0, 91, 64, 64, 34, 8, 1.4)
    m.collider("Lid", (0, 0, 91), (64, 64, 34), "Grip")
    m.frame("Handle", (0, 0, 91))
    sets = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("Ingredient")
    for name, colour in HUES.items():
        m.material(name, colour, .32, 0., 350)
        sets.AddVariant(name)
        sets.SetVariantSelection(name)
        with sets.GetVariantEditContext():
            text = text_solid(name.upper(), 7.4, 2).translate((0, -15, -1))
            graphic = (text + motif(name).translate((0, 5, 0))).rotate((0, 0, -90))
            inlay(m, "Cap", lid, name, "Mark", graphic.translate((0, 0, 108.65)), "Paper")
    sets.SetVariantSelection("Chilli")
    smooth_turns(m, "Body", "Band")
    m.export([ESTIMATES, "Sealed square tin. Empty spaces and contents are combined as one effective bulk density.",
              "The lid is fixed. Hulls neglect edge roundovers on the body and the elastomer-coated cap."], [STEEL, ABS])


def trivet():
    m = _model("spice_trivet", "Mat")
    footpads(m, 29, 29)
    board = disk(0, 0, 6, 64, 8)
    ring = disk(0, 0, 10, 56, 1) - disk(0, 0, 10, 48, 2)
    m.material("Green", (.009, .128, .128), .48, .0, 700)
    inlay(m, "Trivet", board, "Maple", "Ring", ring, "Green")
    m.convex_collider("Board", disk(0, 0, 6, 64, 8, 32), "Maple")
    smooth_turns(m, "Trivet", "Ring")
    m.frame("Seat", (0, 0, 10))
    m.export([ESTIMATES, "A 128 mm mat with a flush green inlay and four bonded feet."], [BEECH])


def build():
    wheel()
    trivet()
    tin()


if __name__ == "__main__":
    build()
