"""Countertop single-slice toaster, bread and glazed breakfast plate."""

import numpy as np
from manifold3d import CrossSection, Manifold
from pxr import Gf, Sdf, UsdLux

from code_assets_gen.finishes.maps import gradients, noise
from code_assets_gen.lighting import radiance
from .craft import (ABS, ESTIMATES, STEEL, disk, footpads, lathe, metal, rgb, rubber,
                    smooth_turns, text_solid)
from .instrument_parts import Assembly
from .model import Model, box, face, plate, rounded, union
from .surface import _png, colour_map
from .trim import data_plate, place, ring, screws, sticker

# Original design. These references illustrate the single-slot form factor
# and manual lift lever on separate commercial appliances.
COMPACT = "https://en.russellhobbs.com/product/compact-toaster"
LIFT = ("https://www.breville.com/content/dam/breville/au/en/assets/miscellaneous/"
        "instruction-manual/toasters/BTA730-instruction-manual.pdf#page=19")
NOTES = [
    ESTIMATES,
    "The compact shell surrounds a 126 mm slot. Insulation and electrics are included "
    "in the effective case density. The external supply and wiring are omitted.",
    "The lever and carrier are a single guided link. Gravity lowers it through a passive "
    "damper. Raising the rack opens the heater switch. Bread is a separate rigid body.",
    "The element and amber pilot light share one switch. Only the bread's cut "
    "faces brown in the accelerated, two-sided heat model. No steam, charring debris or fire.",
]
SOURCES = [COMPACT, LIFT, ABS, STEEL]


def sandwich_slice():
    m = Model("sandwich_slice", "Slice")
    m.material("Crust", rgb("ac551d"), .69, 0., 265., (.68, .52), .06)
    m.material("Crumb", rgb("fff6df"), .86, 0., 203., (.68, .52), .06)
    m.finish(["Crust"], tile_mm=57, pattern="cork")
    m.finish(["Crumb"], tile_mm=106, pattern="felt")

    # Irregular gas cells have dark interiors and a raised edge. A separate
    # multiplier on the base colour changes with heat without moving the grain.
    rng = np.random.default_rng(m.finish_seed)
    pores = noise(rng, 512, 2.25) + .39*noise(rng, 512, .88)
    holes = np.clip((pores-1.12)*1.9, 0., 1.)
    edge = np.exp(-((pores-.86)/.28)**2)
    grain = noise(rng, 512, .63)
    h = .28*grain + .27*edge - 1.6*holes
    n = np.dstack((gradients(h), np.ones_like(h)))
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    m.textures["normal_felt.png"] = _png(.5 + .5*n)
    m.textures["roughness_felt.png"] = _png(.50 - .12*holes + .06*grain)
    flecks = .07*grain + .065*noise(rng, 512, 15.) - .49*holes + .08*edge
    m.textures["basecolor_Crumb.png"] = colour_map(rgb("efe8d6"), flecks)

    # Flat cut faces and base, slightly flared shoulders and a domed top.
    cap = rounded(98, 34, 16).translate((0, 32))
    outline = (cap + rounded(88, 82, 4.8).translate((0, -9))).offset(-2.).offset(2.)

    def extrude(profile):
        return profile.extrude(19.).translate((0., 0., -9.5)).rotate((90, 0, 90))

    crumb = outline.offset(-3.3)
    m.part("Crust", extrude(outline-crumb), "Crust")
    m.part("SoftCentre", extrude(crumb), "Crumb")
    smooth_turns(m, "Crust")
    # One flat contact face per side prevents seams across the pinch.
    contact = [(-39., -50.), (39., -50.), (44., -46.), (49., 31.),
               (46., 42.), (36., 49.), (-36., 49.), (-46., 42.), (-49., 31.), (-44., -46.)]
    m.convex_collider("Slice", extrude(CrossSection([contact])), "Crumb", cook_scale=4.)
    m.frame("Base", (0, 0, -50.))
    m.frame("Grip", (0, -24., 27.))
    m.export([ESTIMATES,
              "19 mm sandwich slice with a denser crust. Density includes air pockets. "
              "One rigid hull bridges the shallow waist of the slice. Local compression, "
              "evaporation and changes in mass during browning are neglected."], [])


def breakfast_plate():
    m = Model("breakfast_plate", "Plate")
    for name, colour in (("Ivory", "f4ecdb"), ("Cobalt", "244c86")):
        m.material(name, rgb(colour), .26, 0., 2240., (.51, .36), .04)
    m.finish(["Ivory", "Cobalt"], tile_mm=78., pattern="glaze")
    m.gloss(["Ivory", "Cobalt"], roughness=.17)
    profile = [(0, 4), (49, 4), (50, 3.5), (51, .5), (52, 0), (55, 0),
               (56, 1), (57, 3.6), (59, 4), (79, 4), (85, 4.6), (92, 6.3),
               (108, 12), (111, 13.5), (112, 15), (111.7, 16.2), (110.5, 17.1),
               (108.8, 17.2), (91, 10.7), (86, 9.4), (81, 9), (0, 9)]
    ceramic = lathe(profile, 128)
    stripes = union(ring(r, width, 19., 128) for r, width in ((110., 4.3), (99., 1.5)))
    blue, ivory = ceramic.split(stripes)
    m.part("China", ivory, "Ivory")
    m.part("Rings", blue, "Cobalt")
    smooth_turns(m, "China", "Rings")
    foot = disk(0., 0., 2, 55., 4)
    m.convex_collider("Foot", foot, "Ivory")
    m.convex_collider("Well", disk(0., 0., 6.5, 81., 5), "Ivory")
    # The sloping rim is open. Each trapezoid follows the inside slope.
    for i in range(24):
        wedge = CrossSection([[(0, 0), (120, -15.81), (120, 15.81)]]).extrude(20)
        m.convex_collider(f"Lip{i}", ceramic ^ wedge.rotate((0, 0, 15*i))
                          - disk(0, 0, 10, 81, 22, 128), "Ivory")
    m.frame("Well", (0, 0, 9))
    m.export([ESTIMATES, "Turned stoneware. The foot ring has a flat contact proxy. "
              "Twenty-four radial sections preserve the shallow recess and raised rim."], [])


def appliance_shell():
    m = Model("slot_toaster/Housing", "Housing")
    rubber(m)
    metal(m)
    m.material("Enamel", rgb("227771"), .32, .18, 326., (.44, .34))
    m.material("Graphite", rgb("25282a"), .45, .04, 695., (.54, .35))
    m.finish(["Enamel"], tile_mm=58., pattern="powder")
    m.finish(["Graphite", "Rubber"], tile_mm=42.)
    m.finish(["Steel", "Aluminium"], tile_mm=93., pattern="brushed")
    m.gloss(["Enamel"], roughness=.22)
    heater = m.coating("Element", rgb("9e3216"), .68, .3)
    heater.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(.98, .08, .006))
    m.coating("Lettering", rgb("f7e5bd"), .34, .1)
    footpads(m, 42., 79., (18., 19., 4.))
    base = plate(0, 0, 10.5, 115, 195, 13, 24, 1.4)
    m.part("Base", base, "Graphite")
    m.convex_collider("Base", base, "Graphite")

    # End cut-out for the lift stem. Its return runs behind the heater cage.
    bore = plate(0, 0, 87, 38, 126, 154, 3)
    return_slot = box(0, 73, 78, 12, 21, 120) + box(0, 92, 91, 12, 21, 94)
    cavity = bore + return_slot
    shoulder = [plate(0, 0, 17+h/2, w, w+80, h, r) for w, h, r in (
        (118., 6., 26.), (120., 119., 27.), (119., 123., 26.5),
        (115., 127., 25.), (109., 129., 22.), (102., 130., 19.))]
    shell = Manifold.batch_hull(shoulder)
    m.part("Shell", shell-cavity, "Enamel")
    lid = plate(0, 0, 148., 103., 183., 2., 19., .5)
    m.part("Rim", lid-bore, "Steel")
    rolled = plate(0, 0, 149.5, 49, 139, 1., 6., .33) - plate(0, 0, 149., 31., 122., 4., 3.)
    m.part("SlotLip", rolled, "Steel")
    smooth_turns(m, "Shell", "Base", "Rim", "SlotLip")

    # Side and end walls leave both slots open in the collision model.
    outside = shell + lid
    for s in (-1, 1):
        suffix = "Near" if s < 0 else "Far"
        side = outside ^ box(39.5*s, 0, 83, 41., 205., 140.)
        m.convex_collider(suffix, side, "Enamel")
        m.collider(suffix+"Lip", (s*20., 0., 149.5), (9., 124., 1.), "Steel")
        m.collider(suffix+"End", (0, 65.*s, 149.5), (47., 8., 1.), "Steel")
        m.collider(suffix+"Post", (12.5*s, 81.5, 82.), (13., 37., 130.), "Enamel")
    m.collider("ShortWall", (0, -81.5, 82), (38, 37., 130.), "Enamel")
    m.collider("CrossPiece", (0, 81.5, 143.5), (12., 37., 11.), "Enamel")

    for s, name in ((-1, "Left"), (1, "Right")):
        panel = box(s*18.3, 0, 82, 1.4, 120, 126)
        m.part(name+"Liner", panel, "Graphite")
        m.collider(name+"Liner", (s*18.3, 0, 82), (1.4, 120, 126), "Graphite")
        elements = union(box(s*17.5, 0., z, .36, 112., 1.3) for z in range(25, 145, 8))
        m.detail(name+"Elements", elements, "Element")
        # Stainless guard wires and two rails guide the slice without gripping it.
        for i, y in enumerate(range(-50, 51, 20)):
            m.capsule_collider(f"{name}Wire{i}", (s*13., y, 83.), 1., 120., "Steel", axis="Z")
        wires = union(disk(s*13, y, 83., 1., 120., 16) for y in range(-50, 51, 20))
        m.detail(name+"Wires", wires, "Steel")
        for z in (22, 144):
            rail = box(s*14.85, 0, z, 5.5, 120, 2)
            m.part(name+f"Rail{z}", rail, "Steel")
            m.collider(name+f"Rail{z}", (s*14.85, 0, z), (5.5, 120, 2), "Steel")

    m.detail("GuideTrim", place(plate(0, 0, .55, 18, 103, 1.1, 6., .4)
                                - box(0, 0, 0, 12, 97, 4), (0, 100, 89.5), "y"), "Graphite")
    m.detail("PowerRing", place(ring(7.2, 2.1, .8), (-60., 49., 96.), "-x"), "Steel")
    m.coating("Amber", rgb("772610"), .34, .04)
    m.detail("Lens", place(disk(0, 0, .51, 5.1, 1.02), (-60., 49., 96.), "-x"), "Amber")
    pilot = UsdLux.DiskLight.Define(m.geometry, "/Housing/Pilot")
    pilot.AddTranslateOp().Set(Gf.Vec3d(-.06118, .049, .096))
    pilot.AddRotateYOp().Set(90.)
    pilot.CreateRadiusAttr(.0049)
    radiance(pilot, 6500., 5600.)
    pilot.CreateColorAttr(Gf.Vec3f(1., .12, .008))
    m.detail("Logo", place(text_solid("DAYBREAK", 7.3), (-60., -6., 96.), "-x"), "Lettering")
    m.detail("Cooling", union(face(-60., y, 36., .5, 3, 15, 1.45)
                             for y in range(-49, 50, 7)), "Graphite")
    blade = face(-57.55, 0., 10.5, .95, 113., 8., 1.35)
    m.detail("CrumbTray", blade, "Steel")
    m.detail("PullTab", face(-58.55, 0., 10.5, 1.2, 41., 5., 1.8), "Graphite")
    screws(m, "Back", ((60, y, 39) for y in (-52., 52.)), "Steel", "Graphite", side="x")
    sticker(m, "Model", (60, 0, 68), 54, 18, data_plate("D1", "SINGLE SLOT  /  730 W"), side="x")
    m.frame("Slot", (0, 0, 150.))
    m.export(NOTES, SOURCES)


def carriage():
    m = Model("slot_toaster/Carriage", "Carriage")
    metal(m)
    m.material("Ivory", rgb("f3dfaf"), .39, .02, 1050., (.78, .62))
    m.finish(["Ivory"], tile_mm=26.)
    m.finish(["Steel", "Aluminium"], tile_mm=64., pattern="brushed")
    platform = plate(0, 7., -1., 20., 110., 2., 2.)
    slots = union(plate(0., y, 0., 13., 5., 6., 1.6) for y in range(-40, 51, 10))
    m.part("Tray", platform-slots, "Aluminium")
    m.collider("Tray", (0, 7, -1), (20., 110., 2.), "Aluminium")
    frame = [((0, 70., -1.), (8., 16., 2.)), ((0, 76., 11.5), (8., 4., 23.)),
             ((0, 96., 25.), (8., 44., 4.))]
    for i, (xyz, dims) in enumerate(frame):
        m.part(f"Strut{i}", box(*xyz, *dims), "Steel")
        m.collider(f"Strut{i}", xyz, dims, "Steel")
    knob = plate(0., 134., 25., 30., 32., 20., 5., 1.8)
    m.part("Knob", knob, "Ivory")
    m.collider("Knob", (0., 134., 25.), (30., 32., 20.), "Ivory")
    m.detail("Flutes", union(plate(0., y, 35.3, 19., 1.5, .6, .64, .15)
                             for y in range(125, 145, 4)), "Ivory")
    m.frame("Lever", (0., 134., 25.))
    m.export(NOTES + ["The thin rack is perforated, with one continuous contact plane."], SOURCES)


def build():
    sandwich_slice()
    breakfast_plate()
    appliance_shell()
    carriage()
    toaster = Assembly("slot_toaster", "Toaster")
    shell = toaster.body("Housing")
    rack = toaster.body("Carriage", (0, 0, 24.))
    toaster.bearing("Lift", shell, rack, "Z", (0, 0, 24.), (0., 86.), damping=4.8)
    toaster.save(NOTES, SOURCES)


if __name__ == "__main__":
    build()
