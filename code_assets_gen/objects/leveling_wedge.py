"""A monitor shelf with a working ball level, portable display and loose wedge."""

from itertools import product

from manifold3d import CrossSection, Manifold
from pxr import Sdf, Usd, UsdGeom, UsdShade

from .craft import (ABS, ALUMINIUM, BEECH, ESTIMATES, STEEL, annular_contacts, disk, lathe,
                    slot_screws, smooth_turns, text_solid)
from .dispatch import SILICONE
from .instrument_parts import MATERIALS
from .model import Model, _physx, box, face, plate, union
from .trim import data_plate, place, ring as rim, screws, sticker, surround

LEVEL_X = -56
FLOOR = 115.2
RADIUS = 4


def ball_level(m):
    """The ball rolls on a shallow, graduated dish. All dimensions are in mm."""
    m.material("Ivory", (.91, .89, .78), .48, 0, 1040, (.16, .10), .01)
    m.material("Green", (.012, .42, .11), .46, 0, 1040)
    m.material("Tick", (.021, .031, .03), .48, 0, 1040)
    m.material("Acrylic", (.74, .84, .89), .22, 0, 1180, (.24, .15))
    cover = UsdShade.Shader.Get(m.looks, "/Looks/Acrylic/Surface")
    # Model an optically clear, flat anti-reflection window. A translucent
    # surface would scatter light across the face of this small instrument.
    # Keep the complete cap in the mass and contact geometry.
    cover.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(0.)
    cover.CreateInput("opacityThreshold", Sdf.ValueTypeNames.Float).Set(.5)
    cover.CreateInput("ior", Sdf.ValueTypeNames.Float).Set(1.49)
    centre = (LEVEL_X, 0, 0)
    # Successive slopes of roughly .6, 1.35, 2.3 and 3.5 degrees. The
    # slightly conical centre returns the sphere to the target at rest.
    track = [(0, FLOOR), (5, 115.252), (10, 115.37), (15, 115.57), (21, 115.94)]
    # Use the same radial divisions at both press fits and on the rolling track.
    sectors, segments = 16, 6
    sides = sectors * segments
    dish = lathe([(0, 114), (21, 114), *reversed(track)], sides)
    ring = disk(0, 0, 116, 7, 2) - disk(0, 0, 116, 5, 3)
    marks = disk(0, 0, 116, 14, 2) - disk(0, 0, 116, 13.35, 3)
    marks += union(box(18, 0, 116, 4, 1.2, 2).rotate((0, 0, deg)) for deg in range(0, 360, 90))
    target, rest = dish.split(ring)
    index, background = rest.split(marks)
    for name, body, colour in (("LevelBowl", background, "Ivory"), ("Target", target, "Green"),
                               ("Crosshair", index, "Tick")):
        m.part(name, body.translate(centre), colour)
    # Four annuli, each split into shallow convex sectors. A single convex
    # hull would put an invisible flat surface across the mouth of the dish.
    for i, (a, b) in enumerate(zip(track, track[1:])):
        profile = CrossSection([[(a[0], 114), (b[0], 114), b, a]])
        sector = profile.revolve(segments, 360 / sectors)
        for j in range(sectors):
            patch = sector.rotate((0, 0, 360 * j / sectors)).translate(centre)
            m.convex_collider(f"Dish{i}_{j}", patch, "Ivory")
    mount = lathe([(21, 114), (25, 114), (25, 124.5), (24, 125.5), (21, 125.5)], sides)
    m.part("LevelMount", mount.translate(centre), "Charcoal")
    annular_contacts(m, "LevelWall", 21, 25, 114, 125.5, "Charcoal", n=20, center=centre)
    window = disk(LEVEL_X, 0, 125, 21, 1, sides)
    m.part("Lens", window, "Acrylic")
    m.convex_collider("Lens", window, "Acrylic")
    m.frame("LevelCentre", (LEVEL_X, 0, FLOOR + RADIUS))
    m.detail("Bezel", rim(23.8, .95, .21, sides).translate((LEVEL_X, 0, 125.5)), "Alloy")
    smooth_turns(m, "LevelMount", "Lens", "LevelBowl")


def level_ball():
    m = Model("level_ball", "LevelBall")
    m.material("Red", (.84, .017, .009), .30, .17, 7850, (.16, .10), .01)
    m.finish(["Red"], tile_mm=8, pattern="powder")
    m.part("Ball", Manifold.sphere(RADIUS, 64), "Red")
    smooth_turns(m, "Ball")
    # Analytic sphere contact avoids artificial stable poses on mesh facets.
    shape = UsdGeom.Sphere.Define(m.geometry, m._path("", "Collision", "Ball"))
    shape.CreateRadiusAttr(.001 * RADIUS)
    m._bind(shape.GetPrim(), "Red", True)
    m.export([
        "An 8 mm red enamelled steel bead. The thin coating shares the bulk density.",
        "Linear and angular resistance approximate fluid damping in the sealed indicator.",
        "The steel bead is unpowered and rolls freely under gravity.", ESTIMATES,
    ], [STEEL])
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", linearDamping=5., angularDamping=5., sleepThreshold=1e-9)
    stage.GetRootLayer().Save()


def shelf():
    m = Model("monitor_riser/adjustable", "AdjustableShelf")
    m.finish_seed = 3674839445  # Preserve the grain when grouping the two shelves.
    for mat in ("Charcoal", "Alloy", "Steel"):
        m.material(mat, *MATERIALS[mat])
    m.material("Rubber", (.68, .64, .55), .74, 0, 1120, (.92, .72))
    m.material("Beech", (.39, .22, .11), .48, 0, 710, (.56, .41), .08)
    m.finish(["Beech"], tile_mm=342, pattern="wood")
    m.finish(["Alloy"], tile_mm=44, pattern="brushed")
    m.finish(["Charcoal"], tile_mm=35, pattern="powder")
    feet = [("FrontLeft", -75, 167), ("FrontRight", -75, -167),
            ("BackLeft", 75, 167), ("BackRight", 75, -167)]
    deck = plate(0, 0, 106, 186, 396, 16, 12, 2.5)
    holes, caps = slot_screws([(x, y, 114) for _, x, y in feet], radius=3.6)
    m.part("Shelf", deck - holes, "Beech")
    m.part("CapScrews", caps, "Steel")
    m.detail("Edge", surround(186.38, 396.38, 12.19, .27, .83).translate((0, 0, 102)), "Beech")
    m.convex_collider("Shelf", deck, "Beech")
    ball_level(m)
    variants = {}
    for name, x, y in feet:
        post = disk(x, y, 57, 14, 74)
        flange = disk(x, y, 96, 16, 4)
        tube = post + flange - disk(x, y, 56, 11.5, 74)
        m.part(name+"Post", tube, "Charcoal")
        m.detail(name+"Collar", rim(14.36, .41, 1.).translate((x, y, 23)), "Alloy")
        m.convex_collider(name+"Post", post, "Charcoal")
        m.convex_collider(name+"Flange", flange, "Charcoal")
        shaft = disk(x, y, 23.5, 11, 33) - disk(x, y, 26, 9, 31)
        m.part("Stem", shaft, "Alloy", name)
        thread = union(rim(11.24, .31, .63, 40).translate((x, y, z)) for z in range(8, 20, 2))
        m.detail("Thread", thread, "Steel", name)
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
        "The bull's-eye level has a curved dish, green centre ring and clear acrylic cap.",
        "Reflection and refraction in the 1 mm anti-reflection cap are neglected.",
        "The rolling steel ball is a separate rigid object. The cap and track physically constrain it.",
        "Colliders fill the inaccessible bores of the posts. No weld or screw threads.",
        ESTIMATES,
    ], [BEECH, STEEL, ALUMINIUM, SILICONE], variants, variant_set="Feet")


def display():
    m = Model("desktop_monitor/portable", "PortableDisplay")
    for name in ("Rubber", "Alloy", "Ink", "Charcoal", "Green"):
        m.material(name, *MATERIALS[name])
    m.material("Glass", (.016, .022, .033), .22, .12, 2470, (.48, .34))
    m.finish(["Alloy"], tile_mm=40, pattern="brushed")
    m.finish(["Charcoal"], tile_mm=45, pattern="powder")
    m.finish(["Glass"], tile_mm=304, pattern="screen")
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
    m.detail("DisplaySeat", place(surround(306, 176, 3.5, .96), (-16, 0, 116), "-x"), "Ink")
    m.detail("Name", place(text_solid("S E R I E S    14", 3.4), (-16, 0, 23.8), "-x"), "Alloy")
    m.detail("EnclosureSeam", place(surround(318.4, 190.4, 7.2, .24, .79), (-12, 0, 113), "x"), "Ink")
    m.detail("MountRing", place(surround(77, 68, 8, 1.36, .32), (-2, 0, 112), "x"), "Ink")
    screws(m, "Fixings", [(-2, y, z) for y in (-31, 31) for z in (88, 136)],
           "Alloy", "Ink", side="x", radius=2.55)
    sticker(m, "Manufacturer", (-2, -92, 115), 67, 22, data_plate("PV 14", "WIDE LCD", dark=True), side="x")
    m.detail("ColumnTrim", surround(16, 45, 5, .93, .63).translate((23, 0, 8)), "Ink")
    smooth_turns(m, "Foot", "Pillar", "Housing", "Hub")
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
    # A 1:5 taper, 1 mm at the leading edge, 19.2 mm where it enters the grip.
    profile = CrossSection([[(10, 0), (101, 0), (101, 1), (10, 19.2)]])
    slope = profile.extrude(28).rotate((90, 0, 0)).translate((0, 14, 0))
    ramp = slope ^ plate(55, 0, 10, 92, 28, 20, 2)
    grip = plate(-1, 0, 12, 22, 28, 24, 4, 1)
    # Recessed traction lines leave the contacts on the continuous outer taper.
    grooves = union(box(x, 0, 1 + (101-x)/5, 1.2, 24, .86) for x in range(15, 99, 4))
    flute = union(box(x, 0, 24, 1.3, 22, 1.7) for x in range(-7, 8, 4))
    m.part("Tread", (ramp - grooves) + (grip - flute), "Terra")
    m.coating("Mould", (.49, .074, .018), .57)
    m.detail("MouldMark", place(text_solid("1 / 5", 3.4, .12), (-12, 0, 13), "-x"), "Mould")
    m.detail("HandleRibs", union(box(-12, 0, z, .4, 15, .99) for z in (5, 8, 18, 21)), "Terra")
    smooth_turns(m, "Tread")
    m.convex_collider("Grip", grip, "Terra")
    m.convex_collider("Taper", ramp, "Terra")
    m.frame("Toe", (101, 0, 1))
    m.frame("Handle", (0, 0, 13))
    m.export([
        "Small moulded furniture levelling wedge with a raised grip. The flat side rests on the desk.",
        "TPE-like compound. Bulk density and friction are estimates. Local compression is omitted.",
        "The ramp collider spans the shallow tread grooves.", ESTIMATES,
    ], [SILICONE])
    # The loaded shelf is over fifty times heavier than the loose shim.
    # Converge the contact velocities between the two inclined surfaces.
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", solverVelocityIterationCount=16)
    stage.GetRootLayer().Save()


def build():
    shelf()
    level_ball()
    display()
    wedge()


if __name__ == "__main__":
    build()
