"""A compact dishwasher on a floor cabinet, open towards -X. Dimensions in mm."""

from itertools import product

from manifold3d import CrossSection, Manifold
from pxr import Sdf, Usd, UsdLux, UsdPhysics

from .craft import ABS, BEECH, ESTIMATES, STEEL, disk, lathe, smooth_turns, text_solid, wrap_grain
from .instrument_parts import Assembly, link, prism
from .model import Model, _physx, box, face, plate, shaft, union
from .trim import data_plate, place, ring, screws, sticker, surround

FOLDER = "compact_dishwasher"
BASKET = (145, 0, 866)
PIVOT = (96, 0, -72)
SLOTS = (-169, -62, 62, 169)
NOTE = [ESTIMATES, "Dry loading operation. The door rests open against its stops. No water or pump model."]


def _front(text, x, y, z, h):
    return text_solid(text, h).rotate((90, 0, -90)).translate((x, y, z))


def _cabinet(m):
    # A panelled floor cupboard carries the washer at waist height.
    m.material("Beech", (.358, .163, .068), .44, 0, 710, (.48, .34))
    m.finish(["Beech"], tile_mm=352, pattern="wood")
    for i, (x, y) in enumerate(product((92, 404), (-217, 217))):
        prism(m, f"Foot{i}", (x, y, 32), (42, 42, 64), "Beech", 4)
    prism(m, "Plinth", (246, 0, 73), (414, 486, 18), "Beech", 3, .5)
    for i, sign in enumerate((-1, 1)):
        prism(m, f"End{i}", (255, 233*sign, 330), (390, 16, 496), "Beech", 2)
        prism(m, f"Front{i}", (50, 121*sign, 329), (17, 239, 490), "Beech", 2, .8)
        knob = shaft(22, 44*sign, 520, 14, 9) + shaft(34, 44*sign, 520, 7, 15)
        m.part(f"Knob{i}", knob, "Charcoal")
        m.convex_collider(f"Knob{i}", knob, "Charcoal")
    prism(m, "Back", (447, 0, 330), (6, 450, 496), "Beech", 2)
    prism(m, "Counter", (246, 0, 590), (424, 500, 24), "Beech", 5, 1.5)
    for i, sign in enumerate((-1, 1)):
        edging = surround(231, 482, 3, 1., .27)
        m.detail(f"DoorEdge{i}", place(edging, (41.5, 121*sign, 329), "-x"), "Beech")
        m.detail(f"Escutcheon{i}", place(ring(12.7, 5.7, .78), (41.5, 44*sign, 520), "-x"), "Alloy")


def _door(m):
    # The appliance door rests flat while the upper rack travels on its own slides.
    lid = plate(-123, 0, 620, 330, 484, 36, 10, 2)
    # Seat the hinge barrels through the two skins and the gasket.
    pins = [disk(0, 0, 0, 12, 26).rotate((90, 0, 0)).translate((42, y, 630)) for y in (-227, 227)]
    hinge = union(pins)
    skin = lid - plate(-123, 0, 620, 327, 481, 33, 9, 1)
    m.part("Door", skin - hinge, "Ivory")
    m.collider("Door", (-123, 0, 620), (330, 484, 36), "Ivory")
    for i, pin in enumerate(pins):
        m.part(f"Hinge{i}", pin, "Charcoal")
        m.convex_collider(f"Hinge{i}", pin, "Charcoal")
    pan = plate(-120, 0, 642, 324, 438, 8, 12, 1.5)
    m.part("SteelPanel", pan - plate(-120, 0, 641, 320, 434, 8, 11) - hinge, "Alloy")
    m.convex_collider("SteelPanel", pan, "Alloy")
    rim = plate(-120, 0, 643, 331, 446, 10, 14, 1) - plate(-120, 0, 643, 324, 438, 13, 12)
    m.part("Seal", rim - hinge, "Rubber")
    for side in (-1, 1):
        m.collider("Seal" + ("Front" if side < 0 else "Rear"),
                   (-120+side*164, 0, 643), (3, 420, 10), "Rubber")
        m.collider("Seal" + ("Left" if side > 0 else "Right"),
                   (-120, side*221, 643), (307, 3, 10), "Rubber")
    prism(m, "Dispenser", (-223, 32, 648), (80, 211, 4), "Frost", 8, 1)
    tablet = plate(-223, 68, 653, 71, 126, 6, 7, 1)
    tablet_hinge = plate(-187, 65, 654, 7, 104, 5, 3)
    m.part("TabletLid", tablet - tablet_hinge, "Slate")
    m.collider("TabletLid", (-223, 68, 653), (71, 126, 6), "Slate")
    grooves = union(plate(x, 61, 656.5, 2, 92, 1, .9) for x in (-249, -243, -237))
    m.part("Ribs", grooves, "Charcoal")
    prism(m, "Latch", (-216, 110, 657), (22, 25, 2), "Charcoal", 3)
    cap = disk(-223, -36, 653, 28, 6)
    grip = plate(-223, -36, 656, 35, 6, 6, 2.5, .75)
    m.part("RinseCap", cap - box(-223, -36, 656, 36, 6, 4) - grip, "Slate")
    m.convex_collider("RinseCap", cap, "Slate")
    m.part("RinseGrip", grip, "Charcoal")
    m.collider("RinseGrip", (-223, -36, 656), (35, 6, 6), "Charcoal")
    m.part("TabletHinge", tablet_hinge, "Slate")
    m.collider("TabletHinge", (-187, 65, 654), (7, 104, 5), "Slate")
    prism(m, "TabletEdge", (-196, 61, 657), (4, 93, 2), "Charcoal", 1)
    pressing = surround(284, 402, 23, 2.4, .62).translate((-120, 0, 646))
    pressing += surround(272, 390, 20, 1.3, .34).translate((-120, 0, 646))
    m.detail("DoorPressing", pressing, "Alloy")
    screws(m, "LinerBolts", [(-276, y, 646) for y in (-182, 182)]
           + [(x, y, 646) for x in (-144, 9) for y in (-211, 211)], "Alloy", "Rubber", radius=3.1)
    m.detail("RinseSeal", ring(25.1, 1.8).translate((-223, -36, 656)), "Charcoal")
    m.detail("TabletLegend", text_solid("PUSH", 4).rotate((0, 0, -90)).translate((-216, 110, 658)), "Ivory")
    return hinge + rim


def _service_panels(m):
    """Folded service cover, ventilation slots and returns on the outer sheet."""
    m.coating("Enamel", (.58, .56, .53), .31, .26)
    m.finish(["Enamel"], tile_mm=115, pattern="powder")
    edge = plate(247, 0, 1028.06, 362, 445, .12, 13)
    vents = union(plate(399, s*(11 + i*7.6), 1028.4, 25, 3.3, 3, 1.6)
                  for s in (-1, 1) for i in range(14))
    lid = plate(247, 0, 1028.61, 359, 442, .98, 11.5, .4)
    m.detail("CoverGasket", edge, "Rubber")
    m.detail("ServiceCover", lid - vents, "Enamel")
    screws(m, "CoverBolts", [(x, y, 1029.1) for x, y in product((80, 414), (-208, 208))],
           "Alloy", "Charcoal", radius=3.72)
    sticker(m, "Nameplate", (374, -166, 1029.1), 66, 22, data_plate("WD 48", "COMPACT", dark=True), roll=-90)
    for j, s in enumerate((-1, 1)):
        side = "y" if s == 1 else "-y"
        m.detail(f"SideSeam{j}", place(surround(352, 367, 12, 1.35), (245, s*244, 819), side), "Slate")
        flutes = union(plate(x, s*244, 819, 17, 1.6, 274, .72, .32) for x in (117, 143, 343, 369))
        m.detail(f"SideRibs{j}", flutes, "Ivory")
    seal = surround(467, 341, 13, 6.5, .89)
    m.detail("TubGasket", place(seal, (42, 0, 811), "-x") - box(42, 0, 639, 6, 450, 8), "Rubber")
    m.detail("Fascia", place(surround(435, 41, 10, 2.4, .42), (42, 0, 1000), "-x"), "Alloy")
    m.detail("ButtonTrims", union(place(ring(11.8, 1.25, .55), (38, y, 1000), "-x")
                                  for y in (-171, 171)), "Alloy")
    m.detail("ReadoutLip", place(surround(72, 29, 5, 1.5, .46), (38, -104, 1000), "-x"), "Slate")
    m.detail("StatusLenses", union(shaft(37.86, y, 1000, 1.7, .28) for y in (129, 136, 143)), "Slate")
    m.detail("DoorLightPipe", place(ring(2., 1.1, .2), (38, -149, 1000), "-x"), "Ivory")
    m.gloss(["Ink"], roughness=.135)
    basket = union(ring(r, 1.1, .33, 80) for r in [19, 24, 29, 34, 39, 44, 49, 56])
    basket += union(box(0, 0, .16, 110, 2., .32).rotate((0, 0, a)) for a in range(0, 180, 30))
    m.detail("Strainer", basket.translate((287, 0, 649.3)), "Alloy")
    m.detail("Filter", disk(287, 0, 649.65, 17, .7), "Charcoal")


def _case():
    m = link(FOLDER, "Case", ("Charcoal", "Alloy", "Slate", "Ivory", "Rubber", "Ink"), brushed=True)
    m.material("Frost", (.41, .46, .49), .34, .12, 1040, (.4, .31))
    _cabinet(m)
    door_recess = _door(m)
    # Bent sheet shell and inner liner with a gap between the two.
    outer = face(244, 0, 815, 404, 488, 426, 14)
    casing = outer - face(242, 0, 815, 405, 484, 422, 12)
    aperture = face(215, 0, 811, 403, 452, 326, 8)
    front = face(43, 0, 815, 2, 484, 422, 12) - aperture
    tub = face(231, 0, 811, 374, 455, 329, 9) - aperture
    m.part("Shell", casing, "Ivory")
    m.part("Sill", front - door_recess, "Ivory")
    m.part("Tub", tub - door_recess, "Alloy")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Side{i}", (244, sign*235, 811), (404, 18, 326), "Ivory")
        # The pull-out basket stays on its side rails above the door and drain.
        prism(m, f"Track{i}", (226, sign*221, BASKET[2]-23), (352, 10, 31), "Slate", 3, .6)
        for j, dz in enumerate((-13, 13)):
            prism(m, f"Flange{i}_{j}", (226, sign*210, BASKET[2]-23+dz), (352, 12, 5), "Alloy", 2)
        prism(m, f"Diffuser{i}", (160, sign*224, 784), (141, 4, 20), "Frost", 1.8, .45)
    m.collider("Roof", (244, 0, 1001), (404, 488, 54), "Ivory")
    m.collider("PumpCase", (244, 0, 625), (404, 488, 46), "Ivory")
    m.collider("Spine", (432, 0, 811), (28, 452, 326), "Ivory")
    bezel = face(40, 0, 1000, 4, 430, 36, 8, 1)
    m.part("Controls", bezel, "Charcoal")
    m.convex_collider("Controls", bezel, "Charcoal")
    m.part("Cycles", _front("eco    50°     65°     1h", 38, 33, 1000, 8), "Frost")
    m.part("Display", face(37.6, -104, 1000, .8, 69, 26, 4), "Ink")
    m.part("Digits", _front("1:30", 37.2, -104, 1000, 12), "Frost")
    m.part("Switches", union(shaft(37.5, y, 1000, 10, 1) for y in (-171, 171)), "Slate")
    m.part("Power", shaft(36.94, 171, 1000, 6, .12) - shaft(36.94, 171, 1000, 4.5, .2), "Ivory")
    m.part("Start", _front(">", 37, -171, 1000, 9), "Ivory")
    m.part("Drain", disk(287, 0, 648.65, 59, 1.3), "Slate")
    m.convex_collider("Drain", disk(287, 0, 648.65, 59, 1.3), "Slate")
    prism(m, "DoorLight", (67, 0, 972), (21, 378, 4), "Frost", 3)
    _service_panels(m)
    smooth_turns(m, "Door", "Tub", "Shell", "SteelPanel", "Hinge0", "Hinge1",
                 "Controls", "Switches", "RinseCap", "Knob0", "Knob1")
    m.export([*NOTE, "A floor-fixed cabinet carries the compact appliance. The housing and door have hollow skins.",
              "The pump, plumbing and door mechanism are omitted. Contacts use the panel envelopes."], [BEECH, ABS])


def _spray():
    m = link(FOLDER, "Spray", ("Ivory",))
    m.material("Lagoon", (.029, .121, .162), .34, .04, 1040, (.39, .27))
    m.finish(["Lagoon"], tile_mm=34)
    body = plate(0, 0, 0, 320, 26, 20, 12.8, 2)
    ports = [(-s*x, s*y) for s in (-1, 1) for x, y in ((39, 0), (62, 5), (87, -4), (118, 4), (145, -3))]
    duct = plate(0, 0, 0, 316, 22, 16, 10.8, .7)
    duct += union(disk(x, y, 9, 2.3, 4) for x, y in ports)
    # The end jets point in opposite directions to turn the bar during a wash.
    jets = union(disk(0, 0, 0, 2.4, 6).rotate((90, 0, 0)).translate((s*134, s*12, 4))
                 for s in (-1, 1))
    ribs = union(plate(s*89, j*6, -10, 113, 1.8, 1.4, .85) for s, j in product((-1, 1), repeat=2))
    vane = body - duct - jets - ribs
    trim = plate(0, 0, 0, 322, 30, 2, 13)
    hub = lathe([(0, -10), (22, -10), (22, 13), (16, 16), (16, 22), (0, 22)])
    m.part("Manifold", vane - hub - trim, "Lagoon")
    m.part("Seam", (vane ^ trim) - hub, "Ivory")
    m.part("Hub", hub - disk(0, 0, 12, 11, 31), "Lagoon")
    m.detail("NozzleLips", union(ring(3.5, 1., .39, 24).translate((x, y, 10)) for x, y in ports),
             "Lagoon")
    m.detail("BearingSeal", ring(13., 2., .19).translate((0, 0, -10)), "Ivory")
    # Separate the rounded end facets to keep the contact edge during hull cooking.
    middle, near = body.split_by_plane((1, 0, 0), -128)
    far, middle = middle.split_by_plane((1, 0, 0), 128)
    m.convex_collider("SprayMiddle", middle, "Lagoon")
    near, near_back = near.split_by_plane((0, 1, 0), 0)
    far, far_back = far.split_by_plane((0, 1, 0), 0)
    m.convex_collider("Spray", near, "Lagoon")
    m.convex_collider("SprayNearBack", near_back, "Lagoon")
    m.convex_collider("SprayFar", far, "Lagoon")
    m.convex_collider("SprayFarBack", far_back, "Lagoon")
    m.convex_collider("Hub", hub, "Lagoon")
    smooth_turns(m, "Hub", "Seam", "Manifold")
    m.frame("Tip", (-160, 0, 0))
    m.frame("Top", (0, 0, 10))
    m.export([*NOTE, "Hollow ABS manifold. The nozzles wash the upper rack from below. Contact ignores the jet holes.",
              "Viscous resistance at the spindle is an estimate for a freely turning dry bearing."], [ABS])
    # A light touch should turn the vane even before the main push.
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", angularDamping=.1, sleepThreshold=1e-7)
    stage.GetRootLayer().Save()


def _caddy(m):
    # The flatware insert clips between the front rim and the first wire.
    # A moulded shoulder on each handle rests on top. Blades hang freely
    # through the four slots, including the two in the spray arm's sweep.
    panel = plate(1, 0, -3, 94, 394, 6, 10, .55)
    slots = union(plate(0, y, -3, 22, 40, 10, 2) for y in SLOTS)
    surrounds = union(plate(0, y, -.5, 43, 52, 1, 6) for y in SLOTS)
    drains = union(plate(34, y, -3, 12, 5, 10, 2) for y in range(-180, 181, 12))
    m.part("Insert", panel - slots - surrounds - drains, "Frost")
    m.part("Bezels", surrounds - slots, "Slate")
    # Only the narrow drainage slits and small roundovers are bridged.
    for i, (a, b) in enumerate(((-46, -11), (11, 48))):
        m.collider(f"Rail{i}", ((a+b)/2, 0, -3), (b-a, 394, 6), "Frost")
    start = -197
    for i, y in enumerate(SLOTS):
        end = y-20
        m.collider(f"Web{i}", (0, (start+end)/2, -3), (22, end-start, 6), "Frost")
        m.frame(f"Cell{i}", (0, y, 0))
        start = y+20
    m.collider("WebEnd", (0, (start+197)/2, -3), (22, 197-start, 6), "Frost")

    # The water channel and bearing move with the rack. Its passive joint
    # leaves the rotor free to strike a dropped blade even with the rack out.
    x, _, z = PIVOT
    spigot = lathe([(0, 0), (17, 0), (17, 17), (24, 21), (24, 36), (0, 36)]).translate((x, 0, z+22))
    channel = plate(175, 0, -24, 158, 33, 20, 9, 2) - spigot
    m.part("Bearing", spigot, "Slate")
    m.convex_collider("Bearing", spigot, "Slate")
    m.part("Supply", channel, "Frost")
    m.convex_collider("Supply", channel, "Frost")


def _rack():
    m = link(FOLDER, "Rack", ("Charcoal", "Slate", "Alloy"), brushed=True)
    m.material("Frost", (.51, .55, .57), .39, .01, 1040, (.5, .34))
    m.material("Wire", (.124, .168, .206), .4, .13, 6040, (.47, .34))
    m.material("Lagoon", (.034, .156, .194), .38, .0, 1040, (.54, .41))
    m.finish(["Frost", "Wire", "Lagoon"], tile_mm=35)
    # Upper wire rack. Small gaps between rods are bridged on the load-bearing plane.
    wires = [shaft(148, y, -6.5, 2.5, 200) for y in range(-192, 193, 24)]
    ties = [disk(0, 0, 0, 2.4, 396).rotate((90, 0, 0)).translate((x, 0, -11.4))
            for x in (51, 81, 113, 145, 177, 209, 241)]
    # Weld the rods to the faces of the two continuous perimeter guards.
    rims = [plate(102, 0, z, 306, 406, 6, 13) - plate(102, 0, z, 296, 396, 8, 9) for z in (-3, 37)]
    guards = union(rims)
    grid = union(wires+ties)
    m.part("Wires", grid - rims[0], "Wire")
    m.collider("Grid", (148, 0, -9), (200, 397, 10), "Wire")
    for i, sign in enumerate((-1, 1)):
        # Even at full extension the channels overlap by more than 100 mm.
        prism(m, f"Runner{i}", (102, sign*208, -23), (298, 12, 17), "Alloy", 3, .45)
        for j, x in enumerate((-22, 213)):
            prism(m, f"Carrier{i}_{j}", (x, sign*200, -16), (16, 4, 20), "Slate", 1.5)
        m.part(f"Guard{i}", rims[i], "Wire")
        for axis, x, y, w, d in (("Side", 102, 200*sign, 306, 6), ("End", 102+sign*150, 0, 6, 398)):
            m.collider(axis+str(i), (x, y, 17), (w, d, 45), "Wire")
        verticals = [disk(x, sign*200, 17, 2, 38) for x in range(-27, 239, 32)]
        verticals += [disk(102+sign*150, y, 17, 2, 38) for y in range(-180, 181, 24)]
        posts = union(verticals)
        m.part(f"Tines{i}", posts - guards, "Wire")
        # Each pull bridges two uprights. Its 30 × 64 mm finger opening is
        # unobstructed all the way down. The closed rack clears the door.
        for j, y in enumerate((sign*84, sign*156)):
            prism(m, f"Bracket{i}_{j}", (-65.5, y, 20), (31, 8, 13), "Slate", 2)
        prism(m, f"Grip{i}", (-89, sign*120, 20), (16, 94, 20), "Lagoon", 4, 1.6)
        treads = union(plate(-97, sign*120 + y, 20, 1.1, 1.6, 12, .49, .21)
                       for y in range(-27, 28, 6))
        m.detail(f"Traction{i}", treads, "Lagoon")
        ends = union(surround(16.6, 20.6, 2.1, .71, 3).rotate((90, 0, 0))
                     .translate((-89, sign*120+y, 20)) for y in (-35, 38))
        m.detail(f"GripCaps{i}", ends, "Slate")
        m.frame(f"Handle{i}", (-89, sign*120, 20))
    # Upturned, capped wires locate cups and bowls, leaving the rinse water a path out.
    guides = [(x, y) for x in (84, 244) for y in (-144, -96, -48, 0, 48, 96, 144)]
    guides += [(x, 0) for x in (116, 148, 180, 212)]
    prongs = []
    for i, (x, y) in enumerate(guides):
        stave = disk(x, y, 21, 2.35, 50)
        prongs.append(stave + disk(x, y, 47, 2.65, 4))
        m.collider(f"Prong{i}", (x, y, 22.5), (5, 5, 53), "Wire")
    m.part("Supports", union(prongs), "Wire")
    _caddy(m)
    smooth_turns(m, "Wires", "Tines0", "Tines1", "Supports", "Bearing", "Grip0", "Grip1",
                 "Insert", "Guard0", "Guard1")
    m.export([*NOTE, "Vinyl-coated wire basket. Upper slide rails, flatware insert and spray bearing travel together.",
              "The bowl support spans gaps in the wire mesh. All four utensil slots are open."], [STEEL, ABS])


def _spatula(size, depth):
    """Three narrow silicone spatulas from the same set. Origin at the handle stop."""
    m = Model(f"silicone_spatula/{size}", "Spatula")
    m.material("Apricot", (.89, .187, .018), .52, .0, 1130, (.89, .62))
    m.material("Neck", (.58, .60, .62), .3, .94, 7850, (.45, .31))
    m.material("Grip", (.042, .073, .087), .55, .02, 1010, (.87, .66))
    # Even the mould grain on exposed faces matches across all three lengths.
    m.finish(["Grip", "Apricot"], tile_mm=22, seed=7381)
    m.finish(["Neck"], tile_mm=32, pattern="brushed", seed=7381)
    paddle = Manifold.batch_hull([plate(0, 0, z, w, d, 1, r) for z, w, d, r in (
        (-depth+.5, 4, 24, 1.7), (-depth+7, 8, 28, 3.4),
        (-23, 11, 28, 4.2), (-14.5, 11, 15, 4.5))])
    m.part("Paddle", paddle, "Apricot")
    m.convex_collider("Paddle", paddle, "Apricot")
    stem = disk(0, 0, -7, 5.5, 14)
    m.part("Stem", stem - disk(0, 0, -7, 4.7, 14), "Neck")
    m.convex_collider("Stem", stem, "Neck")
    flange = plate(0, 0, 2, 38, 48, 4, 6, .55)
    m.part("Guard", flange, "Grip")
    m.convex_collider("Guard", flange, "Grip")
    hand = plate(0, 0, 45, 22, 24, 82, 7, 1.3)
    cavity = plate(0, 0, 39, 15, 17, 58, 4.5)
    eye = shaft(0, 0, 76, 4.5, 26)
    band = box(0, 0, 11, 26, 30, 4)
    shell = hand - eye - cavity
    m.part("Handle", shell - band, "Grip")
    m.part("Ring", shell ^ band, "Apricot")
    hand_ribs = union(surround(22.43, 24.43, 7.22, .27, .72).translate((0, 0, z))
                      for z in (17, 20, 23, 58, 61, 64))
    m.detail("ThumbStops", hand_ribs, "Grip")
    m.detail("Eyelets", union(place(ring(5.84, 1.25, .17), (x, 0, 76), side)
                              for x, side in ((11, "x"), (-11, "-x"))), "Neck")
    # Split off the two bevels to preserve the flat grip under convex cooking.
    profile = CrossSection.square((8, 10), True).offset(7, circular_segments=28)
    barrel = profile.extrude(79.4).translate((0, 0, 5.3))
    m.convex_collider("Grip", barrel, "Grip", cook_scale=100.)
    m.convex_collider("UpperRim", hand ^ box(0, 0, 85.35, 32, 32, 1.3), "Grip", cook_scale=100.)
    m.convex_collider("LowerRim", hand ^ box(0, 0, 4.65, 32, 32, 1.3), "Grip", cook_scale=100.)
    m.frame("Tip", (0, 0, -depth))
    m.frame("Clasp", (0, 0, 61))
    smooth_turns(m, "Paddle", "Stem", "Handle", "Ring", "Guard")
    m.export([*NOTE, "Narrow silicone scraper with a steel ferrule and moulded finger guard.",
              "The shoulder supports the tool on a flatware insert. Rigid blade approximation."], [STEEL])


def _bowl():
    m = Model("bowl/glazed", "RiceBowl")
    m.material("Porcelain", (.871, .826, .71), .22, .0, 2230, (.46, .32))
    m.material("Cerulean", (.02, .093, .226), .23, .0, 2230, (.46, .32))
    m.finish(["Porcelain", "Cerulean"], tile_mm=42, pattern="glaze", seed=1493345585)
    bowl = lathe([(66, 0), (69, 0), (69, 2), (65, 22), (55, 40), (40, 51), (34, 53),
                  (33, 58), (29, 58), (28, 54), (0, 54), (0, 49), (31, 49),
                  (39, 47), (52, 37), (61, 21)])
    band = disk(0, 0, 8, 75, 5) + disk(0, 0, 56, 37, 1.9)
    m.part("Rim", bowl ^ band, "Cerulean")
    m.part("Body", bowl - band, "Porcelain")
    m.convex_collider("Glaze", bowl, "Porcelain")
    smooth_turns(m, "Rim", "Body", angle=38)
    wrap_grain(m, "Rim", 67)
    foot = union([ring(17, .6), ring(15.4, .4), text_solid("STONE", 3.2)])
    m.detail("PotterMark", foot.translate((0, 0, 54)), "Cerulean")
    lines = union(lathe([(69.4-.2*z, z), (69.51-.2*z, z), (69.31-.2*z, z+1),
                         (69.2-.2*z, z+1)]) for z in (12., 16.))
    m.detail("BrushLines", lines, "Cerulean")
    m.export([*NOTE, "Small stoneware rice bowl loaded upside down. The convex hull spans the opening."], [])


def build():
    _case()
    _spray()
    _rack()
    for size, depth in (("short", 42), ("medium", 92), ("long", 109)):
        _spatula(size, depth)
    _bowl()
    assy = Assembly(FOLDER, "CompactDishwasher")
    case = assy.body("Case")
    anchor = UsdPhysics.FixedJoint.Define(assy.stage, "/CompactDishwasher/Anchor")
    anchor.CreateBody1Rel().SetTargets([case.GetPath()])
    rack = assy.body("Rack", BASKET)
    spray = assy.body("Spray", tuple(a+b for a, b in zip(BASKET, PIVOT)))
    assy.bearing("Rails", case, rack, "X", BASKET, (-231, 0), damping=118., max_force=1.45)
    joint = UsdPhysics.RevoluteJoint.Define(assy.stage, "/CompactDishwasher/Spindle")
    joint.CreateBody0Rel().SetTargets([rack.GetPath()])
    joint.CreateBody1Rel().SetTargets([spray.GetPath()])
    joint.CreateLocalPos0Attr(tuple(.001*v for v in PIVOT))
    joint.CreateAxisAttr("Z")
    joint.CreateCollisionEnabledAttr(False)
    lights = [((.067, 0, .969), 0., .020, .372, 17500.)]
    lights += [((.160, s*.221, .784), -90.*s, .138, .018, 23000.) for s in (-1, 1)]
    for i, (centre, pitch, width, height, intensity) in enumerate(lights):
        lamp = UsdLux.RectLight.Define(assy.stage, case.GetPath().AppendChild(f"InteriorLight{i}"))
        lamp.AddTranslateOp().Set(centre)
        lamp.AddRotateXOp().Set(pitch)
        lamp.CreateWidthAttr(width)
        lamp.CreateHeightAttr(height)
        lamp.CreateIntensityAttr(intensity)
        lamp.CreateEnableColorTemperatureAttr(True)
        lamp.CreateColorTemperatureAttr(5100.)
        lamp.CreateNormalizeAttr(False)
        lamp.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(True)
    assy.save([*NOTE, "The case is fixed to the base cabinet. The bearing and the pair of telescopic slides are passive.",
               "Three interior LED strips illuminate the open tub. The rotary bar has no angular limit or motor.",
               "The upper rack has a 231 mm slide with damped rolling resistance. The lower basket is out."],
              [ABS, STEEL, BEECH])


if __name__ == "__main__":
    build()
