"""Build the compact desktop. Rear is +X, the bottom of the rubber feet is Z=0."""

from itertools import permutations
from math import cos, radians, sin

from manifold3d import Manifold

from .craft import smooth_turns, text_solid
from .model import Model, REFERENCES, box, connector_materials, face, plate, rounded, shaft, union, usb_mark
from .trim import data_plate, place, ring, sticker, surround


def _socket(m, number):
    # All socket geometry is relative to the mouth, including the compliant retaining leaves.
    def add(name, body, mat):
        m.part(name, body, mat, f"Port{number}")

    def hit(name, pos, size, mat, angles=None):
        m.collider(name, pos, size, mat, f"Port{number}", angles)

    plate_blank = face(-1.70, 0, 0, 2.70, 22, 16, 1.32, .22)
    pedestal = face(-3.35, 0, 0, .6, 23.6, 17.5, 1.55)
    # Labels are upright when looking at the vertical rear panel.
    # Move the entire labelled module, including its physical mating frame.
    add("Label", face(-.98, 0, -12.55, .04, 11.5, 7.8, 1.5), "Polymer")
    label = text_solid(str(number), 6.7, .035).rotate((90, 0, 90))
    add("Number", label.translate((-.96, 0, -12.55)), "Ink")
    add("Bezel", (plate_blank + pedestal) - face(-1.5, 0, 0, 5, 13.79, 6.55, .68), "Polymer")
    add("Symbol", usb_mark().scale((.62, .62, 1)).rotate((0, 90, 0)).translate((-.335, 0, -5.53)), "Ink")
    for i, sign in enumerate((-1, 1)):
        hit(f"BezelSide{i}", (-1.75, sign*9, 0), (2.8, 4.35, 16.35), "Polymer")
        hit(f"BezelEdge{i}", (-1.75, 0, sign*5.71), (2.8, 13.66, 4.88), "Polymer")

    def bell(x, length, d, h, delta):
        lip = rounded(h, d, .47).extrude(length, scale_top=((h+delta)/h, (d+delta)/d))
        return lip.rotate((0, 90, 0)).translate((x, 0, 0))

    shield = face(-5.43, 0, 0, 9.74, 13.1, 5.72, .63) + bell(-.6, .6, 13.1, 5.72, .9)
    shield -= face(-5.55, 0, 0, 10, 12.5, 5.12, .36) + bell(-.6, .72, 12.5, 5.12, 1.08)
    add("Housing", face(-13.73, 0, 0, 6.86, 13.1, 6.8, .55), "Polymer")
    hit("Stop", (-13.73, 0, 0), (6.86, 13.1, 6.8), "Polymer")
    tongue = face(-6.07, 0, .90, 8.46, 11.10, 1.80, .27, .23)
    add("Tongue", tongue, "BluePBT")
    hit("Tongue", (-6.19, 0, .90), (8.22, 11.10, 1.80), "BluePBT")
    hit("Nose", (-1.96, 0, .90), (.24, 10.82, 1.34), "BluePBT")
    fingers = [box(-5.71, y, -.025, 3.07, .89, .05) for y in (-3.5, -1, 1, 3.5)]
    fingers += [box(-3.35, y, -.025, 2.22, .54, .05) for y in (-4, -2, 0, 2, 4)]
    add("Contacts", union(fingers), "PlatedCopper")
    leaves = []
    for i, sign in enumerate((-1, 1)):
        hit(f"Wall{i}", (-5.45, sign*6.40, 0), (9.7, .30, 5.72), "Nickel")
        hit(f"Rail{i}", (-5.45, 0, sign*2.71), (9.7, 12.5, .30), "Nickel")
        hit(f"GuideY{i}", (-.39, sign*6.595, 0), (.75, .30, 6.08), "Nickel", (0, 0, sign*36.87))
        hit(f"GuideZ{i}", (-.39, 0, sign*2.905), (.75, 13.45, .30), "Nickel", (0, -sign*36.87, 0))
        # The shallow lead-in slides over the plug. The trailing edge catches the window.
        angle = radians(11)
        x = -4.12 + 1.06*cos(angle) - .13*sin(angle)
        z = sign*(2.13 + 1.06*sin(angle) + .13*cos(angle)) - .09
        for j, y in enumerate((-3, 3)):
            size = (2.12, 1.10, .26)
            tilt = (0, -sign*11, 0)
            leaves.append(box(0, 0, 0, *size).rotate(tilt).translate((x, y, z)))
            hit(f"Detent{i}{j}", (x, y, z), size, "Spring", tilt)
    contacts = union(leaves)
    add("Shield", shield - contacts, "Nickel")
    add("Retainers", contacts, "Spring")
    frame = surround(21.4, 15.4, 1.18, .32, .07)
    m.detail("SocketTrim", place(frame, (-.35, 0, 0), "x"), "BlackOxide", f"Port{number}")


def _fasteners(m):
    screws = []
    for y in (-42, 42):
        for z in (18, 125):
            screw = shaft(69.43, y, z, 2.18, .86)
            screw -= box(69.74, y, z, .58, 2.94, .56) + box(69.74, y, z, .58, .56, 2.94)
            screws.append(screw)
    for x in (-59, 59):
        for y in (-49, 49):
            screw = Manifold.cylinder(.72, 2.13, circular_segments=32)
            screw -= Manifold.cylinder(.64, 1.17, circular_segments=6).translate((0, 0, .29))
            screws.append(screw.translate((x, y, 139.28)))
    m.part("Fasteners", union(screws), "BlackOxide")


def _chassis(m):
    feet = []
    for i, (x, y) in enumerate(((-52, -43), (-52, 43), (52, -43), (52, 43))):
        feet.append(plate(x, y, 1.5, 17, 15, 3, 3, .5))
        m.collider(f"Foot{i}", (x, y, 1.5), (16, 14, 3), "Rubber")
    m.part("Feet", union(feet), "Rubber")
    m.part("Base", plate(0, 0, 5, 136, 116, 4, 6, .7), "Panel")
    walls = plate(0, 0, 71, 140, 120, 128, 8, .55) - plate(0, 0, 71, 136, 116, 132, 6)
    walls -= face(69, 0, 71, 8, 97, 115, 4)
    vents = union(plate(x, 0, 0, 2.65, 31.3, 126, 1.31).rotate((90, 0, 0))
                  .translate((0, 0, 37)) for x in range(-42, 43, 6))
    m.part("Chassis", walls-vents, "Anodized")
    m.part("IntakeFilter", union(box(0, y, 37, 100, 1.6, 38) for y in (-57.2, 57.2)), "Filter")
    m.part("Gasket", plate(0, 0, 135.55, 138, 118, 1.1, 7) - plate(0, 0, 135.55, 131, 111, 2, 5), "Rubber")
    lid = plate(0, 0, 138.05, 139.8, 119.8, 3.9, 7.9, .72)
    recess = union(Manifold.cylinder(1, 2.28, circular_segments=32).translate((x, y, 139.28))
                   for x in (-59, 59) for y in (-49, 49))

    def disk(r):
        return Manifold.cylinder(6, r, circular_segments=128).translate((0, 0, 135))

    vents = union(disk(r) - disk(r-2.72) for r in range(14, 45, 5))
    ribs = union(box(0, 0, 138, 96, 2.32, 8).rotate((0, 0, angle)) for angle in (15, 75, 135))
    m.part("ExhaustGrille", lid-recess-(vents-ribs), "Anodized")
    trim = Manifold.cylinder(.055, 46.45, circular_segments=144) - Manifold.cylinder(.055, 45.88, circular_segments=144)
    m.part("Trim", trim.translate((0, 0, 140)), "Chamfer")
    ring = shaft(-70.29, 0, 103, 7.31, .58) - shaft(-70.29, 0, 103, 6.49, 1)
    m.part("PowerRing", ring, "Chamfer")
    m.part("PowerButton", shaft(-70.42, 0, 103, 6.27, .84), "Panel")
    m.part("StatusLED", shaft(-70.1, 0, 86, .91, .2), "Lens")
    power = shaft(-70.86, 0, 103, 3.67, .04) - shaft(-70.86, 0, 103, 3.06, .15)
    m.part("PowerMark", power-box(-70.86, 0, 106.4, .1, 3, 1.6) +
           box(-70.86, 0, 105.46, .04, .64, 3.5), "Ink")

    m.collider("Base", (0, 0, 5), (134, 113, 4), "Panel")
    m.collider("Front", (-69, 0, 71), (2, 106, 128), "Anodized")
    m.collider("Button", (-70.42, 0, 103), (.84, 12, 12), "Panel")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Side{i}", (0, sign*59, 71), (125, 2, 128), "Anodized")
        m.collider(f"Flange{i}", (69, sign*50.5, 71), (2, 4, 128), "Anodized")
        for j, end in enumerate((-1, 1)):
            m.collider(f"Corner{i}{j}", (end*66.43, sign*56.43, 71), (10.6, 2.8, 128), "Anodized",
                       angles=(0, 0, -end*sign*45))
    m.collider("Lid", (0, 0, 137.5), (138, 118, 5), "Anodized")
    m.collider("BottomRim", (69, 0, 10.25), (2, 97, 6.5), "Anodized")
    m.collider("TopRim", (69, 0, 131.75), (2, 97, 6.5), "Anodized")


def _interior(m):
    m.part("MainBoard", box(51.9, 0, 69, 1.6, 107, 113), "FR4")
    m.part("Processor", box(49.1, 0, 64, 4, 37, 37), "IC")
    m.part("PowerSupply", plate(-17.4, 0, 18, 96, 103, 21, 3), "PSU")
    m.part("HeatSpreader", box(44.6, 0, 64, 5, 71, 67), "Copper")
    fins = union(box(3, y, 67, 78.2, .47, 60) for y in range(-34, 35, 3))
    m.part("HeatSink", fins, "Panel")
    fan = plate(0, 0, 119, 93, 93, 24, 5) - Manifold.cylinder(26, 45.35, circular_segments=96).translate((0, 0, 106))
    blades = union(plate(27, 4, 0, 32, 12, 1.36, 5).rotate((20, 0, 0))
                   .rotate((0, 0, i*40)).translate((0, 0, 120)) for i in range(9))
    hub = Manifold.cylinder(19, 14.9, circular_segments=64).translate((0, 0, 109))
    m.part("Fan", fan + blades + hub, "Polymer")


def _rear(m):
    panel = face(68, 0, 71, 2, 96.8, 114.8, 4, .25)
    flange = face(66.7, 0, 71, .6, 102, 120, 5) - face(66.7, 0, 71, 1, 94, 112, 3)
    m.part("PanelFlange", flange, "Panel")
    slots = union(face(68, y, z, 6, 36, 2.54, 1.22) for z in range(27, 65, 5) for y in (-21, 21))
    bays = union(face(68, y, 104, 6, 22.35, 16.35, 1.52) for y in (-26, 0, 26))
    dc = shaft(68, -29, 80, 4.57, 6)
    lan = face(68, 28, 80, 6, 16.61, 13.75, .53)
    video = face(68, 0, 80, 6, 16.82, 6.96, .77)
    m.part("RearPanel", panel-slots-bays-lan-dc-video, "Panel")
    m.part("RearFilter", box(63.1, 0, 44, 1.5, 92, 47), "Filter")
    m.part("Barrel", shaft(63.2, -29, 80, 4.35, 12) - shaft(64, -29, 80, 3.12, 11), "Polymer")
    m.part("PowerJack", shaft(63.85, -29, 80, 1, 10.7) +
           (shaft(69.25, -29, 80, 4.28, .1) - shaft(69.25, -29, 80, 3.15, .3)), "Nickel")
    m.part("RJ45", face(61, 28, 80, 16.36, 16.2, 13.3, .45) - box(62, 28, 80, 15, 15.43, 12.56), "Nickel")
    jack = box(62, 28, 80, 14, 15.4, 12.5) - box(63, 28, 80.83, 14, 12.25, 8.51)
    m.part("Jack", jack - box(63, 28, 75.6, 14, 5.46, 2.16), "Polymer")
    m.part("Pins", union(box(0, 0, 0, 9.32, .45, .25).rotate((0, -16, 0))
                         .translate((61.5, 24.44+1.02*i, 82.73)) for i in range(8)), "PlatedCopper")
    m.part("LinkLEDs", union(box(69.1, y, 75.4, .2, 2.77, 1.38) for y in (22.82, 33.18)), "Lens")
    hdmi = face(63.7, 0, 80, 10.9, 16.3, 6.45, .55) - face(64.3, 0, 80, 10, 15.4, 5.55, .47)
    m.part("VideoShell", hdmi, "Nickel")
    m.part("VideoBlade", box(63.87, 0, 80, 9, 11.77, 1.15), "Polymer")
    m.part("VideoPins", union(box(66, y*.88, 80.61, 4.52, .46, .07) for y in range(-5, 6)), "PlatedCopper")
    display = face(69.014, 0, 70, .028, 5.6, 3.35, .41) - face(69.014, 0, 70, .04, 4.9, 2.65, .17)
    display += box(69.014, 0, 67.93, .028, 1.15, .8) + box(69.014, 0, 67.48, .028, 3.2, .35)
    network = box(69.014, 28, 69.65, .028, 5.8, .34) + box(69.014, 28, 70.1, .028, .34, 1.16)
    network += face(69.014, 28, 71.16, .028, 1.96, 1.26, .15)
    for y in (25.27, 30.73):
        network += box(69.014, y, 69.28, .028, .34, 1) + face(69.014, y, 68.3, .028, 1.88, 1.26, .15)
    dc_mark = box(69.014, -29, 70.33, .028, 6.6, .47)
    dc_mark += union(box(69.014, y, 69.08, .028, 1.83, .41) for y in (-31.37, -29, -26.63))
    m.part("PortSymbols", display + network + dc_mark, "Ink")
    m.detail("PortRail", place(surround(92, 110, 3.5, .48, .08), (69, 0, 71), "x"), "BlackOxide")
    m.detail("IOLegend", place(text_solid("I / O     •     SUPERSPEED", 2.7), (69, 0, 119), "x"), "Ink")
    m.detail("SocketRims", union(place(ring(2.68, .45, .19), (69, y, z), "x")
                                  for y in (-42, 42) for z in (18, 125)), "Chamfer")
    sticker(m, "Inventory", (69, 0, 19.25), 26, 6.1, data_plate("M 140", "DESKTOP", dark=True), side="x")

    # No collider spans a module aperture. Fine ventilation slots are a rigid screen.
    for num, (bottom, top) in enumerate(((13.5, 73.1), (86.9, 95.825), (112.175, 128.5))):
        m.collider(f"Panel{num}", (68, 0, (bottom+top)/2), (2, 97, top-bottom), "Panel")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Divider{i}", (68, sign*13, 104), (2, 3.65, 16.35), "Panel")
        m.collider(f"Border{i}", (68, sign*42.83, 104), (2, 11.35, 16.35), "Panel")
    m.collider("IOBoard", (55.5, 0, 80), (5, 97, 13.8), "Polymer")
    for i, (left, right) in enumerate(((-48.5, -33), (-25, -7.7), (7.7, 21.88), (34.12, 48.5))):
        m.collider(f"IOPanel{i}", (68, (left+right)/2, 80), (2, right-left, 13.8), "Panel")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Video{i}", (63.7, 0, 80+4.84*sign), (10.9, 15.4, 4.12), "Nickel")
    m.collider("VideoBlade", (63.87, 0, 80), (9, 11.77, 1.15), "Polymer")
    m.collider("PowerJack", (63.81, -29, 80), (10.7, 2, 2), "Nickel")
    m.collider("Board", (51.9, 0, 69), (1.6, 107, 113), "FR4")


def build():
    m = Model("mini_pc", "MiniPC")
    connector_materials(m)
    m.material("Anodized", (.168, .174, .193), .36, .64, 2700, (.37, .28))
    m.material("Panel", (.28, .29, .32), .42, .47, 2700, (.38, .29))
    m.material("Chamfer", (.52, .55, .59), .22, .91, 2700)
    m.material("BlackOxide", (.065, .069, .079), .32, .85, 7900)
    m.material("Rubber", (.011, .012, .016), .72, 0, 1130, (.94, .74), .06)
    m.material("Polymer", (.028, .033, .045), .47, .04, 1050, (.42, .31))
    m.material("Spring", (.53, .55, .6), .26, .93, 7900, (.225, .18), .0, (7500., 1.5))
    m.material("Filter", (.006, .007, .009), .78, .01, 110)
    m.material("Copper", (.59, .25, .13), .4, .91, 8930)
    m.material("PSU", (.018, .022, .027), .58, .07, 790)
    m.material("Lens", (.029, .139, .312), .17, .01, 1200)
    m.material("Ink", (.75, .78, .8), .65, .04, 1150)
    m.finish(["Anodized", "Panel", "Nickel"], tile_mm=87., pattern="brushed", seed=917)
    m.finish(["Polymer", "BluePBT"], tile_mm=32.)
    m.finish(["Filter"], tile_mm=35., pattern="ribbon")
    _chassis(m)
    _interior(m)
    _rear(m)
    _fasteners(m)
    m.detail("LidLip", surround(139.1, 119.1, 7.55, .52, .1).translate((0, 0, 139.59)), "Chamfer")
    m.detail("Boss", ring(9.6, .49, .045).translate((0, 0, 140)), "Chamfer")
    m.detail("TopMark", text_solid("M", 7.5, .045).rotate((0, 0, -90)).translate((0, 0, 140)), "Chamfer")
    m.detail("FrontLegend", place(text_solid("M I C R O", 5.1), (-70, 0, 32), "-x"), "Ink")
    m.detail("FrontRule", place(box(0, 0, .04, 45, .5, .08), (-70, 0, 26), "-x"), "Chamfer")
    m.detail("FilterSupports", union(box(0, s*58.11, z, 94, .22, .55)
                                      for s in (-1, 1) for z in range(24, 52, 3)), "BlackOxide")
    sticker(m, "CaseLabel", (55.5, 0, 140), 45, 15, data_plate("M 140", "DESKTOP"),
            roll=90, depth=.048)
    for number in "123":
        _socket(m, number)
    smooth_turns(m, "Chassis", "PowerRing", "PowerButton", "Barrel", "Bezel", "Fasteners", "Base")
    variants = {}
    for order in permutations("123"):
        variants["ports_" + "".join(order)] = {
            f"Port{digit}": (70, y, 104) for digit, y in zip(order, (-26, 0, 26))}
    m.export([
        "Original 140 x 120 x 140 mm desktop. DeskMini is a volume reference. Rear faces +X.",
        "Three numbered USB-IF Standard-A receptacles. Each has a 12.50 x 5.12 mm opening, 10.30 mm pocket and 1.80 mm tongue.",
        "Aluminium shell, copper spreader, board and other parts use nominal or estimated densities.",
        "Power unit uses an effective bulk density. Fan is stationary. Dry friction and bounce are estimates.",
        "Four compliant retaining leaves per port. Stiffness tuned in a 4 ms simulation. No electrical or fatigue model.",
        "Vent fields, fillets and non-target rear connectors use simplified collision geometry.",
    ], REFERENCES + [
        "https://www.asrock.com/nettop/AMD/DeskMini%20X600%20Series/index.asp",
        "https://gct.co/files/specs/usb1110-spec.pdf#page=3",
        "https://www.matweb.com/search/datasheet.aspx?ckck=1&matguid=b8d536e0b9b54bd7b69e4124d8f1d20a&n=1",
    ], variants, variant_set="wiring")


if __name__ == "__main__":
    build()
