"""A flip file, removable compact discs and a tray-loading music player."""

import numpy as np

from .craft import ABS, BEECH, ESTIMATES, annular_contacts, disk, rgb, smooth_turns, text_solid
from .model import CrossSection, Manifold, Model, box, face, plate, shaft

# Original typographic sleeves. The liner edge and back of every sleeve are the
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


def sleeve():
    """A slip-in filing wallet. The thumb cut passes through both faces."""
    m = Model("cd_sleeve", "Sleeve")
    m.material("Shell", rgb("27272A"), 0.43, 0.04, 522.0, (0.31, 0.22), bounce=0.023)
    m.finish(["Shell"], tile_mm=60.0)
    m.coating("Cream", rgb("F8F3DF"), 0.42)
    m.coating("Black", rgb("181927"), 0.42)
    for key, (a, b) in SLEEVES.items():
        m.coating("Paper" + key, rgb(a), 0.32)
        m.coating("Landscape" + key, rgb(b), 0.32)
    cut = face(0.0, 0.0, 57.5, 12.0, 48.0, 42.0, 5.0)
    for tag, sign in (("Back", 1), ("Front", -1)):
        # Each inner face is 1.4 mm from the midplane. The outer paper
        # and raised print account for the last 0.1 mm on the front.
        depth = 3.8 if sign == 1 else 3.7
        x = sign * (1.4 + depth / 2)
        panel = face(x, 0.0, 0.0, depth, 141.8, 125.0, 1.55, 0.25) - cut
        m.part(tag, panel, "Shell")
        m.collider(tag, (sign * 3.3, 0, -13.0), (3.8, 141.8, 99.0), "Shell")
        for side, y in (("Left", 47.45), ("Right", -47.45)):
            m.collider(tag + side, (sign * 3.3, y, 49.5), (3.8, 46.9, 26.0), "Shell")
    for name, xyz, size in (
        ("Bottom", (0, 0, -61.25), (2.8, 141.8, 2.5)),
        ("Left", (0, 65.75, 1.25), (2.8, 10.3, 122.5)),
        ("Right", (0, -65.75, 1.25), (2.8, 10.3, 122.5)),
    ):
        m.part(name, box(*xyz, *size), "Shell")
        m.collider(name, xyz, size, "Shell")
    # Identical upper borders and disc edges in a closed row.
    m.detail("Jacket", face(-5.054, -5.85, 0, 0.095, 129, 122, 1.3) - cut, "Cream")
    ribs = [box(-5.14, 58.0 + 1.23 * k, 0.0, 0.088, 0.53, 117.0) for k in range(9)]
    m.detail("Flutes", Manifold.compose(ribs), "Shell")
    for tag, text, u in (("Studio", "L I V E", -39.8), ("Series", "R O O M", 46.0)):
        name = lettering(text, 5.9, u, 48, 5.13, width=27)
        m.detail(tag, name.rotate((90, 0, -90)), "Black", angle=0)
    rule = box(6.0, 30.5, 5.12, 112.0, 0.8, 0.036)
    m.detail("Keyline", rule.rotate((90, 0, -90)), "Black", angle=0)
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
            "Original rigid flip-file sleeve with a flocked pocket. Effective density includes the hollow walls.",
            "2.8 mm slot, 121.2 mm internal width. The cutout corners and thin cover print use square contact edges.",
            "The sleeve is open on top. The disc is an independent body supported by the bottom seam.",
        ],
        [ABS, "https://www.printfile.com/product/cd-flipbox/"],
    )


def compact_disc():
    """The label normal is +X in the file and points up on the player."""
    m = Model("compact_disc", "Disc")
    m.material("Disc", rgb("D7DADD"), 0.16, 0.81, 1200.0, (0.34, 0.24), bounce=0.028)
    m.coating("Rim", rgb("A4A9AB"), 0.31, 0.46)
    m.coating("Print", rgb("F5F3E7"), 0.37)
    m.coating("Ink", rgb("252739"), 0.42)
    m.finish(["Print"], tile_mm=82.0, pattern="paper")
    for artist, (a, b) in SLEEVES.items():
        m.coating("Paper" + artist, rgb(a), 0.34)
        m.coating("Landscape" + artist, rgb(b), 0.36)

    def band(x, r1, r2, depth=0.014):
        annulus = disk(0, 0, x, r2, depth, 120) - disk(0, 0, x, r1, depth * 2, 120)
        return annulus.rotate((0, 90, 0))

    m.part("Substrate", band(0, 7.5, 60, 1.2), "Disc")
    annular_contacts(m, "Rim", 7.5, 60, -0.6, 0.6, "Disc", n=32, angles=(0, 90, 0))
    for side, s in (("Label", 1), ("Data", -1)):
        m.detail(side + "Hub", band(s * 0.606, 7.53, 16.3), "Rim")
        m.detail(side + "Edge", band(s * 0.606, 58.4, 59.82), "Rim")
    m.detail("White", band(0.606, 17.3, 57.6), "Print")
    m.detail("Track", band(-0.606, 22.8, 24.1), "Rim")
    m.detail("Keyline", band(0.62, 54.0, 54.5), "Ink")
    labels = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("label")
    for artist, (ink, _) in SLEEVES.items():
        labels.AddVariant(artist)
        labels.SetVariantSelection(artist)
        with labels.GetVariantEditContext():
            m.detail("Inner", band(0.622, 17.6, 35.4), "Paper" + artist)
            m.detail("Stripe", band(0.622, 35.8, 37.8), "Landscape" + artist)
            dark = float(np.dot(rgb(ink), [0.2126, 0.7152, 0.0722])) < 0.34
            text = lettering(artist, 8.3, 0, 24.4, 0.645, width=39, depth=0.022)
            m.detail("Artist", text.rotate((0, 0, -90)).rotate((0, 90, 0)), "Print" if dark else "Ink", angle=0)
    labels.SetVariantSelection("ALBA")
    m.export(
        [
            ESTIMATES,
            "120 mm compact disc with a 15 mm through bore. 1.2 mm polycarbonate body with reflective foil.",
            "32 contact sectors leave the hole open. Print and hub finish have negligible mass.",
        ],
        ["https://ecma-international.org/wp-content/uploads/ECMA-130_2nd_edition_june_1996.pdf"],
    )


def player():
    """A small hi-fi deck, parked at the open end stop of the drawer."""
    m = Model("cd_player", "Player")
    m.material("Steel", rgb("383B40"), 0.38, 0.53, 325.0, (0.4, 0.3))
    m.material("Front", rgb("B9B9B5"), 0.32, 0.72, 1300.0, (0.35, 0.25))
    m.material("Tray", rgb("24252A"), 0.43, 0.03, 913.0, (0.38, 0.29), bounce=0.025)
    m.material("Feet", rgb("191A1D"), 0.78, 0, 1070.0, (0.86, 0.68))
    m.coating("Lens", rgb("0E161D"), 0.12, 0.17)
    m.coating("Ink", rgb("16171C"), 0.48)
    m.coating("LCD", rgb("A4E6EE"), 0.26)
    m.finish(["Front", "Steel"], tile_mm=111.0)
    m.finish(["Tray"], tile_mm=52.0)
    for i, x in enumerate((-85, 85)):
        for j, y in enumerate((-92, 92)):
            name = f"Pad{i}{j}"
            pad = disk(x, y, 4, 12.5, 8, 32)
            m.part(name, pad, "Feet")
            m.convex_collider(name, pad, "Feet")
    m.part("Housing", plate(3, 0, 70, 214, 226, 124, 4, 1.5), "Steel")
    m.collider("Housing", (3, 0, 70), (214, 226, 124), "Steel")
    m.part("Fascia", face(-107, 0, 70, 6, 228, 125, 2.2, 0.6), "Front")
    m.collider("Fascia", (-107, 0, 70), (6, 228, 125), "Front")
    m.detail("Window", face(-110.37, 0, 52, 0.8, 91, 24, 1.7), "Lens")
    m.detail("Slot", face(-110.37, 0, 104, 0.8, 156, 24, 1.25), "Ink")
    for name, label, y, z, size, x, finish in (
        ("Status", "O P E N", 0, 52, 6.7, -110.81, "LCD"),
        ("Logo", "C D   /   1 2", 94, 109, 4.4, -110.05, "Ink"),
        ("Eject", "OPEN", -94, 96, 2.5, -110.05, "Ink"),
        ("Power", "POWER", 94, 38, 2.3, -110.05, "Ink"),
    ):
        text = text_solid(label, size, 0.06).rotate((90, 0, -90)).translate((x, y, z))
        m.detail(name, text, finish, angle=0)
    for i, (y, z, r) in enumerate(((94, 52, 8), (-94, 109, 6), (-91, 52, 10), (-67, 52, 6))):
        m.detail(f"Well{i}", shaft(-110.12, y, z, r + 1, 0.3), "Ink")
        key = shaft(-111.3, y, z, r, 2.5)
        m.part(f"Key{i}", key, "Front")
        m.convex_collider(f"Key{i}", key, "Front")
    vents = [plate(24 + i * 5, y, 132.04, 2, 65, 0.1, 0.9) for y in (-42, 42) for i in range(11)]
    m.detail("Vents", Manifold.compose(vents), "Ink")
    # The open tray has a forward thumb recess and a continuous lower fascia.
    # Only the outer edge of the disc rests on the raised annular seat.
    x, z = -189.0, 108.5
    cut = plate(x - 30, 0, z, 110, 34, 18, 4)
    plate_body = plate(x + 3, 0, z - 0.5, 152, 149, 6, 5, 0.55) - cut
    well = disk(x, 0, z + 2.5, 61.9, 5, 128)
    hollow = disk(x, 0, z, 55, 2.3, 128)
    m.part("Drawer", plate_body - well - hollow, "Tray")
    m.frame("Seat", (x, 0, z))
    for side, y in (("Left", 45.75), ("Right", -45.75)):
        m.collider(side, (x + 3, y, z - 2.325), (152, 57.5, 2.35), "Tray")
        fascia = face(x - 74.5, y, z - 6, 3, 57.5, 21, 1, 0.3)
        m.part(side + "End", fascia, "Front")
        m.collider(side + "End", (x - 74.5, y, z - 6), (3, 57.5, 21), "Front")
    m.part("Trim", face(x - 74.5, 0, z - 14.5, 3, 34, 4, 0.6), "Front")
    m.collider("Trim", (x - 74.5, 0, z - 14.5), (3, 34, 4), "Front")
    m.collider("Bridge", (x + 52, 0, z - 2.325), (54, 34, 2.35), "Tray")
    # Radial convex pieces preserve the well and the thumb recess. Trim
    # each piece to the drawer outline so the lip also supports its corners.
    outline = CrossSection.square((152, 149), True).translate((3, 0))
    notch = CrossSection.square((110, 34), True).translate((-30, 0))
    for i in range(48):
        for name, r1, r2, h in (("Seat", 55, 61.9, 1.15), ("Lip", 61.9, 112, 3.65)):
            points = [(r * np.cos(j * np.pi / 24), r * np.sin(j * np.pi / 24))
                      for r, j in ((r1, i), (r2, i), (r2, i + 1), (r1, i + 1))]
            region = (CrossSection([points]) ^ outline) - notch
            if region.is_empty():
                continue
            part = region.extrude(h).translate((x, 0, z - 1.15))
            m.convex_collider(name + str(i), part, "Tray")
    m.export(
        [
            ESTIMATES,
            "Compact CD player with an extended drawer, one rigid assembly. Housing bulk density includes the mechanism.",
            "The task ends at loading. No motor, playback, button travel or electrical connection is simulated.",
            "The recessed tray supports a 12 cm disc at the outside edge. Its finger recess is open to the front.",
        ],
        [ABS, "https://manuals.denon.com/rcdn12/na/en/DRDZSYigaopxfv.php"],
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
    # A shallow, comb-like wooden insert. The sleeves can rock to either side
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
            "CD flip file. Unattached sleeves sit in 13.6 mm grooves between wood ribs with 18 mm pitch.",
            "The cork insert and rubber feet use dry friction. All sleeves remain free to move.",
        ],
        [BEECH],
    )


def build():
    bin_box()
    sleeve()
    compact_disc()
    player()


if __name__ == "__main__":
    build()
