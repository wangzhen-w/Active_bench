"""Countertop herb irrigation, independent stop valves and a paper-faced sponge."""

from manifold3d import Manifold
import numpy as np

from code_assets_gen.curves import tube
from code_assets_gen.finishes.maps import noise
from code_assets_gen.rooms.pantry_greens import leaf
from .craft import (ABS, ESTIMATES, STEEL, disk, footpads, lathe, rgb, rubber, smooth_turns, text_solid)
from .instrument_parts import Assembly, link
from .model import Model, box, face, plate, shaft, union
from .surface import colour_map, surface_maps
from .trim import place, surround


# Analogues for the independent branch valves and the paper towel test.
SPLITTER = "https://www.orbitonline.com/products/orbit-xl-2-way-garden-hose-splitter"
PAPER_TEST = "https://info.crystalquest.com/how-do-i-test-my-under-sink-system-for-leaks"


def reservoir(m):
    m.material("Jade", rgb("50817a"), .42, .08, 577., (.47, .32))
    m.material("Mint", rgb("bbd1bd"), .38, .04, 818., (.38, .29))
    m.material("Outlet", rgb("263638"), .49, .03, 810., (.53, .39))
    m.material("Union", rgb("b28048"), .35, .78, 3530., (.4, .28))
    m.material("Pipe", rgb("c6985c"), .34, .73, 2480., (.41, .31))
    m.finish(["Jade", "Mint"], tile_mm=64, pattern="powder")
    m.finish(["Union", "Pipe"], tile_mm=46, pattern="brushed")
    m.finish(["Outlet", "Rubber"], tile_mm=53)
    for i, x in enumerate((22., 154.)):
        for j, y in enumerate((-96., 96.)):
            foot = plate(x, y, 2.5, 31., 22., 5., 6., .6)
            m.part(f"Foot{i}{j}", foot, "Rubber")
            m.convex_collider(f"Foot{i}{j}", foot, "Rubber")
    for key, p, size, r, mat in (
        ("Base", (88., 0., 14.), (176., 236., 18.), 14., "Jade"),
        ("Pump", (112.5, 0., 49.), (121., 211., 52.), 13., "Jade"),
        ("Tank", (127.5, 0., 147.5), (91., 210., 145.), 15., "Mint"),
        ("Cover", (127.5, 0., 223.), (93., 212., 6.), 16., "Jade"),
        ("Grip", (128., 0., 230.), (16., 89., 8.), 7., "Jade"),
    ):
        stock = plate(*p, *size, r, 1.35)
        m.part(key, stock, mat)
        m.convex_collider(key, stock, mat)
    m.detail("Gasket", surround(91.2, 210.2, 15.1, .35, 1.4).translate((127.5, 0., 218.3)), "Outlet")
    m.detail("Name", place(text_solid("DRIP", 13., .15), (82., 0., 165.), "-x"), "Jade")
    m.detail("Rule", box(81.94, 0., 151., .14, 53., .65), "Jade")
    m.detail("Sight", face(81.82, 78., 171., .42, 13., 81., 5.5), "Outlet")
    m.coating("Level", rgb("6cbaca"), .20)
    m.detail("Water", face(81.51, 78., 165., .32, 8.5, 63., 3.), "Level")
    m.detail("Ticks", union(box(81.73, 66.5, z, .57, 6.2 if z % 20 == 0 else 3.8, .9)
                            for z in range(140, 211, 10)), "Jade")
    m.detail("Vents", union(box(173., y, 46., .35, 2., 29.) for y in range(-70, 71, 7)), "Outlet")
    m.coating("Drop", rgb("50bed2"), .17)
    smooth_turns(m, "Tank", "Pump", "Base", "Cover", "Grip")


def branch(m, i, side):
    y = side*54.
    # The metal fittings project over a clear space. The union seam is the
    # low point and is in physical contact with a pad pushed up from below.
    for name, x, radius, length, material in (
        ("Outlet", 75., 14., 14., "Jade"),
        ("Pipe", 14., 9.5, 108., "Pipe"),
        ("Body", -61., 17., 42., "Union"),
        ("Nut", -94.5, 18., 25., "Pipe"),
        ("Seam", -109., 20., 4., "Union"),
        ("Sleeve", -119.5, 15., 17., "Outlet"),
    ):
        body = shaft(x, y, 110., radius, length)
        if name == "Nut":
            body = disk(0., 0., 0., radius, length, 8).rotate((0, 90, 0)).translate((x, y, 110.))
        m.part(f"{name}{i}", body, material)
        m.convex_collider(f"{name}{i}", body, material)
    m.frame(f"Seam{i}", (-109., y, 90.))
    m.detail(f"Thread{i}", union(shaft(x, y, 110., 15.48, 1.4) - shaft(x, y, 110., 14.98, 1.6)
                                   for x in (-116., -120., -124.)), "Rubber")

    clip = shaft(20., y, 110., 11., 12.) - shaft(20., y, 110., 9.5, 14.)
    m.part(f"Clamp{i}", clip, "Jade")
    m.convex_collider(f"Clamp{i}", clip, "Jade")
    bracket = plate(20., y, 61., 12., 17., 76., 2.)
    m.part(f"Support{i}", bracket, "Jade")
    m.convex_collider(f"Support{i}", bracket, "Jade")
    stem = lathe([(0., 110.), (13., 110.), (13., 131.), (16., 131.), (16., 135.),
                  (10.3, 135.), (10.3, 145.7), (0., 145.7)]).translate((-61., y, 0.))
    stem -= shaft(-61., y, 110., 17., 42.)
    m.part(f"Stem{i}", stem, "Pipe")
    m.convex_collider(f"Stem{i}", stem, "Pipe")

    # Turn the tips toward the open soil in front of each plant. The
    # unbroken hose clears the leaves as well as the incoming sponge.
    outlet = disk(-169., side*164., 94., 6.2, 12.)
    line = tube([(-128., y, 110.), (-137., y, 110.), (-149., side*59., 110.),
                 (-154., side*73., 110.), (-154., side*96., 110.), (-154., side*128., 110.),
                 (-156., side*142., 110.), (-165., side*154., 110.), (-169., side*162., 106.),
                 (-169., side*164., 100.)],
                6.4, steps=64, sides=18)
    line -= shaft(-119.5, y, 110., 15., 17.) + outlet
    m.part(f"Tube{i}", line, "Outlet")
    m.capsule_collider(f"Elbow{i}", (-138., side*56., 110.), 6.4, 24., "Outlet", axis="X")
    m.capsule_collider(f"Run{i}", (-154., side*102., 110.), 6.4, 71., "Outlet", axis="Y")
    sphere = Manifold.sphere(6.4, 16)
    arc = [(-154., side*137., 110.), (-166., side*156., 109.), (-169., side*164., 101.)]
    for j, (a, b) in enumerate(zip(arc, arc[1:])):
        m.convex_collider(f"Bend{i}{j}", (sphere.translate(a)+sphere.translate(b)).hull(), "Outlet")
    m.part(f"Nozzle{i}", outlet, "Outlet")
    m.convex_collider(f"Nozzle{i}", outlet, "Outlet")
    m.detail(f"Bore{i}", disk(-169., side*164., 87.96, 2.1, .11), "Ink")
    m.frame(f"Emitter{i}", (-169., side*164., 88.))
    smooth_turns(m, *(f"{name}{i}" for name in
                      ("Pipe", "Body", "Seam", "Sleeve", "Stem", "Clamp", "Tube", "Nozzle")))


def station():
    folder = "irrigation_station"
    m = link(folder, "Body", ("Rubber", "Ink"))
    reservoir(m)
    for i, side in enumerate((1, -1)):
        branch(m, i, side)
    m.export([
        "Original benchtop drip unit with two independent taps and two short, preformed outlets.",
        "Bulk densities include water and hidden cavities. The hoses retain their form over a single inspection.",
        "Pressure is approximately constant over the task. Visible drops are a flow indicator without a liquid solver.",
        "A slow weep wets the underside of a union. It becomes evident on a dry absorbent surface.",
        ESTIMATES,
    ], [SPLITTER, PAPER_TEST, ABS, STEEL])
    for name in ("Left", "Right"):
        m = link(folder, name, ("Amber", "Steel", "Ink"), brushed=True)
        bar = plate(0, 0, 0, 60., 18., 22., 4., 1.2)
        cap = disk(0, 0, 10.75, 6., 2.)
        m.part("Lever", bar-cap, "Amber")
        m.part("Nut", cap, "Steel")
        m.convex_collider("Grip", bar, "Amber")
        for i, side in enumerate((-1, 1)):
            m.detail(f"Line{i}", plate(side*18, 0., 11.08, 14., 2., .16, .7), "Ink")
        m.detail("Slot", box(0., 0., 11.79, .9, 8., .1), "Ink")
        m.export(["Short moulded lever with an exposed fastener and a line along the flow axis.", ESTIMATES],
                 [ABS, STEEL, SPLITTER])
    unit = Assembly(folder, "Irrigation")
    body = unit.body("Body")
    for name, y, stops in (("Left", 54., (-90., 0.)), ("Right", -54., (0., 90.))):
        pivot = (-61., y, 157.)
        handle = unit.body(name, pivot)
        unit.bearing(name+"Valve", body, handle, "Z", pivot, stops, angular=True, damping=.055)
    unit.save(["Damped quarter-turn bearings with hard stops. Both levers start parallel to the supply pipes."],
              [SPLITTER])


def seedling():
    m = Model("herb_pot", "Seedling")
    m.material("Pot", rgb("b76b44"), .81, 0., 1930., (.56, .42))
    m.material("Soil", rgb("573a29"), .89, 0., 670.)
    m.finish(["Pot"], tile_mm=63, pattern="glaze")
    m.finish(["Soil"], tile_mm=23, pattern="cork")
    for name, colour in (("Fern", "447938"), ("Mint", "6ba83f"), ("Light", "88be49")):
        m.coating(name, rgb(colour), .57)
    pot = lathe([(0., 0.), (36., 0.), (37., 2.), (43., 45.), (46., 45.),
                 (46., 57.), (45., 58.), (41., 58.), (40., 49.), (32., 5.), (0., 5.)])
    soil = lathe([(0., 5.), (31.95, 5.), (39.95, 49.), (40.22, 51.8), (0., 51.8)])
    m.part("Clay", pot, "Pot")
    m.part("Earth", soil, "Soil")
    m.convex_collider("Pot", pot, "Pot")
    smooth_turns(m, "Clay", "Earth")
    rng = np.random.default_rng(75)
    grains = []
    for _ in range(45):
        x, y = rng.uniform(-28., 28., 2)
        grains.append(Manifold.sphere(rng.uniform(1.2, 2.4), 8).scale((1., .8, .72)).translate((x, y, 51.6)))
    m.detail("Mulch", union(grains), "Soil", angle=0)
    for i, (dx, dy, high) in enumerate(((18., 11., 106.), (23., -8., 97.), (32., 0., 112.))):
        stem = tube([(15., dy*.5, 51.), (19., dy*.8, 73.), (dx, dy, high)], .97, steps=12)
        m.detail(f"Stem{i}", stem, "Fern")
        for j in range(5):
            length = float(rng.uniform(31., 59.))
            blade, vein = leaf(length, length*.31, 6., rng.uniform(-6., 6.))
            turn = (float(rng.uniform(4., 27.)), 0., -88.+120.*j+i*37.)
            pos = (dx, dy, high-j*6.5)
            for label, stock, mat in (("Leaf", blade, ("Mint", "Fern", "Light")[j % 3]), ("Vein", vein, "Light")):
                body = stock.scale((.56, .56, .52)).rotate(turn).translate(pos)
                m.detail(f"{label}{i}{j}", body, mat, angle=0)
    m.export(["Glazed terracotta planter and potting mix with a young basil plant.",
              "Light foliage is represented as surface detail, with mass lumped into the soil.", ESTIMATES],
             [SPLITTER])


def wet_fibres(m):
    # Saturated tissue reveals the underlying sponge. The advancing moisture
    # front leaves a lighter irregular transition through the paper fibres.
    m.coating("Wet", rgb("316967"), .54)
    m.finish(["Wet"], tile_mm=31, pattern="paper", print_layer=True)
    grain, _, _ = surface_maps("paper", m.finish_seed)
    y, x = np.mgrid[-1.:1.:512j, -1.:1.:512j]
    contrast = noise(np.random.default_rng(378), 512, 7.)
    radius = np.hypot(x, y) + .035*contrast
    alpha = np.clip((.98-radius)/.23, 0., 1.)*(.79+.21*np.exp(-4.*radius**2))
    dry, wet = np.array(rgb("f4eed7")), np.array(rgb("316967"))
    colour = dry + alpha[..., None]*(wet-dry)
    m.textures["basecolor_Wet.png"] = colour_map(colour, grain + .067*contrast)


def sponge():
    m = Model("sponge_wand", "Pad")
    m.material("Grip", rgb("294649"), .48, .0, 469., (.94, .76))
    m.material("Plate", rgb("375759"), .44, .0, 790., (.46, .41))
    m.material("Foam", rgb("288b8b"), .75, .0, 115., (.56, .43))
    m.material("Paper", rgb("f4eed7"), .88, .0, 360., (.35, .28), .02, spring=(390., 1.35))
    m.finish(["Grip", "Plate"], tile_mm=41)
    m.finish(["Foam"], tile_mm=24, pattern="cork")
    m.finish(["Paper"], tile_mm=45, pattern="paper")
    wet_fibres(m)
    backing = plate(0., 0., 2.5, 58., 164., 5., 9., .72)
    m.part("Backing", backing, "Plate")
    m.collider("Base", (0, 0, 2.5), (56., 158., 5.), "Plate")
    neck = box(-36., 0., 3., 14., 26., 6.)
    m.part("Neck", neck, "Plate")
    m.collider("Neck", (-36., 0., 3.), (14., 26., 6.), "Plate")
    handle = plate(-74., 0., 13., 62., 24., 26., 4.6, .8)
    m.part("Grip", handle, "Grip")
    m.convex_collider("Handle", handle, "Grip")
    m.frame("Handle", (-74., 0., 15.5))
    m.detail("Ribs", union(box(x, 0., 25.95, 1.5, 18., .68) for x in range(-93, -52, 5)), "Plate")
    m.part("Sponge", plate(0., 0., 15., 57., 162., 20., 8., .7), "Foam")
    m.part("Sheet", plate(0., 0., 25.5, 57., 162., 1., 8.), "Paper")
    m.collider("Pad", (0., 0., 15.5), (56., 158., 21.), "Paper")
    m.frame("Face", (0., 0., 26.))
    m.export([
        "Short rigid handle and backing, with a dry absorbent paper face over a teal cellulose sponge.",
        "The contact material is compliant. Wet paper reveals the darker backing. Water mass is neglected.",
        ESTIMATES,
    ], [PAPER_TEST, ABS])


def tray():
    m = Model("towel_tray", "Tray")
    m.material("Plastic", rgb("ece5ce"), .45, .0, 1090., (.42, .31))
    rubber(m)
    m.finish(["Plastic", "Rubber"], tile_mm=55)
    footpads(m, 63., 83., (22., 13., 2.))
    shell = plate(0, 0, 8.5, 168., 194., 13., 12., 1.) - plate(0, 0, 12., 161., 187., 14., 9.)
    m.part("Tray", shell, "Plastic")
    m.collider("Floor", (0., 0., 3.5), (163., 188., 3.), "Plastic")
    for i, sign in enumerate((-1., 1.)):
        m.collider(f"End{i}", (sign*82.25, 0., 10.), (3.5, 178., 10.), "Plastic")
        m.collider(f"Side{i}", (0., sign*95.25, 10.), (152., 3.5, 10.), "Plastic")
    m.frame("Rest", (38., 0., 5.))
    m.export(["Shallow drip tray for the handheld sponge.", ESTIMATES], [ABS])


def build():
    station()
    seedling()
    sponge()
    tray()


if __name__ == "__main__":
    build()
