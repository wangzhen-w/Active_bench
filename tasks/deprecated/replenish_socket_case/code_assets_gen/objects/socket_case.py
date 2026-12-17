"""A hinged, labelled socket case and three original deep socket models.

Dimensions in mm. The drive end rests on Z=0 and the hexagonal end faces up.
"""

from math import cos, pi, sin, sqrt

from manifold3d import CrossSection

from .craft import disk, footpads, lathe, rubber, slot_screws, smooth_turns, text_solid, wrap_grain
from .model import Model, box, plate, shaft, union

# HAZET 880LG: length, output OD, drive OD, hex depth, catalogue EAN.
SIZES = {
    10: (54, 14.4, 17, 10, "4000896040698"),
    13: (54, 18.4, 18.5, 12, "4000896040728"),
    17: (60, 23, 18.5, 16, "4000896040780"),
}
INKS = {10: (.03, .39, .60), 13: (.92, .30, .01), 17: (.037, .45, .16)}
MASSES = {
    10: (41, "https://spareto.com/products/hazet-socket/880lg-10"),
    13: (60, "https://shop.wetec.de/en/117817/steckschluessel-einsatz-6kt.-880lg-13-vierkant-hohl-10-mm-3/8-zoll-aussen"),
    17: (90, "https://www.hoffmann-group.com/US/en/hus/p/880LG-17-"),
}
STEEL = "https://einsal.com/en/materials/material-database/material/1.2241"
CASE_MATERIALS = [
    STEEL,
    "https://asm.matweb.com/search/specificmaterial.asp?bassnum=ma6061o",
    "https://rolec.com/fileadmin/products-downloads/technocase/Datenblatt_technoCASE_ABS_Terluran%20GP22_en.pdf",
]
CASE_NOTES = [
    "Original 100 x 194 mm case. Weighted aluminium bottom, ABS insert and lid, steel hinge and rubber feet.",
    "Dry contact, rubber density, restitution and hinge damping are estimates. Paint is a thin bonded layer.",
    "Free-standing. The pin centre at (55, 0, 29) mm is the hinge axis for both parts.",
]


def _sector_contacts(m, shell, name, count, phase):
    """Cut at the vertices of each internal polygon to leave the bore open."""
    for i in range(count):
        angles = (phase + j*2*pi/count for j in (i, i+1))
        points = [(0., 0.)] + [(25*cos(a), 25*sin(a)) for a in angles]
        wedge = CrossSection([points]).extrude(62).translate((0, 0, -1))
        m.convex_collider(f"{name}{i}", shell ^ wedge, "Chrome")


def build_socket(size):
    height, output_od, drive_od, depth, ean = SIZES[size]
    r, base = output_od/2, drive_od/2
    m = Model(f"deep_socket_{size}", f"Socket{size}")
    m.material("Chrome", (.666, .688, .709), .24, .94, 7850, (.36, .25), .08)
    m.material("Stencil", (.008, .011, .014), .53, 0., 1250)
    m.material("Band", INKS[size], .36, 0., 1250)
    m.finish(["Chrome"], tile_mm=23., pattern="brushed")

    # The square and hex end bores are connected by a relief for long studs.
    lower = lathe([(0, 0), (base-.5, 0), (base, .5), (base, 14), (0, 14)])
    lower -= box(0, 0, 7, 9.70, 9.70, 16)
    # Keep the relief within the hex flats and match the nominal mass class.
    core = {10: 5., 13: 6.4, 17: 7.5}[size]
    shoulder = lathe([(core, 14), (base, 14), (r, 20), (core, 20)])
    barrel = lathe([(core, 20), (r, 20), (r, height-depth), (core, height-depth)])
    mouth = lathe([(0, height-depth), (r, height-depth), (r, height-.55),
                   (r-.55, height), (0, height)])
    mouth -= disk(0, 0, height-depth/2, (size+.2)/sqrt(3), depth+2, 6)
    _sector_contacts(m, lower, "Drive", 4, pi/4)
    # Keep the taper separate so the convex contacts do not bridge the step
    # and make a narrow socket artificially wider between the fingers.
    _sector_contacts(m, shoulder, "Shoulder", 16, 0.)
    _sector_contacts(m, barrel, "Barrel", 16, 0.)
    _sector_contacts(m, mouth, "Mouth", 6, 0.)

    # Shallow grip flutes are visual details, omitted from the contact profile.
    flutes = union(disk(base+.10, 0, 8, .23, 5, 10).rotate((0, 0, 7.5*i)) for i in range(48))
    m.part("Socket", (lower-flutes) + shoulder + barrel + mouth, "Chrome")
    m.part("SizeBand", lathe([(r, height-8), (r+.055, height-8), (r+.055, height-4),
                              (r, height-4)]), "Band")
    ink = text_solid(str(size), 6.2, 14).rotate((90, 0, -90)).translate((0, 0, height-16))
    surface = lathe([(r, height-21), (r+.065, height-21), (r+.065, height-11), (r, height-11)])
    m.part("Size", surface ^ ink, "Stencil")
    smooth_turns(m, "Socket", "SizeBand")
    wrap_grain(m, "Socket", r)
    m.export([
        f"Original 3/8 inch drive deep socket. External dimensions and {size} mm hex depth from HAZET 880LG.",
        "Chrome-vanadium steel at 7850 kg/m3. Plating included in the envelope, relief and shoulder estimated.",
        f"Nominal mass class {MASSES[size][0]} g. Actual mass and inertia integrated from the model.",
        "Square and hex bores have small working clearance. Convex sectors leave both openings clear.",
        "Colour coding and size print added. Dry contact and restitution are engineering estimates.",
    ], [f"https://www.hazet.de/en/products/hand-tools/nut-driver/socket/product/ean-{ean}", MASSES[size][1], STEEL])


def _materials(m):
    m.material("Alloy", (.53, .56, .58), .39, .83, 2700, (.44, .33))
    m.material("Steel", (.48, .51, .55), .25, .98, 7850, (.4, .29))
    m.material("Case", (.029, .030, .035), .41, 0, 1040, (.47, .34))
    m.material("Insert", (.133, .136, .139), .52, 0, 1040, (.49, .36))
    m.material("Yellow", (.97, .52, .016), .38, 0, 1040, (.47, .34))
    m.material("White", (.86, .86, .8), .44, 0, 1250)
    rubber(m)
    m.finish(["Case", "Insert", "Yellow"], tile_mm=33.)


def _hinge(m, lid):
    m.frame("Pivot", (55, 0, 29))
    # Alternating knuckles and a through pin. The physical joint replaces
    # internal bearing contacts, keeping the outer barrel available for contact.
    # Allow 50 microns of radial running clearance in the moving knuckles.
    pin = shaft(0, 0, 0, 2.05 if lid else 2, 172).rotate((0, 0, 90)).translate((55, 0, 29))
    if not lid:
        m.part("Axle", pin, "Steel")
    for i, side in enumerate((-1, 1)):
        y = side*(22 if lid else 64)
        barrel = shaft(0, 0, 0, 4.5, 40).rotate((0, 0, 90)).translate((55, y, 29))
        bridge = box(52.5, y, 29+(2.25 if lid else -2.25), 5, 40, 4.5)
        m.part(f"Knuckle{i}", (barrel+bridge)-pin, "Steel")
        m.convex_collider(f"Knuckle{i}", barrel+bridge, "Steel")


def _walls(m, low, high):
    h, z = high-low, (low+high)/2
    shell = plate(0, 0, z, 100, 194, h, 8, .65)-plate(0, 0, z, 94, 188, h+2, 5)
    m.part("Shell", shell, "Case")
    for i, side in enumerate((-1, 1)):
        m.collider(f"Side{i}", (side*48.5, 0, z), (3, 188, h), "Case")
        m.collider(f"End{i}", (0, side*95.5, z), (100, 3, h), "Case")


def _size_mark(m, size, y):
    ink = f"Mark{size}"
    m.material(ink, INKS[size], .38, 0, 1250)
    m.part(f"Legend{size}", plate(-26, y, 25.08, 20, 34, .16, 2), "Case")
    number = text_solid(str(size), 10, .09).rotate((0, 0, -90)).translate((-26, y, 25.16))
    m.part(f"Size{size}", number, "White")
    m.part(f"Key{size}", plate(-13, y, 25.08, 3.5, 29, .16, 1), ink)


def build_case():
    m = Model("socket_case", "Case")
    _materials(m)
    footpads(m, 36, 79)
    floor = plate(0, 0, 5, 100, 194, 6, 8, .65)
    liner = plate(0, 0, 9, 94, 188, 2, 5)
    m.part("Bottom", floor, "Alloy")
    m.convex_collider("Bottom", floor, "Alloy")
    m.part("Liner", liner, "Rubber")
    m.convex_collider("Liner", liner, "Rubber")
    _walls(m, 8, 29)
    _hinge(m, False)

    insert = plate(0, 0, 17.5, 94, 188, 15, 5, .5)
    for size, y in zip(SIZES, (58, 0, -58)):
        insert -= plate(5, y, 17.5, 26, 26, 17, 2)
        _size_mark(m, size, y)
        m.frame(f"Well{size}", (5, y, 10))
    m.part("Tray", insert, "Insert")
    smooth_turns(m, "Tray", "Bottom", "Shell", "Knuckle0", "Knuckle1")
    # Preserve three independent through pockets. The receiver is the liner.
    m.collider("Front", (-27.5, 0, 17.5), (39, 188, 15), "Insert")
    m.collider("Rear", (32.5, 0, 17.5), (29, 188, 15), "Insert")
    for i, (y, d) in enumerate(((-82.5, 23), (-29, 32), (29, 32), (82.5, 23))):
        m.collider(f"Web{i}", (5, y, 17.5), (26, d, 15), "Insert")
    m.export(CASE_NOTES + [
        "Three 26 mm square, 15 mm deep wells at 58 mm pitch. 2 mm liner modelled with rigid contacts.",
        "Contact surfaces omit printing and small edge radii. Open when assembled without the separate lid.",
    ], CASE_MATERIALS)


def build_lid():
    m = Model("socket_case_lid", "Lid")
    _materials(m)
    _walls(m, 29, 76)
    _hinge(m, True)
    cap = plate(0, 0, 77.5, 100, 194, 3, 8, .75)
    holes, screws = slot_screws([(x, y, 79) for x in (-44, 44) for y in (-90, 90)])
    m.part("Top", cap-holes, "Case")
    m.part("Screws", screws, "Steel")
    m.convex_collider("Top", cap, "Case")
    for i, x in enumerate((-37, 37)):
        rib = plate(x, 0, 80.5, 6, 164, 3, 2.5, .6)
        m.part(f"Rib{i}", rib, "Insert")
        m.convex_collider(f"Rib{i}", rib, "Insert")
    badge = plate(0, 0, 79.25, 44, 112, .5, 5)
    m.part("Badge", badge, "Yellow")
    m.part("Series", text_solid("METRIC", 12, .08).rotate((0, 0, -90)).translate((8, 0, 79.5)), "Case")
    m.part("Sizes", text_solid("10   13   17", 7, .08).rotate((0, 0, -90)).translate((-9, 0, 79.5)), "Case")
    # The projecting tab is accessible from below and from both Y sides.
    grip = plate(-66, 0, 59, 32, 34, 30, 4, 1)
    m.part("Tab", grip, "Yellow")
    m.convex_collider("Tab", grip, "Yellow")
    ridges = union(plate(x, 0, 74.35, 2, 24, .7, .8) for x in (-76, -71, -66, -61, -56))
    m.part("Ridges", ridges, "Case")
    smooth_turns(m, "Rib0", "Rib1", "Tab", "Knuckle0", "Knuckle1", "Shell", "Top", "Screws")
    m.export(CASE_NOTES + [
        "Passive lid. 76 mm clear ceiling above the case origin, 6 mm above the tallest seated socket.",
        "Opening stop at 102 degrees. The weight of the lid holds it open past centre.",
    ], CASE_MATERIALS)


def build():
    for width in SIZES:
        build_socket(width)
    build_case()
    build_lid()


if __name__ == "__main__":
    build()
