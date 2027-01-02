"""A stopped, belt-driven compressor pump on a service skid and a two-pad dipstick wiper.

Original geometry and artwork. The references illustrate how the mechanisms work.
Dimensions below are millimetres. The pump head, oil dispenser and hose share a rigid base.
"""

from math import cos, pi, sin

from manifold3d import CrossSection, Manifold
import numpy as np
from pxr import UsdGeom

from code_assets_gen.curves import tube
from .craft import (ABS, ALUMINIUM, ESTIMATES, STEEL, disk, footpads, lathe, metal, rgb, rubber,
                    smooth_turns, text_solid, wrap_grain)
from .instrument_parts import Assembly
from .model import Model, box, face, plate, shaft, union
from .trim import data_plate, place, ring, screws, sticker, surround


BREATHER = ("https://www.toolservicenet.com/i/BOSTITCH/GLOBALBOM/QU/CWC100/0/"
            "Instruction_Manual/EN/175776REVA_CWC100.pdf#page=4")
TRANSFER = "https://www.tech-hose.co.uk/storage/pdf/2024/fuelling_lubrication_wash_down_and_misting/transfer_pumps.pdf#page=4"
WIPER = "https://www.richbrook.co.uk/product/dipstick-wiper/"
SUMP = (-49., -76.)
BOTTLE = (-30., 107.)


def bolt(x, y, z, r=4.):
    head = disk(x, y, z+1.3, r, 2.6, 32)
    return head - disk(x, y, z+2.6, r*.51, 2.8, 6)


def crankcase(m):
    """The gauge seats at 102. The flat-bottomed 68 by 90 well starts at 18."""
    x, y = SUMP
    footpads(m, 90., 150., (28., 24., 5.))
    deck = plate(0, 0, 8, 222, 340, 6, 18, 1.)
    m.part("Skid", deck, "Graphite")
    m.convex_collider("Skid", deck, "Graphite")
    m.detail("DeckEdge", surround(213, 331, 14, 1.15).translate((0, 0, 11)), "Aluminium")
    m.detail("FootBolts", union(bolt(s*90, t*150, 11.) for s in (-1, 1) for t in (-1, 1)), "Steel")

    body = plate(x, y, 48.5, 82, 104, 75, 11, 1.8)
    cavity = plate(x, y, 53., 68., 90., 70., 4.)
    m.part("Sump", body-cavity, "Blue")
    m.collider("Floor", (x, y, 14.5), (78., 100., 7.), "Blue")
    for i, s in enumerate((-1., 1.)):
        m.collider(f"Wall{i}", (x+s*37.5, y, 52.), (7., 92., 68.), "Blue")
        m.collider(f"End{i}", (x, y+s*48.5, 52.), (68., 7., 68.), "Blue")
    # The reference charge supplies nominal inertia. A separate optical free
    # surface follows the charge inside the dark sump during an episode.
    m.part("Charge", plate(x, y, 32., 67.99, 89.99, 28., 4.), "Oil")
    UsdGeom.Imageable(m.geometry.GetPrimAtPath(m.root+"/Visuals/Charge")).MakeInvisible()
    m.frame("Well", (x, y, 18.))
    m.frame("Seat", (x, y, 22.))
    slot = box(x, y, 94., 13., 34., 20.)
    lid = plate(x, y, 90., 82., 104., 6., 11., .85)
    gasket = plate(x, y, 86.5, 81., 103., 1., 10.)
    m.part("Cover", lid-slot, "Blue")
    m.part("Seal", gasket-slot, "Rubber")
    boss = lathe([(0, 93), (26., 93), (26., 99.5), (23.5, 102.), (0, 102.)]).translate((x, y, 0))
    m.part("Bushing", boss-slot, "Aluminium")
    # Keep both the cover and the bushing open. The four flat ledges
    # at the top of the bushing carry the flange of the removable plug.
    for i, s in enumerate((-1., 1.)):
        m.collider(f"LidSide{i}", (x+s*23.75, y, 89.5), (34.5, 96., 7.), "Blue")
        m.collider(f"LidEnd{i}", (x, y+s*34.5, 89.5), (13., 35., 7.), "Blue")
        m.collider(f"SeatSide{i}", (x+s*14.75, y, 97.5), (16.5, 31., 9.), "Aluminium")
        m.collider(f"SeatEnd{i}", (x, y+s*20.5, 97.5), (26., 7., 9.), "Aluminium")
    m.detail("SealLine", ring(21.7, .82).translate((x, y, 102)), "Graphite")
    m.detail("CoverBolts", union(bolt(x+s*31., y+t*42., 93.) for s in (-1, 1) for t in (-1, 1)), "Steel")
    m.detail("OilPort", text_solid("OIL", 6., .12).rotate((0, 0, -90)).translate((x-32, y, 93)), "Ivory")
    sticker(m, "Serial", (-90., y, 60.), 74., 24.5, data_plate("C - 24", "AIR   /   SINGLE STAGE"), side="-x")
    screws(m, "Rivets", [(-90., y+dy, 60.) for dy in (-40., 40.)], "Steel", "Rubber", side="-x")
    drain = place(disk(0, 0, 3.5, 8., 7., 6), (-90., y, 31.), "-x")
    m.part("Drain", drain, "Brass")
    m.convex_collider("Drain", drain, "Brass")
    ribs = [face(-90.9, y+dy, 31., 1.8, 3., 22., 1.) for dy in (-37., -27., -17., 17., 27., 37.)]
    m.detail("CastRibs", union(ribs), "Blue")
    smooth_turns(m, "Skid", "Sump", "Cover", "Bushing")


def cylinder(m):
    x, y = 36., -76.
    shoe = plate(x, y, 16., 86., 129., 10., 8., 1.2)
    m.part("Shoe", shoe, "Blue")
    m.convex_collider("Shoe", shoe, "Blue")
    m.detail("Anchors", union(bolt(x+s*29., y+t*56., 21., 5.) for s in (-1, 1) for t in (-1, 1)), "Steel")
    lower = plate(x, y, 64., 88., 95., 86., 16., 2.2)
    m.part("Crank", lower, "Cast")
    m.convex_collider("Crank", lower, "Cast")
    for i, sign in enumerate((-1, 1)):
        boss = place(lathe([(0., 0.), (31., 0.), (30., 2.), (24., 3.), (23., 5.), (0., 5.)]),
                     (x, y+sign*47.5, 65.), "y" if i else "-y")
        m.part(f"Hatch{i}", boss, "Blue")
        m.convex_collider(f"Hatch{i}", boss, "Blue")
        m.detail(f"HatchBolts{i}", union(place(bolt(18*cos(a), 18*sin(a), 0., 2.9),
                 (x, y+sign*52.5, 65.), "y" if i else "-y") for a in np.arange(6)*pi/3.), "Steel")
    # Short cooling fins, the cast cylinder and the head have different finishes.
    barrel = disk(x, y, 136., 32., 58.)
    fins = union(plate(x, y, h, 86., 83., 3.1, 17., .55) for h in range(109, 165, 7))
    m.part("Barrel", barrel, "Cast")
    m.part("Fins", fins-barrel, "Graphite")
    m.convex_collider("Barrel", plate(x, y, 136., 86., 83., 58., 17.), "Graphite")
    m.part("HeadSeal", plate(x, y, 165.75, 86., 83., 1.5, 13.), "Rubber")
    head = plate(x, y, 180., 88., 86., 27., 12., 2.)
    raised = union(plate(x, y+j, 199., 62. if abs(j) > 21 else 81., 4.6, 11., 2., .85)
                   for j in range(-32, 33, 8))
    m.part("Head", head, "Aluminium")
    m.part("TopFins", raised, "Aluminium")
    m.convex_collider("Head", head+raised, "Aluminium")
    m.detail("HeadBolts", union(bolt(x+s*36., y+t*31., 193.5, 4.7)
                               for s in (-1, 1) for t in (-1, 1)), "Steel")

    # Paper intake behind a slotted red shroud, discharge union on the far side.
    def port(shape, sign):
        return place(shape, (x, y+sign*43., 179.), "y" if sign > 0 else "-y")

    union_nut = disk(0, 0, 5., 11.7, 10., 6)
    nipple = lathe([(0, 10.), (8.8, 10.), (8.8, 18.), (10., 20.), (10., 24.),
                    (6., 24.), (6., 11.), (0., 11.)])
    m.part("Outlet", port(union_nut+nipple, 1), "Brass")
    m.convex_collider("Outlet", port(union_nut+nipple, 1), "Brass")
    m.detail("Threads", port(union(ring(9.3, .6, .9).translate((0, 0, z)) for z in (11, 13, 15, 17)), 1),
             "Brass")
    m.part("Intake", port(union_nut, -1), "Steel")
    can = lathe([(0., 10.), (27., 10.), (29., 12.), (29., 37.), (27., 39.), (0., 39.)])
    cartridge = disk(0., 0., 24.5, 26., 24.)
    openings = union(plate(0, 29., 24.5, 3.2, 8., 17., 1.2).rotate((0, 0, j*15.)) for j in range(24))
    m.part("Filter", port(cartridge, -1), "Paper")
    m.part("Shroud", port(can-cartridge-openings, -1), "Red")
    m.detail("FilterCap", port(bolt(0, 0, 39., 6.), -1), "Steel")
    m.convex_collider("Filter", port(can+union_nut, -1), "Red")
    smooth_turns(m, "Crank", "Barrel", "Fins", "Head", "TopFins", "Hatch0", "Hatch1", "Shroud", "Filter")


def pulley(m):
    """A disconnected belt sheave and cooling vanes on the stationary shaft."""
    y, z = SUMP[1], 79.
    spindle = shaft(98., y, z, 9., 36.)
    m.part("Shaft", spindle, "Steel")
    m.convex_collider("Shaft", spindle, "Steel")
    rim = lathe([(54., -9.), (63., -9.), (64., -8.), (64., -5.), (58., -2.),
                 (58., 2.), (64., 5.), (64., 8.), (63., 9.), (54., 9.)])
    hub = lathe([(9., -11.), (18., -11.), (18., 11.), (9., 11.)])
    spokes = []
    for i in range(7):
        vane = box(36., 0., 0., 40., 5., 14.).rotate((21., 0., 0.))
        spokes.append(vane.rotate((0., 0., i*360./7.)))
    wheel = place(rim+hub+union(spokes), (101., y, z), "x")
    m.part("Pulley", wheel, "Graphite")
    m.detail("Cap", place(bolt(0., 0., 0., 8.), (116., y, z), "x"), "Steel")
    # Preserve the open spaces between the seven vanes. Only the narrow
    # belt groove is bridged by the rim's contact surface.
    m.convex_collider("Hub", place(hub, (101., y, z), "x"), "Graphite")
    for i, vane in enumerate(spokes):
        m.convex_collider(f"Vane{i}", place(vane, (101., y, z), "x"), "Graphite")
    sector = CrossSection([[(54., -9.), (63., -9.), (64., -8.), (64., 8.), (63., 9.), (54., 9.)]])
    wedge = sector.revolve(4, 18.)
    for i in range(20):
        segment = place(wedge.rotate((0., 0., 18.*i)), (101., y, z), "x")
        m.convex_collider(f"Rim{i}", segment, "Graphite")
    smooth_turns(m, "Pulley", "Shaft")


def oil_pump(m):
    x, y = BOTTLE
    pad = disk(x, y, 13., 51., 4.)
    m.part("PumpFoot", pad, "Rubber")
    m.convex_collider("PumpFoot", pad, "Rubber")
    can = lathe([(0., 15.), (45., 15.), (47., 17.), (47., 20.), (46., 21.), (46., 94.),
                 (47., 95.), (47., 98.), (45., 100.), (29., 105.), (29., 108.), (0., 108.)])
    bore = disk(x, y, 117., 7.4, 66.)
    can = can.translate((x, y, 0))
    m.part("Bottle", can-bore, "Can")
    m.convex_collider("Bottle", can, "Can")
    for i, z in enumerate((20., 94.)):
        m.detail(f"Seam{i}", ring(47.2, .95, 1.4).translate((x, y, z-.7)), "Red")
    neck = lathe([(0., 108.), (30., 108.), (32., 110.), (32., 126.), (30., 128.),
                  (14., 128.), (14., 134.), (13., 136.), (0., 136.)]).translate((x, y, 0.))
    m.part("Cap", neck-bore, "Graphite")
    m.convex_collider("Cap", neck, "Graphite")
    m.detail("SealLip", ring(13., 5.8, 1.4).translate((x, y, 136.)), "Rubber")
    ridges = union(box(31.9, 0., 118., 1.4, 2., 12.).rotate((0., 0., a)) for a in range(15, 349, 9))
    m.detail("Knurl", ridges.translate((x, y, 0.)), "Graphite")
    # A curved printed band follows the tin. The label lies on the surface.
    band = ring(46.11, .14, 42.).translate((x, y, 35.))
    m.detail("Band", band, "Ivory")
    for i, (words, height, z) in enumerate((("OIL", 15., 63.), ("COMPRESSOR", 4.8, 46.))):
        def bend(v):
            a = v[0]/46.11
            r = 46.11+v[2]
            return (x-r*cos(a), y-r*sin(a), z+v[1])
        letters = text_solid(words, height, .10).refine_to_length(1.).warp(bend)
        m.detail(f"Label{i}", letters, "Graphite")
    low = ring(46.12, .15, 3.).translate((x, y, 31.))
    m.detail("RedLine", low, "Red")
    # Both fittings are threaded into the stationary parts, clear of the moving stem.
    fittings = []
    for name, base, normal in (("Feed", (2., y, 118.), "x"), ("Return", (-49., -24., 72.), "y")):
        fitting = disk(0., 0., 4.5, 12.5, 9., 6) + disk(0., 0., 15.75, 10., 13.5)
        if name == "Feed":
            fitting += disk(0., 0., -1.5, 9., 3.)
        ferrule = place(fitting, base, normal)-neck
        fittings.append(ferrule)
        m.part(name, ferrule, "Brass")
        m.convex_collider(name, ferrule, "Brass")
        m.detail(name+"Clamp", place(ring(10.75, .82, 6.), base, normal).translate(
            (14., 0., 0.) if normal == "x" else (0., 14., 0.)), "Steel")
    path = [(24., y, 118.), (44., y, 118.), (89., 103., 103.), (102., 80., 68.),
            (85., 51., 42.), (38., 42., 35.), (-14., 38., 51.), (-46., 23., 70.),
            (-49., 9., 72.), (-49., -2., 72.)]
    line = tube(path, 9.8, sides=24, steps=80)
    m.part("Supply", line-union(fittings), "Hose")
    for i, (a, b) in enumerate(zip(path, path[1:])):
        ends = [Manifold.sphere(9.8, 12).translate(pt) for pt in (a, b)]
        m.convex_collider(f"Hose{i}", Manifold.batch_hull(ends), "Hose")
    smooth_turns(m, "Bottle", "Cap", "Supply")
    wrap_grain(m, "Bottle", 46.)


def station():
    m = Model("compressor_pump/Case", "Case")
    metal(m)
    rubber(m)
    m.material("Blue", rgb("1e6e80"), .43, .12, 2700., (.47, .33))
    m.material("Red", rgb("ab4230"), .39, .08, 1180., (.49, .35))
    m.material("Cast", rgb("195866"), .49, .22, 1460., (.51, .32))
    m.material("Graphite", rgb("39424b"), .39, .53, 2700., (.47, .33))
    m.material("Can", rgb("c74429"), .34, .14, 810., (.45, .32))
    m.material("Hose", rgb("282a29"), .68, .01, 870., (.73, .53))
    m.material("Brass", rgb("d7a75e"), .32, .89, 8520., (.39, .29))
    m.material("Paper", rgb("bb9062"), .81, .0, 170.)
    m.material("Oil", rgb("4d1d06"), .15, .0, 870.)
    m.coating("Ivory", rgb("f9f1d6"), .46)
    m.finish(["Aluminium", "Steel", "Brass"], tile_mm=53, pattern="brushed")
    m.finish(["Cast", "Blue", "Graphite", "Can", "Red"], tile_mm=64, pattern="powder")
    m.finish(["Hose", "Rubber"], tile_mm=30)
    crankcase(m)
    cylinder(m)
    pulley(m)
    oil_pump(m)
    m.export([
        "Original stationary compressor with splash lubrication and a remote, hand-operated service pump.",
        "The casing includes a 68 by 90 mm constant-section oil well and a 13 by 34 mm breather slot.",
        "The cast crank housing and oil bottle use bulk densities. Oil transfers within the skid at fixed nominal inertia.",
        "The 15 mm ID hose holds over 40 ml. Its shape is fixed. Contact simplifies fins, the belt groove and tube bends.",
        "The disconnected shaft, intake and head are stationary. The oil line is separate from the discharge connection.",
        ESTIMATES,
    ], [BREATHER, TRANSFER, ALUMINIUM, STEEL])

    m = Model("compressor_pump/Plunger", "Plunger")
    metal(m)
    rubber(m)
    m.material("Red", rgb("c74429"), .36, .04, 1070., (.51, .34))
    m.coating("Ivory", rgb("fff4de"), .52)
    m.finish(["Steel"], tile_mm=39., pattern="brushed")
    m.finish(["Red", "Rubber"], tile_mm=32.)
    stem = disk(0., 0., -33., 7., 54.)
    key = lathe([(0., -6.), (26., -6.), (30., -3.), (30., 3.), (28., 5.), (0., 5.)])
    pad = disk(0., 0., 6., 25., 2.)
    m.part("Stem", stem, "Steel")
    m.part("Press", key, "Red")
    m.part("Grip", pad, "Rubber")
    m.convex_collider("Stem", stem, "Steel")
    m.convex_collider("Press", key+pad, "Rubber")
    m.detail("Dose", text_solid("40 mL", 7., .12).rotate((0, 0, -90)).translate((0, 0, 7.)), "Ivory")
    m.detail("Ring", ring(22., 1.1).translate((0, 0, 7.)), "Ivory")
    m.frame("Top", (0., 0., 7.))
    smooth_turns(m, "Stem", "Press", "Grip")
    m.export(["The steel push rod runs through the cap into a 40 mm bore, single-acting piston.", ESTIMATES], [TRANSFER, STEEL])
    a = Assembly("compressor_pump", "Compressor")
    pivot = (*BOTTLE, 180.)
    a.bearing("ReturnSpring", a.body("Case"), a.body("Plunger", pivot), "Z", pivot,
              (-32., 0.), stiffness=108., damping=7., target=10.)
    a.save(["A return spring and a 32 mm stop set the stroke of the nominal 40 ml oil pump."], [BREATHER, TRANSFER])


def dipstick():
    m = Model("oil_dipstick", "Dipstick")
    metal(m)
    rubber(m)
    m.material("Ochre", rgb("ffc02b"), .43, .02, 1080., (.78, .59))
    m.material("Blade", rgb("c8c7c0"), .42, .62, 2700., (.33, .22))
    m.finish(["Blade"], tile_mm=31., pattern="brushed")
    m.finish(["Ochre", "Rubber"], tile_mm=28.)
    m.coating("Paper", rgb("fff9e9"), .68)
    m.coating("Ink", rgb("273135"), .51)
    m.coating("Green", rgb("10bf60"), .48)
    m.coating("Film", rgb("ad4a07"), .19)
    m.gloss(["Film"], roughness=.12, ior=1.47)
    # A pale, etched field retains a visible oil film between two rows of marks.
    blade = face(0., 0., 38., 3.6, 24., 76., 2.5, .45)
    m.part("Blade", blade, "Blade")
    m.convex_collider("Blade", blade, "Blade", cook_scale=24.)
    for i, side in enumerate(("-x", "x")):
        origin = ((2*i-1)*1.8, 0, 0)
        field = plate(0., 28.8, .03, 15.6, 56.4, .06, .7)
        m.detail(f"Scale{i}", place(field, origin, side), "Paper")
        ticks = [box(s*(9.48 if j % 2 == 0 else 10.15), 5.*j, .055, 3.8 if j % 2 == 0 else 2.46, .95, .11)
                 for j in range(1, 12) if j != 8 for s in (-1, 1)]
        m.detail(f"Ticks{i}", place(union(ticks), origin, side), "Ink")
        band = union(box(s*9.58, 40., .06, 4., 5., .12) for s in (-1, 1))
        m.detail(f"Band{i}", place(band, origin, side), "Green")
        # A drop above the graduated region, with a small unetched reflection.
        drop = Manifold.batch_hull([disk(0., 61.5, .045, 3.1, .09, 40),
                                    disk(0., 66.8, .045, .2, .09, 8)])
        drop -= disk(-1.4, 60.8, 0., .75, .4, 24)
        m.detail(f"Drop{i}", place(drop, origin, side), "Ink")
    m.frame("Full", (0, 0, 40.))
    guide = plate(0., 0., 78., 9., 29., 4., 2., .65)
    m.part("Guide", guide, "Ochre")
    m.convex_collider("Guide", guide, "Ochre", cook_scale=10.)
    seal = disk(0., 0., 80.8, 21.5, 1.6)
    m.part("Seal", seal, "Rubber")
    m.convex_collider("Seal", seal, "Rubber", cook_scale=8.)
    flange = lathe([(0., 81.6), (23., 81.6), (24., 82.6), (24., 89.), (23., 90.), (0., 90.)])
    m.part("Flange", flange, "Ochre")
    m.convex_collider("Flange", flange, "Ochre")
    ribs = union(box(24., 0., 85.8, .74, 1.4, 5.).rotate((0., 0., a)) for a in range(0, 360, 12))
    m.detail("Knurl", ribs, "Ochre")
    handle = plate(0., 0., 114., 22., 24., 48., 3., 1.4)
    eye = shaft(0., 0., 125., 7.4, 26.)
    m.part("Pull", handle-eye, "Ochre")
    # The working flats are uninterrupted on both sides. Preserve the finger hole.
    m.collider("Neck", (0., 0., 103.8), (21.8, 24., 27.6), "Ochre")
    m.collider("Bridge", (0., 0., 135.2), (21.8, 24., 5.6), "Ochre")
    for i, s in enumerate((-1., 1.)):
        m.collider(f"Cheek{i}", (0., s*9.7, 125.), (21.8, 4.6, 14.8), "Ochre")
        m.detail(f"Rim{i}", place(ring(9.7, 1.15, .48), (11.*s, 0., 125.), "-x" if i == 0 else "x"), "Ochre")
        grooves = union(box(s*11., 0., h, .85, 14., .84) for h in (95., 98., 111., 114.))
        m.detail(f"Grooves{i}", grooves, "Ochre")
        m.detail(f"Word{i}", place(text_solid("OIL", 5., .15), (s*11., 0., 104.5),
                                   "-x" if i == 0 else "x"), "Ink")
    m.frame("Grip", (0., 0., 114.))
    smooth_turns(m, "Blade", "Flange", "Seal", "Pull")
    m.export([
        "A loose push-in breather plug. The flange rests by gravity on the machined shoulder.",
        "Both broad faces of the aluminium blade have a pale measuring field, ruled every 5 mm.",
        "The central film is an optical layer. Fine print, ribs and absorbed oil do not add separate mass.",
        ESTIMATES,
    ], [BREATHER, ALUMINIUM, ABS])


def wiper():
    m = Model("dipstick_wiper/Bed", "Bed")
    metal(m)
    rubber(m)
    m.material("Slate", rgb("425166"), .48, .2, 2700., (.48, .31))
    m.finish(["Steel", "Aluminium"], tile_mm=43., pattern="brushed")
    m.finish(["Slate"], tile_mm=58., pattern="powder")
    m.finish(["Rubber"], tile_mm=44.)
    footpads(m, 34., 28., (19., 18., 4.))
    base = plate(0., 0., 8., 94., 82., 8., 8., 1.)
    m.part("Base", base, "Steel")
    m.convex_collider("Base", base, "Steel")
    for i, sign in enumerate((-1., 1.)):
        stock = plate(sign*37., 0., 42., 14., 69., 60., 4., .82)
        sockets = union(shaft(sign*33., dy, 42., 3.5, 7.) for dy in (-14., 14.))
        m.part(f"Case{i}", stock-sockets, "Slate")
        m.convex_collider(f"Case{i}", stock, "Slate")
        screws(m, f"Fasteners{i}", [(sign*37., dy, 72.) for dy in (-24., 24.)], "Steel", "Rubber", radius=3.3)
    m.frame("Slit", (0, 0, 12.))
    m.export(["Weighted dipstick wiper. Short enclosed slides carry opposed absorbent pads.", ESTIMATES],
             [WIPER, ALUMINIUM, STEEL])

    for name, s in (("Front", -1.), ("Back", 1.)):
        m = Model("dipstick_wiper/"+name, name)
        metal(m)
        m.material("Felt", rgb("a9d3da"), .86, .0, 125., (.32, .22))
        m.material("Slate", rgb("435063"), .5, .06, 1090., (.48, .35))
        m.coating("Soaked", rgb("84765c"), .68)
        m.coating("Saturated", rgb("74502f"), .53)
        m.finish(["Slate"], tile_mm=42.)
        m.finish(["Felt", "Soaked", "Saturated"], tile_mm=34., pattern="felt")
        # Leave a 0.8 mm throat at rest. Chamfer the mouth to admit a broad blade.
        pad = Manifold.batch_hull([plate(9.2*s, 0., h, 17.6, 54., 1., 1.5) for h in (16.5, 74.5)] +
                                  [plate(13.7*s, 0., 87.5, 8.6, 54., 1., 2.)])
        m.part("Pad", pad, "Felt")
        m.convex_collider("Pad", pad, "Felt", cook_scale=8.)
        holder = plate(s*20., 0., 45., 4., 56., 60., 1.4, .45)
        m.part("Carrier", holder, "Slate")
        m.collider("Carrier", (20.*s, 0., 45.), (4., 56., 60.), "Slate")
        for i, dy in enumerate((-14., 14.)):
            pin = shaft(s*26., dy, 42., 3.2, 8.)
            m.part(f"Pin{i}", pin, "Aluminium")
            m.convex_collider(f"Pin{i}", pin, "Aluminium")
        # Oil wicked into the pad is represented by a stain on its upper bevel.
        m.frame("Face", (s*.4, 0., 0.))
        smooth_turns(m, "Pad", "Carrier")
        m.export(["Sliding felt jaw with a flared entry. Spring travel represents compression across the pad.",
                  "Carrier pins slide into the two guide blocks. Local fibre deformation is omitted.", ESTIMATES], [WIPER])
    a = Assembly("dipstick_wiper", "Wiper")
    bed = a.body("Bed")
    for name, s in (("Front", -1.), ("Back", 1.)):
        a.bearing(name+"Slide", bed, a.body(name), "X", (0., 0., 0.), sorted((0., s*6.)),
                  stiffness=130., damping=1.9, target=-s*.4)
    a.save(["Opposed felt pads close under spring preload. Either one can wipe its side independently."], [WIPER])


def build():
    station()
    dipstick()
    wiper()


if __name__ == "__main__":
    build()
