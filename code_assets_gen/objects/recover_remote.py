"""A desktop stereo on four legs, a loose remote and a low-profile reaching tool."""

from .craft import ABS, ALUMINIUM, BEECH, ESTIMATES, STEEL, disk, smooth_turns, text_solid
from .dispatch import CONTACT, SILICONE, feet, silicone
from .model import Model, box, face, plate, shaft, union
from .trim import data_plate, place, ring as rim, screws, sticker, surround


def stereo():
    m = Model("desktop_stereo", "DesktopStereo")
    m.material("Beech", (.192, .071, .030), .35, 0, 690, (.53, .41))
    m.material("Champagne", (.58, .39, .19), .31, .82, 2700, (.41, .31))
    m.material("Grille", (.042, .044, .052), .81, 0, 440)
    m.material("Steel", (.24, .22, .19), .33, .88, 7850)
    m.material("Black", (.013, .014, .017), .38, .04, 1040, (.52, .39))
    m.material("Ivory", (.8, .75, .58), .29, .1, 1040)
    silicone(m)
    m.finish(["Beech"], tile_mm=340, pattern="wood")
    m.finish(["Champagne"], tile_mm=53, pattern="brushed")
    m.finish(["Grille"], tile_mm=44, pattern="acoustic")

    # All four contact patches are independent. The gap under the apron stays open.
    feet(m, 59, 186, 12)
    for i, (x, y) in enumerate(((-59, -186), (-59, 186), (59, -186), (59, 186))):
        leg = disk(x, y, 18, 13, 32, 40)
        ring = disk(x, y, 8, 13, 3, 40)
        m.part(f"Post{i}", leg - ring, "Beech")
        m.part(f"Ferrule{i}", ring, "Champagne")
        m.convex_collider(f"Leg{i}", leg, "Beech")

    cabinet = face(0, 0, 93.5, 174, 416, 119, 15, 2)
    cavity = face(0, 0, 93.5, 153, 396, 99, 8)
    openings = union(shaft(-82, y, 94, 46, 14) for y in (-113, 113))
    m.part("Cabinet", cabinet - cavity - openings, "Beech")
    m.convex_collider("Cabinet", cabinet, "Beech")
    m.frame("FrontEdge", (-87, 0, 0))
    for i, y in enumerate((-113, 113)):
        # Simplified driver backing, a dense steel yoke and a woven fabric front.
        flange = shaft(-88, y, 94, 48, 2) - shaft(-88, y, 94, 45, 3)
        m.part(f"Bezel{i}", flange, "Champagne")
        m.part(f"Mesh{i}", shaft(-87, y, 94, 45, 2), "Grille")
        m.part(f"Driver{i}", shaft(-81, y, 94, 46, 10), "Black")
        m.part(f"Yoke{i}", shaft(-69, y, 94, 27, 14), "Steel")
        m.convex_collider(f"Speaker{i}", shaft(-88, y, 94, 48, 2), "Champagne")
        m.detail(f"Bead{i}", place(rim(49.6, 1.57, .79, 96), (-87, y, 94), "-x"), "Black")
        m.detail(f"ClothEdge{i}", place(rim(45.2, 1.54, .59, 96), (-88, y, 94), "-x"), "Black")

    dial = shaft(-95, 0, 95, 18, 12)
    index = box(-100.6, 0, 108, .8, 1.5, 7)
    collar = shaft(-88, 0, 95, 21, 2)
    m.part("Collar", collar, "Black")
    m.part("Volume", dial - index, "Champagne")
    m.part("Index", index, "Black")
    notches = union(box(0, 24, .08, .79, 4 if i%3 == 0 else 2.1, .16)
                    .rotate((0, 0, i*10)) for i in range(-12, 13))
    m.detail("Scale", place(notches, (-87, 0, 95), "-x"), "Ivory")
    grooves = union(disk(17.91, 0, 0, .32, 8., 10).rotate((0, 0, a)) for a in range(0, 360, 6))
    m.detail("Knurls", place(grooves, (-95, 0, 95), "-x"), "Champagne")
    m.detail("SpunLip", place(rim(16.7, .65, .16, 72), (-101, 0, 95), "-x"), "Steel")
    m.detail("Wordmark", place(text_solid("S O N O R A", 6.3), (-87, 0, 135), "-x"), "Champagne")
    m.detail("EdgeJoint", place(surround(416.31, 119.31, 15.16, .23, 1.13), (-78, 0, 93.5), "x"), "Black")
    m.detail("RearLid", place(surround(373, 88, 11, 1.27, .36), (87, 0, 93.5), "x"), "Black")
    screws(m, "CoverBolts", [(87, y, z) for y in (-176, 176) for z in (59, 128)], "Steel", "Black", side="x")
    sticker(m, "ID", (87, 0, 94), 87, 28, data_plate("S 40", "STEREO SYSTEM", dark=True), side="x")
    m.convex_collider("Collar", collar, "Black")
    m.convex_collider("Volume", dial, "Champagne")
    window = face(-87.7, 0, 60, 1.4, 35, 8, 3)
    led = shaft(-88.2, -10, 60, 1.4, .4)
    m.part("Receiver", window - led, "Black")
    m.part("Indicator", led, "Ivory")
    m.convex_collider("Receiver", window, "Black")
    strip = plate(-54, 0, 153.7, 24, 87, 1.4, 9, .35)
    m.part("ControlStrip", strip, "Black")
    m.convex_collider("ControlStrip", strip, "Black")
    for i, y in enumerate((-25, 0, 25)):
        key = disk(-54, y, 155.2, 7.5, 1.6, 40)
        mark = box(-54, y, 155.9, 1.3, 8, .2)
        if not i:
            mark += box(-54, y, 155.9, 8, 1.3, .2)
        elif i == 1:
            mark = union(box(-54, v, 155.9, 7, 1.8, .2) for v in (-2, 2))
        m.part(f"Button{i}", key - mark, "Champagne")
        m.part(f"Symbol{i}", mark, "Black")
        m.convex_collider(f"Button{i}", key, "Champagne")
    smooth_turns(m, "Cabinet", "Volume", "Collar", "Receiver", "ControlStrip", "Bezel0", "Bezel1",
                 *(f"Post{i}" for i in range(4)), *(f"Ferrule{i}" for i in range(4)))
    m.export([
        "Sealed 416 x 174 x 119 mm desktop stereo on four 34 mm legs. The front faces -X.",
        "Hollow stained beech cabinet. The enclosed drivers and controls move with the enclosure.",
        "ABS driver cores and steel yokes approximate the internal payload. No acoustic or electrical model.",
        "Contact hulls close the cabinet and front grilles but preserve the entire underside and leg geometry.",
        ESTIMATES, CONTACT,
    ], [BEECH, ABS, ALUMINIUM, STEEL, SILICONE])


def remote():
    m = Model("stereo_remote", "StereoRemote")
    m.material("Ivory", (.91, .83, .60), .38, 0, 1040, (.41, .32))
    m.material("Orange", (.96, .225, .025), .38, 0, 1040)
    m.material("Graphite", (.018, .026, .032), .41, 0, 1040)
    m.material("Charcoal", (.068, .077, .082), .57, .02, 1150, (.74, .57))
    m.material("Red", (.79, .025, .016), .65, 0, 1150)
    m.material("Cell", (.34, .38, .40), .31, .7, 3260)
    m.finish(["Ivory", "Graphite", "Orange", "Charcoal"], tile_mm=27)

    # A hollow ABS shell with two AAA-size cells. The coloured seam goes around the case.
    shell = plate(0, 0, 8.5, 94, 39, 17, 7, 1.9)
    inside = plate(0, 0, 8.5, 90, 35, 13, 5)
    seam = plate(0, 0, 9.5, 94, 39, 4, 7) - inside
    panel = plate(0, 0, 16.5, 87, 33, 1, 5.5)
    m.part("Housing", shell - inside - seam - panel, "Ivory")
    m.part("Bumper", seam, "Orange")
    m.part("Keypad", panel, "Graphite")
    m.part("Cells", union(shaft(-17, y, 7.2, 5.1, 44) for y in (-5.6, 5.6)), "Cell")
    # Bound the flat contact patch by the inside of the rounded case, so
    # pulling with the hook cannot switch between spurious corner contacts.
    # Predict contact with the return of the hook before it begins to
    # slide the case. The contact offset does not change either surface.
    m.convex_collider("Housing", shell ^ box(0, 0, 8.7, 96, 40, 16.6), "Ivory", contact_offset_mm=.16)
    m.collider("Back", (0, 0, .2), (87, 32, .4), "Ivory", contact_offset_mm=.16)
    ring = disk(9, 0, 18, 12.8, 2) - disk(9, 0, 18, 6.4, 3)
    m.part("DirectionalPad", ring, "Charcoal")
    m.part("Select", disk(9, 0, 18, 5.4, 2), "Orange")
    m.convex_collider("DirectionalPad", disk(9, 0, 18, 12.8, 2), "Charcoal")
    rows = [(-35, -7.5), (-35, 7.5), (-21, -7.5), (-21, 7.5), (-10, 0), (33, -8), (33, 8)]
    for i, (x, y) in enumerate(rows):
        key = plate(x, y, 18, 8, 11, 2, 3, .45)
        m.part(f"Key{i}", key, "Red" if i == 6 else "Charcoal")
        m.convex_collider(f"Key{i}", key, "Charcoal")
    symbols = ("+", "−", "»", "«", "Ⅱ", "M")
    captions = [place(text_solid(glyph, 3.4, .075), (x, y, 19), roll=-90)
                for (x, y), glyph in zip(rows, symbols)]
    power = (rim(2.33, .48, .075) - box(2., 0, 0, 2, 1.42, 1.)) + box(1.65, 0, .038, 2.23, .48, .076)
    m.detail("Keys", union(captions + [power.translate((33, 8, 19))]), "Ivory")
    arrows = union(place(text_solid("›", 3.21, .064), (0, -9.55, 19), roll=-90)
                   .rotate((0, 0, a)) for a in (0, 90, 180, 270))
    m.detail("Nav", arrows.translate((9, 0, 0)), "Ivory")
    m.detail("Confirm", place(text_solid("OK", 2.87, .071), (9, 0, 19), roll=-90), "Graphite")
    m.detail("Transmitter", place(plate(0, 0, .14, 15, 4.3, .28, 2.), (47, 0, 9.5), "x"), "Graphite")
    smooth_turns(m, "Housing", "Bumper", "Keypad", "Select", "DirectionalPad", *(f"Key{i}" for i in range(7)))
    m.export([
        "Independent 94 x 39 x 19 mm remote, including raised keys. Flat underside at the body origin.",
        "Nominal ABS and silicone. Two sealed cylindrical cells are modelled at approximately 11.7 g each.",
        "A single ABS contact hull covers the case and flush orange trim. Key caps are fixed silicone pads.",
        ESTIMATES, CONTACT,
    ], [ABS, SILICONE])


def hook():
    m = Model("retrieval_hook", "RetrievalHook")
    m.material("Orange", (.98, .157, .018), .4, 0, 1040, (.46, .34))
    m.material("Overmould", (.018, .032, .043), .57, 0, 1150, (.89, .72))
    m.material("Alloy", (.39, .46, .51), .26, .89, 2700, (.36, .25))
    m.material("Steel", (.34, .38, .41), .36, .89, 7850)
    m.finish(["Orange", "Overmould"], tile_mm=27)
    m.finish(["Alloy"], tile_mm=47, pattern="brushed")

    handle = plate(0, 0, 17, 88, 30, 34, 7, 2.4)
    weight = box(-31, 0, 17, 18, 22, 26)
    pads = union(box(0, y, 17, 38, 2, 28) for y in (-14, 14))
    ridges = union(box(x, 0, 33.5, 2, 18, 1) for x in (-12, -6, 0, 6, 12))
    m.part("Handle", handle - weight - pads - ridges, "Orange")
    m.part("Grip", pads + ridges, "Overmould")
    m.part("Counterweight", weight, "Steel")
    # The handle and the return share the same plane when the tool is laid down.
    m.convex_collider("Handle", handle ^ box(0, 0, 17.2, 90, 32, 33.6), "Overmould")
    m.collider("Heel", (0, 0, .2), (80, 22, .4), "Orange", contact_offset_mm=.16)
    # Light hollow extrusion to keep the torque about the grip small.
    tube = box(176, 0, 7, 264, 8, 10)
    m.part("Rail", tube - box(176, 0, 7, 265, 6.8, 8.8), "Alloy")
    m.collider("Rail", (176, 0, 7), (264, 8, 10), "Alloy")
    crook = plate(312, 26, 7, 8, 60, 14, 2, .7)
    m.part("Toe", crook, "Orange")
    m.convex_collider("Toe", crook ^ box(312, 26, 7.2, 10, 62, 13.6), "Orange", contact_offset_mm=.16)
    m.collider("Sole", (312, 26, .2), (5.6, 57.6, .4), "Orange", contact_offset_mm=.16)
    m.frame("PullFace", (308, 29, 7))
    screws(m, "GripBolts", [(x, 0, 34) for x in (-28, 28)], "Steel", "Overmould", radius=2.65)
    m.detail("RailPair", union(box(176, y, 12.08, 253, .53, .16) for y in (-2.9, 2.9)), "Steel")
    m.detail("ToeBand", surround(8.3, 60.3, 2.15, .22, .69).translate((312, 26, 9)), "Overmould")
    smooth_turns(m, "Handle", "Toe")
    m.export([
        "360 mm L-shaped reaching tool. The flat return projects toward +Y and draws objects toward -X.",
        "Rubber grip over an ABS handle with a sealed steel counterweight. 0.6 mm aluminium box tube.",
        "Separate convex contacts preserve the inside of the hook. The handle takes the grip friction.",
        ESTIMATES, CONTACT,
    ], [ABS, ALUMINIUM, SILICONE, STEEL])


def build():
    stereo()
    remote()
    hook()


if __name__ == "__main__":
    build()
