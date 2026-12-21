"""A compact dishwasher on a floor cabinet, open towards -X. Dimensions in mm."""

from itertools import product

from manifold3d import CrossSection, Manifold
from pxr import Sdf, Usd, UsdLux, UsdPhysics

from .craft import ABS, BEECH, ESTIMATES, STEEL, disk, lathe, smooth_turns, text_solid, wrap_grain
from .instrument_parts import Assembly, link, prism
from .model import Model, _physx, box, face, plate, shaft, union

FOLDER = "compact_dishwasher"
PIVOT = (210, 0, 893)
BASKET = (145, 0, 705)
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


def _door(m):
    # Rollers run onto pressed channels in the open door.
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
    return hinge + rim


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
    # Recess the fixed skins around the hinge, the gasket and the side guides.
    guides = [plate(63, y, 656, 660, 6, 16, 2) for y in (-216, 216)]
    sockets = door_recess + union(guides)
    m.part("Sill", front - sockets, "Ivory")
    m.part("Tub", tub - sockets, "Alloy")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Side{i}", (244, sign*235, 811), (404, 18, 326), "Ivory")
        prism(m, f"Track{i}", (63, sign*203, 649.5), (660, 20, 3), "Charcoal", 6, .6)
        m.part(f"Guide{i}", guides[i], "Alloy")
        m.collider(f"Guide{i}", (63, sign*216, 656), (660, 6, 16), "Alloy")
        # Recessed side lamps send light below the bar and across the grips.
        prism(m, f"Diffuser{i}", (160, sign*224, 915), (141, 4, 20), "Frost", 1.8, .45)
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
    # Fixed water feed and suspension boss above the rotary spray bar.
    pipe = lathe([(0, 0), (21, 0), (21, 47), (29, 52), (29, 59), (0, 59)]).translate((210, 0, 915))
    m.part("Bearing", pipe, "Slate")
    m.convex_collider("Bearing", pipe, "Slate")
    m.part("Drain", disk(287, 0, 648.65, 59, 1.3), "Slate")
    m.convex_collider("Drain", disk(287, 0, 648.65, 59, 1.3), "Slate")
    prism(m, "DoorLight", (67, 0, 972), (21, 378, 4), "Frost", 3)
    smooth_turns(m, "Door", "Tub", "Shell", "Bearing", "SteelPanel")
    m.export([*NOTE, "A floor-fixed cabinet carries the compact appliance. The housing and door have hollow skins.",
              "The pump, plumbing and door mechanism are omitted. Contacts use the panel envelopes."], [BEECH, ABS])


def _spray():
    m = link(FOLDER, "Spray", ("Ivory",))
    m.material("Lagoon", (.013, .225, .323), .34, .04, 1040, (.39, .27))
    m.finish(["Lagoon"], tile_mm=34)
    body = plate(0, 0, 0, 320, 26, 20, 12.8, 2)
    ports = [(-s*x, s*y) for s in (-1, 1) for x, y in ((39, 0), (62, 5), (87, -4), (118, 4), (145, -3))]
    duct = plate(0, 0, 0, 316, 22, 16, 10.8, .7)
    duct += union(disk(x, y, -9, 2.3, 4) for x, y in ports)
    # The end jets point in opposite directions to turn the bar during a wash.
    jets = union(disk(0, 0, 0, 2.4, 6).rotate((90, 0, 0)).translate((s*134, s*12, -4))
                 for s in (-1, 1))
    ribs = union(plate(s*89, j*6, 10, 113, 1.8, 1.4, .85) for s, j in product((-1, 1), repeat=2))
    vane = body - duct - jets - ribs
    trim = plate(0, 0, 0, 322, 30, 2, 13)
    hub = lathe([(0, -10), (22, -10), (22, 13), (16, 16), (16, 22), (0, 22)])
    m.part("Manifold", vane - hub - trim, "Lagoon")
    m.part("Seam", (vane ^ trim) - hub, "Ivory")
    m.part("Hub", hub - disk(0, 0, 12, 11, 31), "Lagoon")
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
    m.frame("Bottom", (0, 0, -10))
    m.export([*NOTE, "Hollow ABS manifold. The nozzles open downwards. Contact ignores the jet holes.",
              "Viscous resistance at the spindle is an estimate for a freely turning dry bearing."], [ABS])
    # A light touch should turn the vane even before the main push.
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    _physx(stage.GetDefaultPrim(), "RigidBody", angularDamping=.1, sleepThreshold=1e-7)
    stage.GetRootLayer().Save()


def _caddy(m, frame):
    # A continuous carrying frame joins the perforated cells. The narrow connecting
    # rails sit outside the usable slots, so their openings are clear all the way down.
    for i, (y, d) in enumerate(((-122, 40), (0, 84), (122, 40))):
        for j, sign in enumerate((-1, 1)):
            prism(m, f"Bridge{i}_{j}", (sign*18, y, 76), (6, d, 8), "Slate", 2.)
            prism(m, f"BaseTie{i}_{j}", (sign*18, y, -2), (6, d, 4), "Frost", 2.)
    # The central handhold is moulded into the basket.
    handhold = plate(0, 0, 41, 12, 84, 90, 4, 1.5)
    handhold -= face(0, 0, 61, 16, 60, 31, 9)
    handhold -= union(face(0, y, 20, 16, 8, 34, 3) for y in range(-30, 34, 12))
    m.part("BasketHandle", handhold, "Frost")
    m.collider("BasketWeb", (0, 0, 21), (12, 84, 50), "Frost")
    m.collider("BasketGrip", (0, 0, 81), (12, 84, 10), "Frost")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"BasketEar{i}", (0, sign*36, 61), (12, 12, 30), "Frost")
    for i, y in enumerate((-172, -72, 72, 172)):
        deck = plate(0, y, -2, 46, 60, 4, 5)
        holes = union(disk(x, y+u, -2, 2.1, 6, 12) for x, u in product((-12, 0, 12), (-17, 0, 17)))
        m.part(f"Cell{i}", deck - holes - frame, "Frost")
        m.collider(f"Cell{i}", (0, y, -2), (46, 60, 4), "Frost")
        walls = []
        for j, sign in enumerate((-1, 1)):
            for x0, y0, w, d, n, count in ((sign*17, y, 4, 54, 0, 4), (0, y+sign*25, 30, 4, 1, 2)):
                bar = box(x0, y0, 38, w, d, 76)
                holes = union(box(x0+n*t, y0+(1-n)*t, 38, 7, 7, 59) for t in range(-6*count+6, 6*count, 12))
                walls.append(bar-holes)
                m.collider(f"Wall{i}_{j}_{n}", (x0, y0, 38), (w, d, 76), "Frost")
        m.part(f"Lattice{i}", union(walls) - frame, "Frost")
        collar = plate(0, y, 78, 44, 60, 4, 5, .5) - box(0, y, 78, 30, 46, 9)
        m.part(f"Collar{i}", collar, "Slate")
        for j, sign in enumerate((-1, 1)):
            m.collider(f"LipX{i}_{j}", (sign*18.5, y, 78), (7, 60, 4), "Slate")
            m.collider(f"LipY{i}_{j}", (0, y+sign*26.5, 78), (30, 7, 4), "Slate")
        m.frame(f"Cell{i}", (0, y, 0))


def _rack():
    m = link(FOLDER, "Rack", ("Charcoal", "Slate", "Alloy"), brushed=True)
    m.material("Frost", (.51, .55, .57), .39, .01, 1040, (.5, .34))
    m.material("Wire", (.124, .168, .206), .4, .13, 6040, (.47, .34))
    m.material("Lagoon", (.013, .225, .323), .35, .0, 1040, (.54, .41))
    m.finish(["Frost", "Wire", "Lagoon"], tile_mm=35)
    # Lower wire rack. Small gaps between rods are bridged on the load-bearing plane.
    wires = [shaft(102, y, -6.5, 2.5, 300) for y in range(-192, 193, 24)]
    ties = [disk(0, 0, 0, 2.4, 400).rotate((90, 0, 0)).translate((x, 0, -11.4))
            for x in (-46, -17, 17, 49, 81, 113, 145, 177, 209, 241, 250)]
    # Weld the rods to the faces of the two continuous perimeter guards.
    rims = [plate(102, 0, z, 306, 406, 6, 13) - plate(102, 0, z, 296, 396, 8, 9) for z in (-3, 47)]
    guards = union(rims)
    uprights = []
    grid = union(wires+ties)
    m.part("Wires", grid - rims[0], "Wire")
    m.collider("Grid", (102, 0, -9), (300, 397, 10), "Wire")
    for i, sign in enumerate((-1, 1)):
        # Cut the rail around the welded grid, wheel wells and carriers.
        runner = plate(102, sign*198, -12, 300, 7, 14, 2) - grid - rims[0]
        m.collider(f"Runner{i}", (102, sign*198, -12), (300, 7, 14), "Slate")
        for j, x in enumerate((-12, 216)):
            wheel = disk(0, 0, 0, 19, 12).rotate((90, 0, 0)).translate((x, sign*204, -35))
            m.part(f"Wheel{i}_{j}", wheel, "Charcoal")
            m.convex_collider(f"Wheel{i}_{j}", wheel, "Charcoal")
            carrier = plate(x, sign*196, -26, 13, 4, 21, 1)
            m.part(f"Carrier{i}_{j}", carrier, "Slate")
            m.collider(f"Carrier{i}_{j}", (x, sign*196, -26), (13, 4, 21), "Slate")
            runner = runner - wheel - carrier
        m.part(f"Runner{i}", runner, "Slate")
        m.part(f"Guard{i}", rims[i], "Wire")
        for axis, x, y, w, d in (("Side", 102, 200*sign, 306, 6), ("End", 102+sign*150, 0, 6, 398)):
            m.collider(axis+str(i), (x, y, 22), (w, d, 55), "Wire")
        verticals = [disk(x, sign*200, 22, 2, 48) for x in range(-27, 239, 32)]
        verticals += [disk(102+sign*150, y, 22, 2, 48) for y in range(-180, 181, 24)]
        posts = union(verticals)
        uprights.append(posts)
        m.part(f"Tines{i}", posts - guards, "Wire")
        # Each pull bridges two uprights. Its 30 × 64 mm finger opening is
        # unobstructed all the way down. The closed rack clears the door.
        for j, y in enumerate((sign*84, sign*156)):
            prism(m, f"Bracket{i}_{j}", (-65.5, y, 20), (31, 8, 13), "Slate", 2)
        prism(m, f"Grip{i}", (-89, sign*120, 20), (16, 94, 20), "Lagoon", 4, 1.6)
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
    # Notch the outer caddy cells where they clip over the wire frame.
    _caddy(m, guards + union(uprights))
    smooth_turns(m, "Wires", "Tines0", "Tines1", "Supports")
    m.export([*NOTE, "Vinyl-coated wire basket. The rollers, grips and partitioned caddy travel with the rack.",
              "Flat collision planes span gaps in the basket wire and perforated cell walls."], [STEEL, ABS])


def _scraper(name, height):
    m = Model(name, "Spatula")
    m.material("Apricot", (.68, .178, .042), .56, .0, 1130, (.89, .62))
    m.material("Neck", (.58, .60, .62), .3, .94, 7850, (.45, .31))
    m.material("Grip", (.042, .073, .087), .55, .02, 1010, (.87, .66))
    m.finish(["Grip", "Apricot"], tile_mm=22)
    paddle = Manifold.batch_hull([plate(0, 0, z, w, d, 1, r) for z, w, d, r in (
        (.5, 18, 35, 3.7), (5, 18, 36, 3.8), (52, 19, 36, 4.2), (70.5, 14, 21, 4.5))])
    m.part("Paddle", paddle, "Apricot")
    # The loose blade settles on the perforated caddy floor. Use a planar
    # contact patch inset just inside its radiused corners for the last mm.
    if name == "baking_spatula":
        m.convex_collider("Paddle", paddle - box(0, 0, -.6, 40, 48, 3.2), "Apricot")
        m.collider("Lip", (0, 0, .5), (15.8, 32.8, 1), "Apricot", contact_offset_mm=.24)
    else:
        m.convex_collider("Paddle", paddle, "Apricot")
    # Matching tools have the same ferrule and accent ring. The exposed neck cannot
    # identify a hidden handle by its colour or by the length of the steel shaft.
    grip_start = 102
    length = grip_start-71
    stem = disk(0, 0, 71 + length/2, 5.5, length)
    m.part("Stem", stem - disk(0, 0, 71 + length/2, 4.7, length), "Neck")
    m.convex_collider("Stem", stem, "Neck")
    mid = (height+grip_start)/2
    hand = plate(0, 0, mid, 22, 24, height-grip_start, 7, 1.3)
    cavity = plate(0, 0, mid-6, 15, 17, height-grip_start-24, 4.5)
    end = shaft(0, 0, height-10, 4.5, 26)
    band = box(0, 0, grip_start+7, 26, 30, 4)
    shell = hand - end - cavity
    m.part("Handle", shell - band, "Grip")
    m.part("Ring", shell ^ band, "Apricot")
    if name == "baking_spatula":
        # Retain both sides of the straight contact band under convex reduction.
        profile = CrossSection.square((8, 10), True).offset(7, circular_segments=28)
        barrel = profile.extrude(height-grip_start-2.6).translate((0, 0, grip_start+1.3))
        m.convex_collider("Grip", barrel, "Grip", cook_scale=100.)
        m.convex_collider("UpperRim", hand ^ box(0, 0, height-.65, 32, 32, 1.3), "Grip", cook_scale=100.)
        m.convex_collider("LowerRim", hand ^ box(0, 0, grip_start+.65, 32, 32, 1.3), "Grip", cook_scale=100.)
    else:
        m.convex_collider("Grip", hand, "Grip")
    m.frame("Top", (0, 0, height))
    m.frame("Clasp", (0, 0, height-34))
    smooth_turns(m, "Paddle", "Stem", "Handle", "Ring")
    m.export([*NOTE, "Upright silicone spreader with a hollow moulded grip on stainless tubing.",
              "Rigid blade under light scraping loads, shallow bevel at the standing end."], [STEEL])


def _bowl():
    m = Model("rice_bowl", "RiceBowl")
    m.material("Porcelain", (.871, .826, .71), .22, .0, 2230, (.46, .32))
    m.material("Cerulean", (.02, .093, .226), .23, .0, 2230, (.46, .32))
    m.finish(["Porcelain", "Cerulean"], tile_mm=42, pattern="glaze")
    bowl = lathe([(66, 0), (69, 0), (69, 2), (65, 22), (55, 40), (40, 51), (34, 53),
                  (33, 58), (29, 58), (28, 54), (0, 54), (0, 49), (31, 49),
                  (39, 47), (52, 37), (61, 21)])
    band = disk(0, 0, 8, 75, 5) + disk(0, 0, 56, 37, 1.9)
    m.part("Rim", bowl ^ band, "Cerulean")
    m.part("Body", bowl - band, "Porcelain")
    m.convex_collider("Glaze", bowl, "Porcelain")
    smooth_turns(m, "Rim", "Body", angle=38)
    wrap_grain(m, "Rim", 67)
    m.export([*NOTE, "Small stoneware rice bowl loaded upside down. The convex hull spans the opening."], [])


def build():
    _case()
    _spray()
    _rack()
    _scraper("silicone_scraper", 247)
    _scraper("jar_spatula", 169)
    _scraper("baking_spatula", 186)
    _bowl()
    assy = Assembly(FOLDER, "CompactDishwasher")
    case = assy.body("Case")
    anchor = UsdPhysics.FixedJoint.Define(assy.stage, "/CompactDishwasher/Anchor")
    anchor.CreateBody1Rel().SetTargets([case.GetPath()])
    rack = assy.body("Rack", BASKET)
    spray = assy.body("Spray", PIVOT)
    assy.bearing("Rails", case, rack, "X", BASKET, (-231, 0), damping=118., max_force=1.45)
    joint = UsdPhysics.RevoluteJoint.Define(assy.stage, "/CompactDishwasher/Spindle")
    joint.CreateBody0Rel().SetTargets([case.GetPath()])
    joint.CreateBody1Rel().SetTargets([spray.GetPath()])
    joint.CreateLocalPos0Attr(tuple(.001*v for v in PIVOT))
    joint.CreateAxisAttr("Z")
    joint.CreateCollisionEnabledAttr(False)
    lights = [((.067, 0, .969), 0., .020, .372, 17500.)]
    lights += [((.160, s*.221, .915), -90.*s, .138, .018, 23000.) for s in (-1, 1)]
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
    assy.save([*NOTE, "The case is fixed to the base cabinet. The bearing and the pair of roller guides are passive.",
               "Three interior LED strips illuminate the open tub. The rotary bar has no angular limit or motor.",
               "The roller guides are represented by one slide with 231 mm travel and damped rolling resistance."],
              [ABS, STEEL, BEECH])


if __name__ == "__main__":
    build()
