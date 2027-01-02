"""A small batch of fruit preserves with vacuum buttons and a blue ice-pack caddy."""

from .craft import ABS, ESTIMATES, STEEL, annular_contacts, disk, front_print, lathe, rgb, smooth_turns, wrap_grain
from .instrument_parts import Assembly, prism
from .model import Model, box, plate, union
from .trim import ring, surround


def berries(m):
    """Two plums with printed leaves on the white enamel lid."""
    fruit = union(disk(x, -1.5, .045, 5.45, .09).scale((.87, 1.09, 1)) for x in (-5., 5.))
    stem = union(plate(0, 0, .05, 5.9, .84, .1, .4).rotate((0, 0, s*54)).translate((-s*3, 5.5, 0))
                 for s in (-1, 1))
    leaf = disk(0, 0, .05, 2.5, .1).scale((1.75, .75, 1)).rotate((0, 0, 20)).translate((2, 9, 0))
    glint = union(disk(x-1.5, 1., .11, 1., .045).scale((.85, 1.5, 1)) for x in (-4.45, 5.75))
    for part, shape, pigment in (("Fruit", fruit, "Plum"), ("Leaves", leaf+stem, "Basil"),
                                 ("Glints", glint, "Cream")):
        m.detail(part, shape.rotate((0, 0, -90)), pigment)


def faceted(profile):
    """Twelve flat faces on the glass and the label, meeting the round mouth below the cap."""
    return lathe(profile, 12).scale((1.026, 1.026, 1.)).rotate((0, 0, 15))


def band(radius, thickness, low, height):
    inner = radius-thickness
    return faceted([(inner, low), (radius, low), (radius, low+height), (inner, low+height)])


def jar():
    folder = "preserve_jar"
    m = Model(folder+"/Glass", "Glass")
    m.material("Claret", rgb("621632"), .185, .02, 2470, (.59, .43))
    m.material("Jam", rgb("52112a"), .38, .0, 1230)
    m.material("Parchment", rgb("fff2d5"), .57, .0, 850, (.68, .51))
    m.material("Merlot", rgb("8e193b"), .31, .12, 7780, (.48, .36))
    m.material("Gold", rgb("dba059"), .285, .81, 7780, (.4, .32))
    m.finish(["Claret", "Parchment", "Merlot"], tile_mm=30)
    m.gloss(["Claret"], roughness=.095)
    jar = faceted([(0, 0), (25.4, 0), (27.8, .9), (28.65, 2.4), (28.65, 43), (28., 46),
                 (25.7, 48.6), (25.7, 55), (23.55, 55), (23.55, 47.2), (26.4, 44.5),
                 (26.4, 4.25), (25.5, 3.35), (0, 3.35)])
    jam = faceted([(0, 3.35), (25.5, 3.35), (26.4, 4.25), (26.4, 44.5),
                 (23.55, 47.2), (23.55, 49.5), (0, 49.5)])
    sleeve = band(28.85, .20, 10, 31)
    m.part("Body", jar, "Claret")
    m.part("Preserves", jam, "Jam")
    m.part("Paper", sleeve, "Parchment")
    wrap_grain(m, "Paper", 28.85)
    m.detail("Borders", union(band(28.95, .14, z, .85) for z in (11.2, 38.95)),
             "Merlot")
    print_film = band(28.98, .16, 13, 26)
    words = union(front_print(text, size, (0, -19, z), 11)
                  for text, size, z in (("PLUM", 7., 30), ("J A M", 5., 20)))
    for i in (0, 180):
        m.detail(f"Type{i}", (words ^ print_film).rotate((0, 0, i-90)), "Merlot")
    # Keep the finger contact patch continuous across the thin paper label.
    m.convex_collider("Body", faceted([(0, 0), (25.5, 0), (28.85, 2.5), (28.85, 43),
                                     (25.7, 49), (25.7, 55), (0, 55)]), "Parchment")
    skirt = lathe([(26.5, 50.4), (27.1, 50.4), (27.1, 61), (26.1, 62), (20.65, 62),
                   (20.05, 61.4), (20.05, 56.6), (20.45, 56.6), (20.45, 61.4),
                   (26.5, 61.4)])
    fold = lathe([(26.6, 49.8), (27.9, 49.8), (28.25, 50.5), (28.25, 51.),
                  (27.9, 51.6), (27.1, 51.6), (27.1, 50.4), (26.6, 50.4)])
    m.part("TwistCap", skirt, "Merlot")
    m.part("Fold", fold, "Gold")
    m.detail("Gilt", union(ring(r, .62).translate((0, 0, 62)) for r in (21.85, 25.4)), "Gold")
    m.detail("Flutes", union(box(27.18, 0, 56., .44, 1.35, 5.8).rotate((0, 0, 10*i))
                             for i in range(36)), "Merlot")
    annular_contacts(m, "Lid", 20.05, 27.4, 50., 62., "Merlot", n=12)
    smooth_turns(m, "Body", "Paper", "TwistCap", "Fold")
    m.export(["A twelve-sided plum preserve jar. The dark glass surface includes the colour of the fruit behind it.",
              "Jam moves as a solid fill. The paper sleeve is the main grip surface.",
              "Glass, fruit and paper densities are estimated. Painted tinplate uses nominal steel density.",
              ESTIMATES], [STEEL])

    m = Model(folder+"/Button", "Button")
    m.material("Cream", rgb("fff3d4"), .32, .1, 7780, (.45, .34))
    m.material("Plum", rgb("941440"), .325, .1, 7780)
    m.material("Basil", rgb("1c7758"), .34, .05, 7780)
    m.finish(["Cream"], tile_mm=30)
    panel = lathe([(0, -.42), (19.3, -.42), (19.3, -1.6), (19.7, -1.6),
                   (19.7, -.4), (19.3, 0), (0, 0)])
    m.part("Panel", panel, "Cream")
    m.detail("Border", ring(17.9, 1.05, .09), "Plum")
    berries(m)
    m.convex_collider("Button", disk(0, 0, -.8, 19.7, 1.6, 32), "Cream")
    smooth_turns(m, "Panel")
    m.export(["The compliant centre of the lid is represented by a stamped disk in a rolled surround.",
              "The centre deflects relative to the jar under fingertip pressure.", ESTIMATES], [STEEL])

    a = Assembly(folder, "PreserveJar")
    base = a.body("Glass")
    pivot = (0, 0, 62.35)
    panel = a.body("Button", pivot)
    a.bearing("Flex", base, panel, "Z", pivot, (-3.35, 0.), stiffness=655., damping=2.8, target=.24)
    a.save(["A passive, preloaded panel models a vacuum-check lid. Effective travel depends on the seal.",
            "The spring is a compliance approximation. Pressure and sheet-metal deformation are not simulated."],
           [STEEL])


def snowflake():
    branch = plate(0, 5., 0, 1.33, 10, .19, .62)
    for sign in (-1, 1):
        branch += plate(0, 0, 0, 4.2, 1.3, .19, .63).rotate((0, 0, sign*40)).translate((sign*1.55, 6.8, 0))
    return union(branch.rotate((0, 0, i*60)) for i in range(6))


def caddy():
    m = Model("ice_pack_caddy", "IcePackCaddy")
    m.material("Navy", rgb("11519d"), .45, .0, 1020, (.61, .47))
    m.material("Arctic", rgb("6bd5f1"), .42, .0, 980, (.70, .52))
    m.material("White", rgb("f2ffff"), .43, .0, 1020)
    m.material("Rubber", rgb("233244"), .64, .0, 1140, (.92, .7))
    m.finish(["Navy", "Arctic"], tile_mm=42)
    prism(m, "Sole", (0, 0, 1), (103, 103, 2), "Rubber", 8, .5)
    floor = plate(0, 0, 5, 115, 115, 6, 12, 1)
    m.part("Base", floor, "Navy")
    m.convex_collider("Base", floor, "Navy")
    wall = surround(115., 115., 12., 5., 21.).translate((0, 0, 8))
    m.part("Shell", wall, "Navy")
    for i in (-1, 1):
        m.collider(f"WallX{i+1}", (55*i, 0, 18.5), (5, 104, 21), "Navy")
        m.collider(f"WallY{i+1}", (0, 55*i, 18.5), (104, 5, 21), "Navy")
    m.detail("Lip", surround(115.25, 115.25, 12.125, .25, 1.8).translate((0, 0, 26)), "Arctic")
    pack = plate(0, 0, 12, 101, 101, 8, 11, 1)
    m.part("ColdPack", pack, "Arctic")
    m.convex_collider("ColdPack", pack, "Arctic")
    m.frame("Seat", (0, 0, 16))
    m.detail("Snow", snowflake().scale((2.65, 2.65, 1)).translate((0, 0, 16.075)), "White", angle=0)
    m.detail("PackBorder", surround(95, 95, 9, 1.65).translate((0, 0, 16)), "White")
    m.detail("Badge", snowflake().rotate((90, 0, -90)).translate((-57.58, 0, 15.4)), "White", angle=0)
    m.export(["A shallow insulated carrier for one jar with a frozen gel insert.",
              "The liner and ice pack have dry contact surfaces. Heat transfer is outside the model.",
              "Rounded wall corners have simplified side colliders.", ESTIMATES], [ABS])


def build():
    jar()
    caddy()


if __name__ == "__main__":
    build()
