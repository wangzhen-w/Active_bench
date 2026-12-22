"""Build the 60 mm uncapped flash drive, with the plug pointing along -X."""

from .craft import smooth_turns
from .model import Model, REFERENCES, box, connector_materials, face, plate, union, usb_mark
from .trim import surround


def _label():
    six = plate(-3.9, 0, 0, 1.8, 3.1, .028, .36) - box(-3.9, -.68, 0, 1.1, 1, .08)
    six -= box(-3.55, .68, 0, 1.8, 1, .08)
    four = box(-1.85, .56, 0, .33, 1.98, .028) + box(-.66, 0, 0, .34, 3.1, .028)
    four += box(-1.1, -.27, 0, 1.81, .33, .028)
    g = plate(1.61, 0, 0, 1.93, 3.1, .028, .44) - plate(1.61, 0, 0, 1.26, 2.42, .06, .23)
    g -= box(2.48, .53, 0, .7, 1.02, .08)
    g += box(2.08, -.12, 0, .95, .35, .028)
    b = union(plate(4.04, y, 0, 1.81, 1.7, .028, .42) -
              plate(4.04, y, 0, 1.15, 1.04, .06, .22) for y in (-.7, .7))
    return six + four + g + b + box(3.3, 0, 0, .33, 3.1, .028)


def _case(m):
    hole = plate(19.47, 0, 0, 3.32, 10.6, 12, 1.61)
    outer = plate(0, 0, 0, 48, 18.6, 7.4, 3.95, .32)
    inside = plate(-3.25, 0, 0, 38.45, 15.4, 10, 1.46)
    mouth = face(-23.35, 0, 0, 2.6, 12.08, 4.56, .43)
    mid = (outer - inside - mouth - hole)
    rails = []
    for side in (-1, 1):
        recess = box(-3, side*9.6, 0, 30, 1.92, 6.8)
        mid -= recess
        rail = box(-3, side*9.07, 0, 30, .86, 6.8)
        for x in (-16, -14.8, -13.6, 7.6, 8.8, 10):
            rail -= box(x, side*9.54, 0, .48, .42, 6.8)
        rails.append(rail)
        m.collider("Grip" + str(side+1), (-3, side*9.07, 0), (30, .86, 6.8), "TPU")
    m.part("HandGrips", union(rails), "TPU")
    m.part("Frame", mid, "Graphite")
    top = plate(0, 0, 4.25, 47.8, 18.48, 1.1, 3.85, .34) - hole
    lens = plate(14.55, 0, 4.61, 1.07, 4.5, .38, .52)
    m.part("Indicator", lens, "Lens")
    m.part("Lid", top-lens, "Tangerine")
    m.part("Base", plate(0, 0, -4.25, 47.8, 18.48, 1.1, 3.85, .34) - hole, "Graphite")
    m.part("LanyardTrim", (plate(19.47, 0, 4.823, 4.7, 12, .046, 2.3) - hole), "Graphite")
    m.part("Legend", (usb_mark().translate((-15.4, 0, 0)) + _label().translate((4, 0, 0)))
           .translate((0, 0, 4.814)), "Ink")
    m.part("Board", plate(-3.58, 0, -.94, 36.22, 14.8, 1.15, 1.1), "FR4")
    m.part("Memory", box(4.41, 0, .27, 17.5, 12, 1.27), "IC")
    m.part("Controller", box(-10, 0, .22, 8.4, 8.4, 1.17), "IC")
    m.part("SolderPads", union(box(-20, y, -.33, 3, .63, .07) for y in range(-5, 6)), "PlatedCopper")
    m.collider("Core", (-3, 0, 0), (41.8, 17.28, 9.6), "Graphite")
    for side in (-1, 1):
        m.collider("Loop" + str(side+1), (19.47, side*6.8, 0), (3.32, 3, 9.6), "Graphite")
    m.collider("Bridge", (22.46, 0, 0), (2.66, 12.5, 9.6), "Graphite")


def _plug(m):
    # Plug opening 1.99 mm. The retention apertures pass through the shield only.
    sleeve = face(-28.9, 0, 0, 14.2, 12, 4.5, .54, .14) - face(-28.9, 0, 0, 15, 11.48, 3.98, .29)
    holes = union(plate(-29.68, side*3, 0, 2.32, 2.74, 6, .08) for side in (-1, 1))
    m.part("Shield", sleeve-holes, "Nickel")
    m.part("Seam", box(-30.04, 0, -2.259, 11.6, .09, .018), "Ink")
    insulator = box(-29, 0, -1.035, 13.8, 9.7, 1.91) + face(-24.76, 0, .95, 5.18, 11.3, 2.06, .28)
    m.part("Insert", insulator, "BluePBT")
    blades = [box(-32.6, y, -.04, 5.5 if abs(y) > 2 else 4.3, .96, .08) for y in (-3.5, -1, 1, 3.5)]
    blades += [box(-28.99, y, -.04, 2.74, .57, .08) for y in (-4, -2, 0, 2, 4)]
    m.part("Contacts", union(blades), "PlatedCopper")
    for i, side in enumerate((-1, 1)):
        m.collider(f"Side{i}", (-30, side*5.87, 0), (12, .26, 3.98), "Nickel")
        for key, x, y, w, d in (("Tip", -33.42, 0, 5.16, 12), ("Back", -26.26, 0, 4.52, 12),
                                ("Left", -29.68, -5.185, 2.32, 1.63), ("Web", -29.68, 0, 2.32, 3.26),
                                ("Right", -29.68, 5.185, 2.32, 1.63)):
            m.collider(f"{key}{i}", (x, y, side*2.12), (w, d, .26), "Nickel")
    m.collider("Insert", (-29.95, 0, -.995), (11.9, 9.7, 1.99), "BluePBT")
    m.collider("Stop", (-25.675, 0, .995), (3.35, 11.3, 1.99), "BluePBT")
    m.frame("Tip", (-36, 0, 0))


def build():
    m = Model("usb_drive", "USBDrive")
    connector_materials(m)
    m.material("Tangerine", (.907, .169, .016), .34, 0, 1050)
    m.material("Graphite", (.021, .026, .033), .43, 0, 1050, (.42, .33), .09)
    m.material("TPU", (.012, .014, .018), .68, 0, 1160, (.87, .69), .05)
    m.material("Lens", (.073, .079, .094), .15, 0, 1200)
    m.material("Ink", (.015, .019, .022), .51, .06, 1150)
    m.finish(["Tangerine", "Graphite", "TPU"], tile_mm=28., seed=917)
    m.finish(["Nickel"], tile_mm=19., pattern="brushed")
    _case(m)
    _plug(m)
    m.detail("LidLine", surround(46.2, 16.85, 3.1, .24, .043).translate((0, 0, 4.8)), "Graphite")
    m.detail("LanyardLip", surround(4.97, 12.41, 2.4, .14, .04).translate((19.47, 0, 4.8)), "Nickel")
    m.detail("LightRecess", surround(1.74, 5.23, .81, .23, .042).translate((14.55, 0, 4.8)), "Ink")
    smooth_turns(m, "Lid", "Base", "Frame", "Indicator", "LanyardTrim", "Shield")
    m.export([
        "Original ABS/TPU design. Uncapped size 60 x 19 x 9.6 mm. JetFlash 700 is a size and mass reference.",
        "USB-IF Standard-A dimensions, mm. Four legacy and five superspeed contacts are visually resolved.",
        "Nominal material densities and estimated IC package density. Dry contact coefficients are estimates.",
        "Rigid grip skin. Grip grooves, mould radii, legend, folded seam and contact plating are visual details.",
    ], REFERENCES + ["https://cdn.transcend-info.com/products/images/modelpic/312/PS_JF700730-202308.pdf"])


if __name__ == "__main__":
    build()
