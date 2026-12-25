"""An open record-shop browser with independently moving jewel cases."""

import numpy as np

from .craft import ABS, BEECH, ESTIMATES, disk, rgb, smooth_turns, text_solid
from .model import CrossSection, Manifold, Model, box, face, plate

# Original typographic sleeves. The liner edge and back of every case are the
# same colour so that neither the count nor the position is encoded on top.
SLEEVES = {
    "ALBA": ("F3C684", "AF543A"),
    "ARLO": ("B55439", "29394A"),
    "BEX": ("2B6269", "D4AC51"),
    "COAST": ("DBD2B7", "42717C"),
    "DOVE": ("936170", "343450"),
    "ECHO": ("ABD5C9", "316058"),
    "FERN": ("4C724D", "274D46"),
    "JUN": ("ED9950", "89383A"),
    "KITE": ("D5BA7B", "2C364F"),
    "MIRA": ("16496C", "EB7750"),
    "NORTH": ("F0CEDB", "89404C"),
    "PIER": ("536491", "C37963"),
    "REEF": ("B75E52", "354A5F"),
    "SAWA": ("EFE8BB", "38616B"),
    "TIDE": ("366783", "2C4555"),
    "VALE": ("A85638", "612D32"),
}


def lettering(word, height, x, y, z, width=111.0, depth=0.048):
    body = text_solid(word, height, depth)
    bounds = body.bounding_box()
    return body.scale((min(1.0, width / (bounds[3] - bounds[0])), 1.0, 1.0)).translate((x, y, z))


def cover(m, index, artist):
    dark = float(np.dot(rgb(SLEEVES[artist][0]), [0.2126, 0.7152, 0.0722])) < 0.34
    ink = "Cream" if dark else "Black"

    def front(name, body, material):
        m.detail(name, body.rotate((90, 0, -90)), material, angle=0)

    front("Booklet", plate(6.0, -18.0, 5.106, 123.7, 85.7, 0.022, 0.75), "Paper" + artist)
    front("Artist", lettering(artist, 18.0, 6.0, 12.3, 5.125), ink)
    # Geometric artwork printed below the title band. No photographs or third-party covers.
    cx = -19.0 if index % 2 else 26.0
    front("Sun", disk(cx, -16.0, 5.144, 16.0, 0.046, 64), ink)
    low = "Landscape" + artist
    edge = [(-55.0, -60.6), (67.1, -60.6), (67.1, -12.0)]
    if index % 3 == 0:
        edge.extend(
            [(51.0, 2.0), (24.0, -18.0), (-2.0, -1.0), (-22.0, -15.0), (-40.0, -7.0), (-55.0, -16.0)]
        )
    elif index % 3 == 1:
        edge.extend(
            [(x, -12.0 + 7.0 * np.sin(0.07 * x + 0.6 * index)) for x in np.linspace(67.0, -55.0, 84)]
        )
    else:
        for j in range(9):
            x = 67.0 - j * 13.55
            h = -4.0 - (index * 8 + j * 17) % 19
            edge.extend([(x, h), (x - 13.5, h)])
        edge.append((-55.0, -18.0))
    landscape = CrossSection([edge]).extrude(0.041).translate((0.0, 0.0, 5.16))
    front("Artwork", landscape, low)
    front(
        "Edition",
        lettering("S T E R E O    •    V O L    %02d" % (index + 1), 3.1, 6.0, -46.0, 5.214, width=91.0),
        "Cream",
    )
    for side, s in enumerate((-1.0, 1.0)):
        spine = (
            lettering(artist, 4.6, 0.0, 0.0, 70.83, width=56.0)
            .rotate((0.0, 0.0, -90.0))
            .rotate((90.0, 0.0, 180.0 if s == 1 else 0.0))
        )
        m.detail("Spine" + str(side), spine, "Cream", angle=0)


def jewel_case():
    m = Model("jewel_case", "JewelCase")
    m.material("Shell", rgb("27272A"), 0.3, 0.04, 531.0, (0.31, 0.22), bounce=0.023)
    m.finish(["Shell"], tile_mm=60.0)
    for name, tint, roughness in [
        ("Cream", "F8F3DF", 0.42),
        ("Black", "181927", 0.42),
        ("Acrylic", "878E91", 0.19),
        ("Plastic", "151719", 0.42),
        ("Track", "7C8284", 0.35),
    ]:
        m.coating(name, rgb(tint), roughness)
    for key, (a, b) in SLEEVES.items():
        m.coating("Paper" + key, rgb(a), 0.32)
        m.coating("Landscape" + key, rgb(b), 0.32)
    m.part("Case", face(0.12, 0.0, 0.0, 10.16, 141.7, 124.9, 1.38, 0.43), "Shell")
    m.collider("Shell", (0.0, 0.0, 0.0), (10.4, 141.8, 125.0), "Shell")
    m.detail("Bezel", face(-4.997, -5.85, 0.0, 0.115, 129.0, 124.0, 1.15, 0.04), "Acrylic")
    m.detail("Hinge", face(-5.04, 63.05, 0.0, 0.29, 13.7, 122.0, 0.9, 0.06), "Plastic")
    ribs = [box(-5.20, 58.0 + 1.23 * k, 0.0, 0.088, 0.53, 117.0) for k in range(9)]
    m.detail("Flutes", Manifold.compose(ribs), "Shell")
    for j, s in enumerate((-1.0, 1.0)):
        m.detail("Edge" + str(j), box(-1.3, -5.25, 62.37 * s, 6.45, 125.0, 0.18), "Acrylic")
        m.detail("Release" + str(j), box(-0.78, -5.25, 62.466 * s, 5.55, 106.0, 0.06), "Shell")
        clips = [box(-1.27, k, 62.48 * s, 6.3, 3.55, 0.05) for k in (-50.0, -21.0, 20.0, 48.0)]
        m.detail("Tabs" + str(j), Manifold.compose(clips), "Acrylic")
    # The generic rear panel has a tray rosette and the same pattern for every issue.
    m.detail("Insert", face(5.208, 0.0, 0.0, 0.056, 137.0, 121.0, 1.15), "Plastic")
    hub = disk(0.0, 0.0, 5.28, 8.0, 0.09) - disk(0.0, 0.0, 5.28, 6.9, 0.2)
    m.detail("Hub", hub.rotate((0.0, 90.0, 0.0)), "Track")
    tracks = [
        box(5.257, -28.0 + (j % 3) * 2.0, 43.0 - j * 4.2, 0.045, 56.0 + (j % 3) * 4.0, 0.78)
        for j in range(6)
    ]
    m.detail("TrackList", Manifold.compose(tracks), "Track")
    m.frame("Top", (0.0, 0.0, 62.5))
    # The top few centimetres are visible even within a closed row. Keep the
    # series masthead identical there. Only the lower panel identifies the album.
    band = plate(6.0, 0.0, 5.05, 123.7, 121.7, 0.09, 0.75)
    m.detail("Jacket", band.rotate((90, 0, -90)), "Cream", angle=0)
    name = lettering("L I V E    /    R O O M", 6.7, 6.0, 41.0, 5.102, width=87.0)
    m.detail("Series", name.rotate((90, 0, -90)), "Black", angle=0)
    keyline = box(6.0, 32.0, 5.114, 93.0, 0.8, 0.031)
    m.detail("Keyline", keyline.rotate((90, 0, -90)), "Black", angle=0)
    variants = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("sleeve")
    for i, artist in enumerate(SLEEVES):
        variants.AddVariant(artist)
        variants.SetVariantSelection(artist)
        with variants.GetVariantEditContext():
            cover(m, i, artist)
    variants.SetVariantSelection("ALBA")
    m.export(
        [
            ESTIMATES,
            "142 x 125 x 10.4 mm closed CD case. Shell, disc and booklet are one rigid body.",
            "Effective density for a hollow loaded case. Edge tabs and booklet print are surface relief.",
            "The printed insert is shown through an implicit clear lid with a visible reflective rim.",
        ],
        [ABS],
    )


def bin_box():
    m = Model("cd_browser", "Browser")
    m.material("Timber", rgb("A46E41"), 0.51, 0.0, 693.0, (0.52, 0.39), bounce=0.02)
    m.material("Cork", rgb("514437"), 0.86, 0.0, 458.0, (0.89, 0.73), bounce=0.02)
    m.material("Feet", rgb("252326"), 0.72, 0.0, 1070.0, (0.9, 0.72), bounce=0.03)
    m.coating("Brass", rgb("B79656"), 0.38, 0.67)
    m.coating("Black", rgb("332014"), 0.58)
    m.finish(["Timber"], tile_mm=202.0, pattern="wood")
    m.finish(["Cork", "Feet"], tile_mm=43.0, pattern="paper")
    for i, x in enumerate((-115.0, 115.0)):
        for j, y in enumerate((-61.0, 61.0)):
            label = "Foot" + str(2 * i + j)
            m.part(label, disk(x, y, 1.0, 8.4, 2.0), "Feet")
            m.convex_collider(label, disk(x, y, 1.0, 8.4, 2.0, 24), "Feet")
    for name, origin, size, finish, r in (
        ("Bottom", (0, 0, 5.5), (274.0, 164.0, 7.0), "Timber", 3.0),
        ("Lining", (0, 0, 10.0), (255.7, 145.8, 2.0), "Cork", 1.6),
        ("Front", (-132.5, 0, 43.0), (9.0, 164.0, 68.0), "Timber", 2.0),
        ("Back", (132.5, 0, 53.0), (9.0, 164.0, 88.0), "Timber", 2.0),
        ("Left", (0, 77.5, 58.0), (256.0, 9.0, 98.0), "Timber", 2.0),
        ("Right", (0, -77.5, 58.0), (256.0, 9.0, 98.0), "Timber", 2.0),
    ):
        m.part(name, plate(*origin, *size, r, 0.64), finish)
        m.collider(name, origin, size, finish)
    # A shallow, comb-like wooden insert. The boxes can rock to either side
    # or be lifted straight out. There are no constraints between them.
    for j in range(11):
        x = 18.0 * (j - 5)
        for s in (-1, 1):
            key = "Ridge" + str(j) + ("L" if s > 0 else "R")
            xyz = (x, s * 45.0, 15.75)
            dimensions = (4.4, 47.0, 9.5)
            m.part(key, plate(*xyz, *dimensions, 0.56, 0.3), "Timber")
            m.collider(key, xyz, dimensions, "Timber")
    m.detail("Badge", face(-137.36, 0.0, 44.0, 0.74, 66.0, 24.0, 2.0, 0.12), "Brass")
    m.detail(
        "Letters",
        text_solid("A   -   Z", 10.0, 0.07).rotate((90, 0, -90)).translate((-137.75, 0.0, 44.0)),
        "Black",
        angle=0,
    )
    for i, y in enumerate((-76.0, 76.0, -28.0, 28.0)):
        for j, z in enumerate((22.0, 63.0) if i < 2 else (44.0,)):
            name = str(i) + str(j)
            x = -137.0 if i < 2 else -137.74
            fastener = disk(0.0, 0.0, 0.0, 2.35, 0.65, 24).rotate((0, 90, 0))
            m.detail("Screw" + name, fastener.translate((x - 0.3, y, z)), "Brass")
            slot = box(0.0, 0.0, 0.0, 0.068, 3.16, 0.57).rotate((31.0 * i + 15.0 * j, 0.0, 0.0))
            m.detail("Slot" + name, slot.translate((x - 0.64, y, z)), "Black")
    smooth_turns(m, "Front", "Back", "Left", "Right", "Bottom")
    m.export(
        [
            ESTIMATES,
            "Record shop flip file. Unattached cases sit in 13.6 mm grooves between wood ribs with 18 mm pitch.",
            "The cork insert and rubber feet use dry friction. All cases remain free to move.",
        ],
        [BEECH],
    )


def build():
    bin_box()
    jewel_case()


if __name__ == "__main__":
    build()
