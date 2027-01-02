"""Pocketless tabletop billiards, a loose resin ball and a tapered furniture wedge."""

from manifold3d import CrossSection, Manifold
from pxr import Usd, UsdGeom

from .craft import ALUMINIUM, BEECH, ESTIMATES, STEEL, disk, slot_screws, smooth_turns, text_solid
from .dispatch import SILICONE
from .instrument_parts import MATERIALS
from .model import Model, _physx, box, plate, union
from .trim import place, ring as rim, surround


def ball():
    m = Model("carom_ball", "CaromBall")
    m.material("Red", (.73, .012, .009), .2, 0, 1720, (.21, .13), .6)
    m.finish(["Red"], tile_mm=24, pattern="glaze")
    m.gloss(["Red"], roughness=.06)
    m.part("Ball", Manifold.sphere(9, 64), "Red")
    smooth_turns(m, "Ball")
    sphere = UsdGeom.Sphere.Define(m.geometry, m._path("", "Collision", "Ball"))
    sphere.CreateRadiusAttr(.009)
    m._bind(sphere.GetPrim(), "Red", True)
    m.export(["18 mm red phenolic resin ball with spherical contact.",
              "Velocity damping approximates rolling losses on felt. No centring force.", ESTIMATES], [])
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", linearDamping=1.6, angularDamping=1.6, sleepThreshold=1e-8)
    stage.GetRootLayer().Save()


def billiards():
    m = Model("carom_table", "CaromTable")
    for mat in ("Charcoal", "Alloy", "Steel", "Brass", "Ivory"):
        m.material(mat, *MATERIALS[mat])
    m.material("Rubber", (.043, .045, .044), .74, 0, 1120, (.92, .72))
    m.material("Beech", (.25, .082, .035), .38, 0, 710, (.56, .41), .08)
    m.material("Felt", (.008, .195, .115), .88, 0, 360, (.3, .2), .15)
    m.material("Cushion", (.006, .12, .067), .81, 0, 990, (.46, .27), .69)
    m.finish(["Beech"], tile_mm=342, pattern="wood")
    m.finish(["Felt", "Cushion"], tile_mm=95, pattern="felt")
    m.finish(["Alloy"], tile_mm=44, pattern="brushed")
    m.finish(["Charcoal"], tile_mm=35, pattern="powder")
    feet = [("FrontLeft", -75, 167), ("FrontRight", -75, -167),
            ("BackLeft", 75, 167), ("BackRight", 75, -167)]
    deck = plate(0, 0, 90, 186, 396, 16, 12, 1.25)
    m.part("Bed", deck, "Beech")
    m.convex_collider("Bed", deck, "Beech")
    m.part("Cloth", box(0, 0, 98.5, 154, 354, 1), "Felt")
    m.collider("Cloth", (0, 0, 98.5), (154, 354, 1), "Felt")
    frame = plate(0, 0, 106, 186, 396, 16, 12, 1.2) - box(0, 0, 106, 154, 354, 17)
    holes, caps = slot_screws([(x*85/75, y, 114) for _, x, y in feet], radius=3.3)
    m.part("Rails", frame-holes, "Beech")
    m.part("CapScrews", caps, "Steel")
    m.detail("Edge", surround(186.38, 396.38, 12.19, .27, .83).translate((0, 0, 94)), "Brass")
    sights = []
    for i, sign in enumerate((-1, 1)):
        for axis, site, size in [("Rail", (85*sign, 0, 106), (16, 354, 16)),
                                 ("End", (0, 187.5*sign, 106), (182, 21, 16))]:
            m.collider(axis+str(i), site, size, "Beech")
        for axis, site, size in [("Long", (74*sign, 0, 105), (6, 354, 12)),
                                 ("Short", (0, 174*sign, 105), (142, 6, 12))]:
            m.part(axis+str(i), box(*site, *size), "Cushion")
            m.collider(axis+str(i), site, size, "Cushion")
        diamond = box(0, 0, 114.03, 3.4, 3.4, .06).rotate((0, 0, 45))
        sights.extend(diamond.translate((85*sign, 43*j, 0)) for j in range(-3, 4))
        sights.extend(diamond.translate((36*j, 187*sign, 0)) for j in range(-1, 2))
        m.detail(f"Spot{i}", disk(0, 85.5*sign, 99.015, 1.9, .03), "Ivory")
    m.detail("Sights", union(sights), "Ivory")
    # A brass scoring strip along the far rail moves the centre of gravity
    # slightly rearwards. The same casting is present in every layout.
    bar = plate(88, 0, 75, 10, 286, 14, 3, .6)
    m.part("ScoreBar", bar, "Brass")
    m.convex_collider("ScoreBar", bar, "Brass")
    m.detail("Ticks", union(box(93.02, y, 77, .04, .65, 5 if y % 30 else 8)
                            for y in range(-132, 133, 6)), "Charcoal")
    m.detail("Badge", place(text_solid("C A R O M", 5.6), (-93.02, 0, 88), "-x"), "Ivory")
    m.frame("PlayingSurface", (0, 0, 99))
    variants = {}
    for name, x, y in feet:
        post = disk(x, y, 49, 14, 58)
        flange = disk(x, y, 80, 16, 4)
        tube = post + flange - disk(x, y, 48, 11.5, 58)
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
    smooth_turns(m, "CapScrews", "Bed", "Rails", *(name+"Post" for name, _, _ in feet))
    m.export([
        "396 x 186 mm pocketless miniature carom table with a loose ball.",
        "A wood bed with thin cloth, rubber cushions and a brass scoring strip.",
        "One locked stem sits deeper in its tube. Pads are flat and 20 mm across.",
        "The cushion face is planar and the outer rail corners use box contacts.",
        ESTIMATES,
    ], [BEECH, STEEL, ALUMINIUM, SILICONE], variants, variant_set="Feet")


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
    # The table is much heavier than the loose shim.
    # Converge the contact velocities between the two inclined surfaces.
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", solverVelocityIterationCount=16)
    stage.GetRootLayer().Save()


def build():
    billiards()
    ball()
    wedge()


if __name__ == "__main__":
    build()
