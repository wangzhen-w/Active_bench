"""Two-channel desktop mixer. Local +X is the high end of both faders."""

from itertools import product

from manifold3d import Manifold

from .craft import inlay, print_variants, slot_screws, smooth_turns, text_solid
from .instrument_parts import Assembly, NOTES, STOCK
from .model import Model, box, plate, shaft, union
from .trim import data_plate, place, ring, sticker, surround

FADER = "https://tech.alpsalpine.com/e/products/detail/RS6011DP6003/"
CHANNELS = (("Mic", 32, "Ivory"), ("Music", -32, "Tangerine"))
LEVELS = (2, 4, 6, 8)
MID = -78
PITCH = 6


def lettering(text, height, x, y, z, depth=.07):
    # Operator sits at -X. The microphone is on their left.
    return text_solid(text, height, depth).rotate((0, 0, -90)).translate((x, y, z))


def chassis(m):
    feet = []
    for i, (x, y) in enumerate(product((-122, 22), (-61, 61))):
        feet.append(plate(x, y, 1.5, 17, 16, 3, 4, .4))
        m.collider(f"Foot{i}", (x, y, 1.5), (16, 15, 3), "Rubber")
    m.part("Pads", union(feet), "Rubber")

    shell = plate(-50, 0, 28.5, 176, 152, 51, 9, .85)
    inside = plate(-50, 0, 32, 170, 146, 52, 6)
    m.part("ChassisPlate", plate(-50, 0, 6.9, 165, 138, 1.8, 5), "Steel")

    # Three 1/4-inch panel jacks for the two inputs and the line output.
    holes, sockets, nuts = [], [], []
    for i, y in enumerate((-48, 0, 48)):
        holes.append(shaft(36.5, y, 34, 5, 4))
        bore = shaft(30, y, 34, 3.2, 23)
        sockets.append(shaft(28, y, 34, 5, 20) - bore)
        nuts.append(shaft(39, y, 34, 7.5, 2) - bore)
        m.convex_collider(f"Jack{i}", shaft(39, y, 34, 7.5, 2), "Steel")
    m.part("Enclosure", shell - inside - union(holes), "Graphite")
    m.part("Sockets", union(sockets), "Ink")
    m.part("JackCollars", union(nuts), "Steel")
    m.coating("WhiteInk", (.71, .68, .6), .51)
    captions = (("LINE", -48), ("OUT", 0), ("MIC", 48))
    m.detail("Connections", union(place(text_solid(text, 3.6), (38, y, 20), "x")
                                  for text, y in captions), "WhiteInk")
    m.detail("Washers", union(place(ring(9., 1.5, .31), (38, y, 34), "x")
                              for y in (-48, 0, 48)), "Ink")
    m.detail("CaseSeam", surround(176.6, 152.6, 9.3, .39, 1.3).translate((-50, 0, 50)), "Ink")
    m.detail("SideSlots", union(place(plate(0, 0, .15, 3.65, 22., .3, 1.7),
                                       (x, 76*sign, 32), "y" if sign > 0 else "-y")
                                for x in range(-45, 22, 7) for sign in (-1, 1)), "Ink")
    sticker(m, "ModelPlate", (-138, 0, 26), 56, 18, data_plate("MX 2", "STEREO", dark=True), side="-x")
    # No loose parts can enter the chassis. Preserve both stem openings above it.
    m.convex_collider("Chassis", shell ^ box(-50, 0, 22, 180, 160, 46), "Graphite")


def faceplate(m):
    deck = plate(-50, 0, 55.5, 176, 152, 3, 9, .5)
    holes, heads = slot_screws(product((-128, -35), (-64, 64), (57,)))
    slots, markings, tracks = [], [], []
    for label, level in (("Zero", 0), ("Ten", 10)):
        m.frame(label, (MID + PITCH*(level-5), 0, 57))
    for name, y, _ in CHANNELS:
        slot = plate(MID, y, 55, 68, 4, 8, 1.9)
        slots.append(slot)
        rail = plate(MID, y, 48.5, 84, 14, 11, 2)
        race = box(MID, y, 48.25, 73, 9.4, 6.5)
        tracks.append(rail - race - slot)
        side = 1 if y > 0 else -1
        markings.append(lettering(name.upper(), 5, -126, y, 57))
        for level in range(11):
            x = MID + PITCH*(level-5)
            major = level % 2 == 0
            for sign in (-1, 1):
                length = 5 if major else 2.6
                markings.append(box(x, y+sign*(17+length/2), 57.035,
                                    .9 if major else .55, length, .07))
            if major:
                markings.append(lettering(str(level), 5.5, x, side*62, 57))
    m.part("SliderTracks", union(tracks), "Ink")
    m.part("Faceplate", deck - holes - union(slots), "Panel")
    m.part("Fasteners", heads, "Steel")
    m.part("ScreenPrint", union(markings), "Ink")
    m.detail("TrackLine", union(surround(71.4, 7.2, 3.2, .61, .08).translate((MID, y, 57))
                                 for y in (-32, 32)), "Graphite")
    m.detail("Keylines", union(box(-81, y, 57.045, 101, .56, .09) for y in (-4.7, 4.7)), "Ink")
    m.detail("Legend", lettering("MX  2     /     AUDIO", 3.75, -79, 0, 57), "Graphite")

    # Five convex regions around the two slots. The bearing connects the cap
    # to the frame, so its internal sliding surfaces need no extra constraints.
    for i, (x, y, w, d) in enumerate(((-125, 0, 26, 152), (-3, 0, 82, 152),
                                      (MID, 0, 68, 60), (MID, 55, 68, 42),
                                      (MID, -55, 68, 42))):
        m.convex_collider(f"Panel{i}", deck ^ box(x, y, 55.5, w, d, 4), "Panel")
    # Enclose the case walls and the stationary track shoulders up to the deck.
    sides = [(-50, 74.5, 170, 3), (-50, -74.5, 170, 3),
             (-136.5, 0, 3, 138), (36.5, 0, 3, 138)]
    for i, (x, y, w, d) in enumerate(sides):
        m.collider(f"Wall{i}", (x, y, 49.5), (w, d, 9), "Graphite")
    for i, (_, y, _) in enumerate(CHANNELS):
        for j, sign in enumerate((-1, 1)):
            m.collider(f"Rail{i}_{j}", (MID, y+sign*4.65, 49.5), (84, 4.7, 9), "Ink")


def cue_card(m):
    bridge = plate(4, 0, 65.65, 64, 146, 17.3, 7, .9)
    hollow = plate(4, 0, 64, 59, 141, 15.6, 4.5)
    holes, heads = slot_screws(product((-17, 21), (-62, 62), (74.3,)))
    m.part("CardHolder", bridge - hollow - holes, "Graphite")
    m.part("HolderBolts", heads, "Steel")
    m.detail("CardGasket", surround(52, 106, 5, 1.7, .22).translate((0, 0, 74.3)), "Ink")
    m.detail("BridgeLine", surround(60, 142, 5, .59, .14).translate((4, 0, 74.3)), "Panel")
    m.convex_collider("Bridge", bridge, "Graphite")

    # The sealed edge is visible below the printed laminate. Cut the ink *into*
    # the face so every pixel shares the very same surface normal and gloss.
    edge = plate(0, 0, 74.5, 48, 102, .4, 3.5, .12)
    face = plate(0, 0, 74.85, 46, 100, .3, 2.5)
    m.part("SealedEdge", edge, "Laminate")
    # A convex mesh this thin can collapse to a tetrahedron in PhysX.
    m.collider("CueCard", (0, 0, 74.65), (46, 100, .7), "Laminate")
    header = union([lettering("MIC", 5.5, 16, 24, 74.6, .5),
                    lettering("MUSIC", 5.5, 16, -24, 74.6, .5),
                    box(0, 0, 74.85, 38, .7, .5)])
    digits = {v: lettering(str(v), 22, 0, 0, 74.6, .5) for v in LEVELS}
    marks = {f"{a}_{b}": union((header, digits[a].translate((0, 24, 0)),
                                digits[b].translate((0, -24, 0))))
             for a, b in product(LEVELS, repeat=2)}
    print_variants(m, "Mix", face, marks, "Card", "Lettering")


def frame():
    m = Model("mixer_console/Frame", "Frame")
    m.material("Graphite", (.029, .035, .046), .43, 0., 1040, (.47, .34))
    m.material("Steel", (.51, .52, .54), .31, .94, 7850, (.39, .28))
    m.material("Panel", (.42, .43, .45), .43, .61, 2700, (.43, .31))
    m.material("Rubber", (.012, .015, .019), .74, 0., 1120, (.92, .72))
    m.material("Ink", (.008, .011, .016), .48, 0., 1040, (.47, .34))
    m.material("Laminate", (.23, .25, .28), .12, 0., 1250, (.43, .32))
    m.material("Card", (.029, .036, .046), .12, 0., 1250)
    m.material("Lettering", (.65, .60, .49), .12, 0., 1250)
    m.finish(["Graphite"], tile_mm=37)
    m.finish(["Panel", "Steel"], tile_mm=74, pattern="brushed")
    m.gloss(["Laminate", "Card", "Lettering"])
    chassis(m)
    faceplate(m)
    cue_card(m)
    smooth_turns(m, "Enclosure", "JackCollars", "Sockets", "Faceplate", "CardHolder")
    m.export(NOTES + [
        "Steel chassis plate supplies ballast. Rear jack openings are visual details only.",
        "The laminated insert uses equal-density print at an estimated bulk 1250 kg/m³. "
        "Every cue has the same solid geometry, mass distribution and contact surfaces.",
    ], STOCK)


def fader(name, colour):
    m = Model(f"mixer_console/{name}", name)
    rgb = (.81, .76, .66) if colour == "Ivory" else (.93, .183, .022)
    m.material(colour, rgb, .39, 0., 1040, (.52, .39))
    m.material("Index", (.009, .012, .016), .39, 0., 1040, (.52, .39))
    m.material("Steel", (.47, .48, .5), .32, .93, 7850, (.39, .28))
    m.material("Runner", (.019, .022, .026), .49, 0., 1400, (.26, .19))
    m.finish([colour, "Index"], tile_mm=31)
    runner = plate(0, 0, -11.75, 10, 8, 5.5, 1.3, .45)
    stem = box(0, 0, -1.5, 5.8, 1.6, 15)
    m.part("Carriage", runner, "Runner")
    m.part("Lever", stem, "Steel")
    m.convex_collider("Carriage", runner, "Runner")
    m.collider("Lever", (0, 0, -4.5), (5.8, 1.6, 9), "Steel")

    # Concave finger saddle, paired grip grooves and through-colour index stripe.
    saddle = Manifold.cylinder(36, 22, circular_segments=96, center=True)
    saddle = saddle.rotate((90, 0, 0)).translate((0, 0, 33.5))
    cap = plate(0, 0, 6.5, 16, 30, 13, 2.4, .65) - saddle
    grooves = union(plate(x, 0, 12.8, .7, 24, h, .3)
                    for sign in (-1, 1) for x, h in ((sign*4, 2.6), (sign*6, 1.6)))
    stripe = box(0, 0, 6.5, 1.6, 34, 15)
    inlay(m, "Grip", cap - grooves - stem, colour, "IndexLine", stripe, "Index")
    smooth_turns(m, "Grip", "IndexLine", "Carriage")
    # Use the long flat sides as the pushing surfaces. Split them from
    # the curved shoulder so the convex hull approximation of the saddle
    # cannot move a contact inside the face of the fader.
    for i, x in enumerate((-6, -2, 2, 6)):
        band = box(x, 0, 6.5, 4, 34, 15) ^ box(0, 0, 6.5, 15, 34, 15)
        m.convex_collider(f"Grip{i}", cap ^ band, colour)
    for side, key in ((1, "Plus"), (-1, "Minus")):
        m.collider(f"Push{key}", (side*7.75, 0, 6.5), (.5, 25.2, 11.7), colour)
    m.export(NOTES + [
        "Steel lever and a captive acetal runner of estimated density 1400 kg/m³. "
        "Groove relief and ink are omitted from the gripper contact surface.",
    ], STOCK + [FADER])


def build():
    frame()
    for name, _, colour in CHANNELS:
        fader(name, colour)
    assembly = Assembly("mixer_console", "Mixer")
    base = assembly.body("Frame")
    for name, y, _ in CHANNELS:
        center = (MID, y, 60)
        slider = assembly.body(name, center)
        assembly.bearing(name+"Guide", base, slider, "X", center, (-30, 30),
                         damping=25., max_force=.5)
    assembly.save([
        "Free-standing two-channel control surface. Audio and electronics are not simulated.",
        "The RS6011DP6003 informs the 60 mm travel, 15 mm lever and nominal 0.5 N operating "
        "force. Each guide uses a passive damper capped at that force from 20 mm/s.",
    ], [FADER])


if __name__ == "__main__":
    build()
