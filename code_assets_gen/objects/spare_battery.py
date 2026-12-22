"""Three-bay camera charger, identical removable packs and an open foam-lined case."""

from .craft import (ABS, ALUMINIUM, ESTIMATES, disk, footpads, inlay, ink, metal,
                    print_variants, rubber, slot_screws, smooth_turns, text_solid)
from .model import Model, box, face, plate, union
from .trim import data_plate, place, sticker, surround

PACK = ("https://electronics.sony.com/imaging/imaging-accessories/"
        "interchangeable-lens-camera-accessories/p/npfz100")
BAYS = {"Left": 64, "Middle": 0, "Right": -64}
PADS = (-10.5, -3.5, 3.5, 10.5)


def lettering(text, height, x, y, z):
    # +X is up on the label when approached from the operator side of the bench.
    return text_solid(text, height).rotate((0, 0, -90)).translate((x, y, z))


def polarity(m, x, z):
    """The same terminal index appears on the pack and on the lip of the foam pocket."""
    strip = plate(x, 0, z+.075, 9, 32, .15, 1.4)
    plus = box(x, 11, z, 1.5, 6, 1) + box(x, 11, z, 6, 1.5, 1)
    minus = box(x, -11, z, 1.5, 6, 1)
    marks = [box(x, y, z, 4, 1.65, 1) for y in (-4, 0, 4)]
    inlay(m, "TerminalIndex", strip, "Yellow", "Polarity", union([plus, minus, *marks]), "Carbon")


def exterior(m):
    ink(m)
    m.material("Yellow", (.985, .58, .014), .4, .0, 1200)
    m.material("Charcoal", (.049, .055, .063), .45, 0., 1040, (.49, .36))


def pack():
    m = Model("spare_battery", "Pack")
    exterior(m)
    m.material("Sole", (.022, .023, .026), .49, .0, 1040, (.49, .36))
    m.material("CellStack", (.32, .34, .36), .36, .7, 2240)
    m.material("GoldPlate", (.91, .61, .195), .28, .92, 8800)
    m.finish(["Charcoal", "Sole"], tile_mm=27.)
    m.finish(["GoldPlate"], tile_mm=24., pattern="brushed")
    # Recessed seam and moulded ribs. The charge pads are flush on the underside.
    blank = plate(0, 0, 11.5, 52, 38, 23, 3.1, .65)
    cells = plate(0, 0, 11.5, 47.4, 34, 18.6, 2.4, .5)
    contacts = union(plate(20, y, .25, 5.6, 3.1, .5, .5) for y in PADS)
    seam = plate(0, 0, 5, 54, 40, .45, 4) - plate(0, 0, 5, 51.3, 37.3, 1, 2.75)
    ribs = union(plate(x, 0, 14, .86, 38.3, 11, .36) -
                 box(x, 0, 14, 2, 37.5, 12) for x in (-17, -14, -11, 11, 14, 17))
    lower, upper = (blank - cells - seam - ribs - contacts).split(box(0, 0, 2, 56, 42, 6))
    m.part("Top", upper, "Charcoal")
    m.part("Bottom", lower, "Sole")
    m.part("CellBlock", cells, "CellStack")
    m.part("Terminals", contacts, "GoldPlate")
    # The underside bears on the charger and the lining. Keep its flat
    # contact region within the bevel, flush with the terminal pads.
    m.convex_collider("Pack", plate(0, 0, 11.85, 52, 38, 22.3, 3.1), "Charcoal")
    m.collider("Foot", (0, 0, .35), (49, 35, .7), "Sole", contact_offset_mm=.16)
    polarity(m, 19, 23)
    # A printed camera silhouette and an electrical rating are common to all three packs.
    icon = plate(5, 0, 23.03, 9, 15, .06, 1.5) + plate(9.5, 0, 23.03, 4, 7, .06, 1)
    ring = disk(5, 0, 23.03, 3.6, .25) - disk(5, 0, 23.03, 2.35, .5)
    m.part("Camera", icon - ring, "Ivory")
    m.part("Voltage", lettering("7.2 V", 5.8, -6, 0, 23), "Ivory")
    m.part("Capacity", lettering("16.4 Wh", 3.1, -13, 0, 23), "Ivory")
    # All packs are produced from this one mould and use the very same artwork.
    sticker(m, "CellType", (-26, 0, 13.9), 29., 9.6, data_plate("PL–16", "LI-ION • RECHARGEABLE",
            dark=True, accent="#d49536"), side="-x")
    m.detail("LabelEdge", surround(36.2, 33, 2., .56).translate((-5.25, 0, 23)), "Sole")
    m.detail("Type", lettering("Li-ion", 2.45, -19, 0, 23), "Ivory")
    m.detail("Register", union(box(-19, y, 23.05, .35, 6, .1) for y in (-10, 10)), "Ivory")
    smooth_turns(m, "Top", "Bottom", "Terminals")
    m.export([ESTIMATES,
              "Original 52 x 38 x 23 mm design. Envelope and mass target follow the NP-FZ100 class.",
              "Cell block uses an estimated effective bulk density including packaging and circuitry.",
              "A flat contact patch spans the underside pads. The upper hull spans ribs, seam and print."],
             [PACK, ABS])


def gauge(x, y, bars):
    # Raised case with a terminal nub and four equal spaces on the monochrome display.
    border = plate(x, y, 74.87, 20, 32, .55, 2.9) - plate(x, y, 74.87, 16, 28, .8, 1.15)
    terminal = box(x, y-17, 74.87, 8, 2.8, .55)
    segments = [plate(x, y+9.6-i*6.4, 74.87, 12.3, 4.55, .55, .65) for i in range(bars)]
    return union([border, terminal, *segments])


def display(m):
    # The three icons are embedded in one plane. Only the segment pigment changes.
    m.material("Window", (.013, .019, .029), .10, 0., 1190, (.41, .29))
    m.material("Segments", (.69, .79, .67), .10, 0., 1190)
    m.gloss(["Window", "Segments"], roughness=.06)
    housing = plate(43, 0, 47.5, 56, 206, 51, 8, 1.3)
    hollow = plate(43, 0, 46, 50, 200, 48, 5)
    m.part("Hood", housing - hollow, "Charcoal")
    m.convex_collider("Hood", housing, "Charcoal")
    lens = plate(43, 0, 73.88, 41, 184, 1.76, 5.6, .4)
    m.part("WindowEdge", lens, "Window")
    m.convex_collider("Window", plate(43, 0, 74, 41, 184, 2, 5.6, .4), "Window")
    # Flush inlays have identical density, surface normal, specular lobe and collision envelope.
    faceplate = plate(43, 0, 74.88, 40, 183, .24, 5.1)
    marks = {selected: union(gauge(43, y, 4 if name == selected else 2)
                             for name, y in BAYS.items()) for selected in BAYS}
    print_variants(m, "Charge", faceplate, marks, "Window", "Segments")
    m.frame("Readout", (43, 0, 75))
    m.part("Legend", lettering("CHARGE", 3.6, 67, 0, 73), "Ivory")
    m.detail("GlassGasket", surround(44.6, 187.6, 7.4, 2.1, .83).translate((43, 0, 73)), "Socket")
    m.detail("Reveal", surround(44.1, 187.1, 7.15, .68, .21).translate((43, 0, 73.83)), "Aluminium")
    m.detail("DisplaySeam", surround(56.12, 206.12, 8.06, .57, .78).translate((43, 0, 65)), "Carbon")
    # Keep the ventilation pattern and all chassis marks independent of charge.
    slots = union(place(plate(0, 0, .07, 2.55, 13, .14, 1.24), (15, y+4.79*i, 55.45), "-x")
                  for y in BAYS.values() for i in range(-4, 5))
    m.detail("Vents", slots, "Carbon")
    m.detail("VentReturn", slots.translate((56.14, 0, -19)), "Carbon")
    m.detail("Intake", union(place(plate(0, 0, .10, 26, 1.88, .20, .9), (43, sy*103, z), side)
                             for sy, side in ((-1, "-y"), (1, "y")) for z in range(34, 53, 4)), "Carbon")
    sticker(m, "Nameplate", (71, 0, 54), 34.4, 11.4, data_plate("TRI–7", "CHARGING STATION",
            dark=True, accent="#cb9b34"), side="x")
    m.detail("PowerLegend", place(text_solid("IN", 3.6), (73, -13, 13), "x"), "Carbon")


def charger():
    m = Model("battery_charger", "Charger")
    rubber(m)
    metal(m)
    ink(m)
    m.material("Charcoal", (.048, .055, .069), .45, .0, 1040, (.49, .36))
    m.material("Porcelain", (.73, .694, .63), .4, .0, 1040, (.47, .32))
    m.material("Socket", (.018, .021, .024), .49, .0, 1040, (.5, .36))
    m.material("GoldPlate", (.91, .61, .195), .28, .92, 8800)
    m.finish(["Porcelain", "Charcoal", "Socket"], tile_mm=49.)
    m.finish(["Aluminium", "Steel", "GoldPlate"], tile_mm=78, pattern="brushed")
    footpads(m, 58, 91, (19, 17, 2))
    base = plate(0, 0, 12, 146, 214, 20, 11, 1)
    recess = plate(0, 0, 12, 141, 209, 15, 8.5)
    m.part("HeatSink", plate(0, 0, 5.25, 135, 200, 1.5, 6), "Aluminium")
    seam = plate(0, 0, 6.6, 148, 216, .6, 12) - plate(0, 0, 6.6, 145, 213, 2, 10.5)
    screws, heads = slot_screws([(-62, y, 22) for y in (-97, 97)] +
                                 [(3, y, 22) for y in (-97, 97)])
    pins = union(disk(-9, y+dy, 21.35, .95, 1.3, 20) for y in BAYS.values() for dy in PADS)
    # A recessed USB power inlet on the outward-facing side of the base.
    inlet = face(71, 0, 13, 5.4, 12, 5, 2.3)
    rim = face(70, 0, 13, 4.9, 11.5, 5, 2.1) - face(70, 0, 13, 3.7, 10.3, 7, 1.65)
    m.part("PowerInlet", rim, "Steel")
    m.part("Tongue", face(70, 0, 13, 1.2, 8.6, 4, .55), "Socket")
    m.part("Fasteners", heads, "Steel")
    m.part("Contacts", pins, "GoldPlate")
    shell = base - recess - seam - screws - pins - inlet
    bottom, cover = shell.split(box(0, 0, 3, 150, 216, 7.2))
    m.part("Skirt", bottom, "Charcoal")
    m.part("Deck", cover, "Porcelain")
    m.convex_collider("Base", plate(0, 0, 12, 146, 214, 20, 11), "Porcelain")
    for i, (key, y) in enumerate(BAYS.items()):
        x = -29
        lip = plate(x, y, 24.25, 62, 48, 4.5, 5, .45) - plate(x, y, 24.25, 55, 41, 6, 3.5)
        m.part(key+"Lip", lip, "Socket")
        m.detail(key+"SeatTrim", surround(59.8, 45.8, 4., .76).translate((x, y, 26.5)), "Charcoal")
        m.detail(key+"Guide", union(box(-8.87, y+dy, 26.55, 8.5, .42, .1)
                                    for dy in (-22.27, 22.27)), "Ivory")
        for sign, suffix in ((-1, "A"), (1, "B")):
            m.collider(key+"End"+suffix, (x+sign*29.25, y, 24.25), (3.5, 41, 4.5), "Socket")
            m.collider(key+"Wall"+suffix, (x, y+sign*22.25, 24.25), (58, 3.5, 4.5), "Socket")
        m.frame(key+"Seat", (x, y, 22))
        m.part(key+"Number", lettering(str(i+1), 6, -66, y, 22), "Carbon")
    display(m)
    m.detail("BayDividers", union(box(-27, y, 22.05, 70, .42, .1) for y in (-32, 32)), "Charcoal")
    m.detail("HoodCollar", surround(59., 209., 9.49, 1.8, 1.19).translate((43, 0, 22)), "Socket")
    smooth_turns(m, "Deck", "Skirt", "Hood", "WindowEdge", "Fasteners", *[k+"Lip" for k in BAYS])
    m.export([ESTIMATES,
              "Three open 55 x 41 mm bays. Pads and spring contacts are flush at seating height.",
              "The raised display uses optically bonded clearcoat over a static charge indication. "
              "No charging circuit, current, emission or change of status during a transfer.",
              "Deck bevel, screw recesses and power inlet are included in the outer contact envelope."],
             [ABS, ALUMINIUM])


def travel_case():
    m = Model("battery_case", "TravelCase")
    exterior(m)
    rubber(m)
    m.material("Russet", (.55, .111, .037), .44, .01, 1040, (.49, .36))
    m.material("Liner", (.33, .307, .27), .83, 0., 105, (.72, .54), .035)
    m.material("Padding", (.10, .098, .095), .83, 0., 105, (.72, .54), .035)
    m.finish(["Russet", "Charcoal"], tile_mm=42.)
    m.finish(["Padding", "Liner"], tile_mm=24., pattern="felt")
    footpads(m, 36, 28, (14, 13, 2))
    body = plate(0, 0, 10.5, 96, 78, 17, 9, .8)
    cavity = plate(0, 0, 14, 90, 72, 14, 6)
    seal = plate(0, 0, 15.8, 98, 80, 1.15, 10) - plate(0, 0, 15.8, 94, 76, 2, 8)
    inlay(m, "Shell", body - cavity, "Russet", "Gasket", seal, "Charcoal")
    m.coating("ClaspSteel", (.54, .55, .56), .34, .92)
    m.finish(["ClaspSteel"], tile_mm=31., pattern="brushed")
    m.detail("SealingRidge", surround(93.5, 75.5, 7.75, 1.02, .38).translate((0, 0, 19)), "Rubber")
    # Small hinge leaves and locking catches remain outside the finger cut-outs.
    for i, y in enumerate((-20, 20)):
        m.detail(f"Hinge{i}", place(plate(0, 0, .52, 14, 11, 1.04, 1.39, .3), (48, y, 12), "x"),
                 "Charcoal")
        m.detail(f"Pivot{i}", disk(0, 0, 0, 1.44, 15.61, 22).rotate((90, 0, 0)).translate((48.93, y, 17.2)),
                 "ClaspSteel")
        m.detail(f"Catch{i}", place(plate(0, 0, .72, 16, 11.44, 1.44, 1.42, .38), (-48, y, 11.7), "-x"),
                 "Charcoal")
        m.detail(f"Spring{i}", place(surround(12, 7.9, 1.5, 1.28, .47), (-49.44, y, 11.7), "-x"),
                 "ClaspSteel")
    m.convex_collider("Base", body ^ box(0, 0, 4, 100, 82, 6), "Russet")
    for sign, key in ((1, "A"), (-1, "B")):
        m.convex_collider("Edge"+key, body ^ box(sign*46.5, 0, 13, 3, 72, 12), "Russet")
        m.convex_collider("Rim"+key, body ^ box(0, sign*37.5, 13, 96, 3, 12), "Russet")

    base = plate(0, 0, 8.5, 90, 72, 3, 6)
    m.part("Lining", base, "Liner")
    # The rounded perimeter sits inside the case walls. Keep the exposed
    # pocket floor planar when the pack settles and the jaws open.
    m.collider("Lining", (0, 0, 8.5), (90, 72, 3), "Liner")
    # Opposite 32 mm finger cut-outs admit a gripper to the side walls of the battery.
    insert = plate(0, 0, 14, 90, 72, 8, 6)
    opening = box(0, 0, 14, 60, 46, 12) + box(0, 0, 14, 32, 74, 12)
    m.part("Insert", insert - opening, "Padding")
    for sign, key in ((1, "A"), (-1, "B")):
        m.convex_collider("Stop"+key, insert ^ box(37.5*sign, 0, 14, 15, 72, 8), "Padding")
        for side, suffix in ((1, "A"), (-1, "B")):
            m.collider("Shoulder"+key+suffix, (23*sign, 29.5*side, 14), (14, 13, 8), "Padding")
    polarity(m, 37, 18)
    m.part("Label", lettering("SPARE", 5.4, -37, 0, 18), "Ivory")
    m.frame("Seat", (0, 0, 10))
    smooth_turns(m, "Shell", "Gasket", "Lining", "Insert")
    m.export([ESTIMATES,
              "Open hard case. Rigid friction surfaces represent the foam seat and retaining shoulders.",
              "Pocket is 60 x 46 x 8 mm. The yellow polarity strip indexes the positive-X end."],
             [ABS])


def build():
    pack()
    charger()
    travel_case()


if __name__ == "__main__":
    build()
