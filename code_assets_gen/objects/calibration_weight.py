"""A family of turned brass weights. The origin lies in each flat bearing face."""

from .craft import inlay, lathe, smooth_turns, wrap_grain
from .instrument_parts import MATERIALS, STOCK, label
from .model import Model, union

MASSES_G = (5, 10, 20, 50)


def weight(grams):
    m = Model(f"calibration_weight/{grams}g", "CalibrationWeight")
    m.material("Brass", *MATERIALS["Brass"])
    m.finish(["Brass"], tile_mm=23, pattern="brushed")
    # The blackened stamp lies flush with the metal and retains its density.
    density = m.materials["Brass"]["density_kg_m3"]
    m.material("BlackenedBrass", (.009, .009, .008), .48, .26, density, (.35, .25))

    # A broad bevelled foot, a cylindrical barrel and a waist beneath the
    # knob. Scale the tessellated volume, including chamfers, to nominal mass.
    profile = [
        (.93, 0), (1., .07), (1., .22), (.95, .27),
        (.94, .27), (.94, 1.39), (.92, 1.45), (.84, 1.52), (.52, 1.57),
        (.43, 1.63), (.43, 1.93), (.48, 1.98),
        (.74, 2.03), (.81, 2.12), (.81, 2.38), (.74, 2.45),
    ]
    top = profile[-1][1]
    stock = lathe([(0, 0), *profile, (0, top)])
    radius = (grams / (stock.volume() * density * 1e-6))**(1/3)
    body = stock.scale((radius,)*3)
    stamp = label(f"{grams}g", (.72 if grams < 10 else .56)*radius, .16)
    inlay(m, "Body", body, "Brass", "Stamp", stamp.translate((0, 0, top*radius-.08)), "BlackenedBrass")
    smooth_turns(m, "Body")
    wrap_grain(m, "Body", .94*radius)
    # Rolled rings around the barrel. Keep both the flat seating face and stamp clear.
    m.coating("Patina", (.34, .167, .045), .43, .82)
    for name, r, levels in (("BarrelGrooves", .94, (.32, .384, 1.29)),
                            ("Turning", .81, (2.175, 2.31))):
        grooves = [lathe([(r, z), (r+.011, z+.005), (r+.011, z+.021), (r, z+.027)])
                   for z in levels]
        m.detail(name, union(grooves).scale((radius,)*3), "Patina")
    # Preserve the narrow neck and both bevels of the flat foot. At most
    # three rings of 20 vertices per hull keep PhysX from losing a chamfer.
    sections = {
        "Foot": profile[:3], "Rim": profile[2:4],
        "Barrel": profile[4:7], "Shoulder": profile[6:9],
        "Fillet": profile[8:10], "Neck": profile[9:11], "Collar": profile[10:12],
        "Knob": profile[11:14], "Crown": profile[13:],
    }
    for name, section in sections.items():
        outline = [(0, section[0][1]), *section, (0, section[-1][1])]
        m.convex_collider(name, lathe(outline, 20).scale((radius,)*3), "Brass", cook_scale=64.)
    m.export([
        f"Original {grams} g check weight with a blackened nominal mass stamp and a flat foot.",
        "Turned at nominal C26000 density. Diameter follows the volume of the complete mesh.",
        "The stamp retains the bulk density. Contact coefficients and finish are estimates.",
        "Separate convex pieces approximate the foot, shoulder, neck and upper knob.",
    ], STOCK)


def build():
    for grams in MASSES_G:
        weight(grams)


if __name__ == "__main__":
    build()
