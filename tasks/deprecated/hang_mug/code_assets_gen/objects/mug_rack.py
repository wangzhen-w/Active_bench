"""A glazed espresso mug and a wall-style mug rail under a small serving shelf."""

from .craft import (BEECH, ESTIMATES, STEEL, annular_contacts, disk, footpads, lathe, metal,
                    rubber, smooth_turns, wrap_grain)
from .model import Model, box, plate, union

MUG = "https://www.ikea.com/ch/en/p/gladelig-espresso-cup-grey-80581467/"


def cup():
    m = Model("espresso_mug", "Mug")
    m.material("Porcelain", (.824, .783, .649), .24, 0, 2260, (.46, .32), .11)
    m.material("Glaze", (.022, .113, .439), .20, 0, 2260, (.46, .32), .11)
    m.material("Biscuit", (.45, .253, .143), .58, 0, 2260, (.55, .4), .05)
    m.finish(["Glaze", "Biscuit", "Porcelain"], tile_mm=56, pattern="glaze")
    # Round lip, continuous cavity and a recessed foot. The coloured shell is the outer 0.4 mm.
    shell = lathe([(0, 2), (24, 2), (27.5, 3), (29.4, 5.1), (30, 8), (30, 60),
                   (29.8, 61), (29.1, 61.8), (28.5, 62), (27.8, 61.8), (27, 61), (26.8, 60),
                   (26.8, 10), (26.4, 8), (25, 6.6), (23, 6), (0, 6)])
    skin = union(lathe([(29.6, low), (30.4, low), (30.4, high), (29.6, high)])
                 for low, high in ((8, 13), (14, 52), (53, 58)))
    m.part("Body", shell-skin, "Porcelain")
    m.part("Slip", shell ^ skin, "Glaze")
    foot = lathe([(19, .4), (19.5, 0), (22.5, 0), (23, .4), (23, 2), (19, 2)])
    m.part("Foot", foot, "Biscuit")
    # The underside recess is too shallow for a finger. The mouth stays open.
    m.convex_collider("Foot", foot, "Biscuit")
    m.convex_collider("Floor", shell ^ box(0, 0, 4, 70, 70, 4), "Porcelain")
    annular_contacts(m, "Cup", 26.8, 30, 6, 62, "Glaze", n=24)

    loop = plate(36, 32, 0, 52, 46, 10, 13, 1.1) - plate(36, 32, 0, 37, 31, 13, 5.5)
    # Cut the open side against the cylindrical wall, retaining both bonded roots.
    handle = (loop.rotate((90, 0, 0)) ^ box(48, 0, 32, 42, 12, 54)) - disk(0, 0, 32, 30, 56, 80)
    m.part("Handle", handle, "Glaze")
    # Separate sweeps preserve the handle opening. A single hull here would prevent hanging.
    for name, x0, x1, z0, z1 in (
            ("Upper", 27, 49, 44, 56), ("Lower", 27, 49, 8, 20),
            ("UpperElbow", 49, 63, 42, 56), ("LowerElbow", 49, 63, 8, 22),
            ("Outer", 54, 63, 22, 42)):
        if "Elbow" not in name:
            region = box((x0+x1)/2, 0, (z0+z1)/2, x1-x0, 12, z1-z0)
            m.convex_collider(name, handle ^ region, "Glaze")
            continue
        zc = 42 if name == "UpperElbow" else 22
        sign = 1 if zc == 42 else -1
        corner = handle ^ box(56, 0, zc+7*sign, 14, 12, 14)
        half = box(0, 0, 12.5, 50, 20, 25).rotate((0, -45*sign, 0)).translate((49, 0, zc))
        m.convex_collider(name+"A", corner ^ half, "Glaze")
        m.convex_collider(name+"B", corner - half, "Glaze")
    smooth_turns(m, "Body", "Slip", "Foot", "Handle", angle=42)
    for name in ("Body", "Slip"):
        wrap_grain(m, name, 30)
    m.frame("HandleEye", (42.25, 0, 32))
    m.export([ESTIMATES, "Original 62 mm tall small stoneware mug. Retail cup used for size class only.",
              "Nominal fired density 2260 kg/m³. Decorative bands replace clay at equal density.",
              "Opening in the XZ plane. The handle and cup wall remain separate from the open bore.",
              "Roundovers, the shallow foot recess and the inner bend of the handle use convex approximations."],
             [MUG])


def rack():
    m = Model("mug_shelf", "Rack")
    rubber(m)
    metal(m)
    m.material("Beech", (.482, .253, .121), .40, 0, 710, (.5, .34))
    m.material("Enamel", (.821, .742, .589), .33, .06, 2700, (.4, .29))
    m.finish(["Steel"], tile_mm=39, pattern="brushed")
    m.finish(["Enamel"], tile_mm=41, pattern="powder")
    m.finish(["Beech"], tile_mm=145., pattern="wood")
    footpads(m, 108, 61, (29, 19, 2))
    for name, piece, material in [
        ("Plinth", plate(0, 0, 9, 260, 156, 14, 11, 1.6), "Beech"),
        ("Back", plate(0, 60, 127, 250, 12, 222, 4, 1), "Beech"),
        ("Shelf", plate(0, 31, 244, 260, 90, 12, 7, 1.2), "Beech"),
        ("Rail", plate(0, 51, 112, 229, 6, 32, 2, .7), "Enamel"),
        ("Lip", plate(0, -11, 254, 252, 6, 8, 2, .8), "Enamel"),
    ]:
        m.part(name, piece, material)
        m.convex_collider(name, piece, material)

    def facing(shape):
        return shape.rotate((90, 0, 0))

    for group in ("Peg", "PlugA", "PlugB"):
        boss = facing(disk(0, 0, 1.5, 14.5, 3))
        m.part("Boss", boss, "Steel", group)
        m.convex_collider("Boss", boss, "Steel", group)
        if group == "Peg":
            # The flat bearing faces arrest rotation under the cup's off-centre load.
            rod = facing(disk(0, 0, 33.5, 3.5, 61))
            jacket = facing(plate(0, 0, 33.5, 18, 21, 61, 1.5, .3))
            stop = facing(plate(0, 1, 67.5, 19, 23, 7, 3.8, 1.5))
            m.part("Rod", rod, "Steel", group)
            m.part("Sleeve", jacket-rod, "Beech", group)
            m.part("Button", stop, "Enamel", group)
            m.convex_collider("Rod", jacket, "Beech", group)
            m.convex_collider("Button", stop, "Enamel", group)
        else:
            cap = facing(disk(0, 0, 4.5, 6.8, 3))
            m.part("Plug", cap, "Enamel", group)
            m.convex_collider("Plug", cap, "Enamel", group)

    smooth_turns(m, "Boss", "Rod", "Sleeve", "Button", "Plug", "Shelf", "Rail", "Plinth")
    slots = (-76, 0, 76)
    variants = {}
    for name, pos in zip(("left", "middle", "right"), slots):
        a, b = sorted(set(slots) - {pos})
        variants[name] = {"Peg": (pos, 48, 112), "PlugA": (a, 48, 112), "PlugB": (b, 48, 112)}
    m.export([ESTIMATES, "Beech tea shelf with one usable steel peg below a 90 mm deep shelf, two closed mounting bosses.",
              "A rounded 18 x 21 mm beech peg surrounds a 7 mm steel core. The end stop is 19 x 23 mm.",
              "The front is local -Y. All members are bonded."],
             [BEECH, STEEL], variants, variant_set="Hook")


def build():
    cup()
    rack()


if __name__ == "__main__":
    build()
