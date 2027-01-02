"""Cartridge fuses, a continuity tester and an open battery work light."""

from math import cos, radians, tan

from manifold3d import CrossSection, FillRule
from pxr import Gf, UsdLux

from code_assets_gen.lighting import radiance
from .craft import ABS, ESTIMATES, disk, rgb, smooth_turns, text_solid
from .instrument_parts import MATERIALS, STOCK, prism
from .model import Model, box, face, plate, shaft, union
from .trim import place, ring, screws, surround

NOTES = [
    "Original low-voltage bench equipment. The unmarked ceramic cartridges have identical housings.",
    "Dimensions include the thin nickel finish. The ceramic body includes the packing as a bulk solid.",
    "The V contacts carry both fuse end caps. Internal wiring, batteries and the fuse element are lumped.",
    "The two luminances approximate a green continuity pilot and a diffused work light.",
    ESTIMATES,
]


def fuse():
    m = Model("ceramic_fuse", "Cartridge")
    m.material("Ceramic", rgb("e8dfcb"), .46, .02, 2100., (.52, .38))
    m.material("Ferrule", rgb("b4b5af"), .32, .89, 7850., (.48, .36))
    m.material("Stamp", rgb("334169"), .69, .0, 1080.)
    m.finish(["Ceramic"], tile_mm=34, pattern="powder")
    m.finish(["Ferrule"], tile_mm=17, pattern="brushed")
    tube = shaft(0, 0, 0, 7., 32.) + shaft(0, 0, 0, 6.6, 49.)
    m.part("Barrel", tube, "Ceramic")
    m.convex_collider("Barrel", shaft(0, 0, 0, 7., 32.), "Ceramic")
    for i, s in enumerate((-1, 1)):
        blank = shaft(20.75*s, 0, 0, 7.4, 9.5)
        end = blank-shaft(19.75*s, 0, 0, 6.6, 9.5)
        m.part(f"Cap{i}", end, "Ferrule")
        m.convex_collider(f"Cap{i}", blank, "Ferrule")
        m.frame(f"Terminal{i}", (20.75*s, 0, 0))
    m.detail("Stamp", place(text_solid("2 A", 2.1, .055), (0, 0, 6.965)), "Stamp")
    m.detail("Rings", union(shaft(x, 0, 0, 7.04, 1.4)-shaft(x, 0, 0, 6.98, 2)
                            for x in (-12, 12)), "Stamp")
    smooth_turns(m, "Barrel", "Cap0", "Cap1")
    m.export(NOTES, STOCK)


def bench(name, root, x, size, paint):
    m = Model(name, root)
    for k in ("Brass", "Ink", "Steel", "Rubber", "Charcoal", "Ivory"):
        m.material(k, *MATERIALS[k])
    m.material("Shell", rgb(paint), .5, .05, 1040., (.51, .39))
    m.finish(["Shell", "Ivory", "Ink"], tile_mm=44)
    m.finish(["Brass", "Steel"], pattern="brushed", tile_mm=31)
    for i, (a, b) in enumerate((a, b) for a in (-1, 1) for b in (-1, 1)):
        pos = (x+a*(size[0]/2-14.), b*(size[1]/2-13.), 1.5)
        prism(m, f"Foot{i}", pos, (20, 16, 3), "Rubber", 2, .48)
    prism(m, "Base", (x, 0, 9), (*size, 12), "Ink", 6, .9)
    prism(m, "Upper", (x, 0, 17.5), (*size, 5), "Shell", 6, .7)
    screws(m, "Screws", [(x+a*(size[0]/2-7.), b*(size[1]/2-7.), 20.)
                          for a in (-1, 1) for b in (-1, 1)], "Steel", "Ink")
    return m


def cradle(m, tag, y, contact):
    # The centre is clear so a cartridge can be grasped while both caps are seated.
    angle = radians(31.)
    z = 32.+7.4/cos(angle)
    for i, x in enumerate((-20.75, 20.75)):
        for j, sign in enumerate((-1, 1)):
            w = 14.5
            profile = [(0., 20.), (sign*w, 20.), (sign*w, 32.+w*tan(angle)), (0., 32.)]
            block = CrossSection([profile], FillRule.EvenOdd).extrude(7.6)
            block = block.rotate((90, 0, 90)).translate((x-3.8, y, 0))
            key = f"{tag}Rest{i}{j}"
            m.part(key, block, contact)
            m.convex_collider(key, block, contact)
        prism(m, f"{tag}Stop{i}", (28.7*(2*i-1), y, 31.), (4., 26., 22.), "Ink", 1.6, .42)
    m.frame(tag, (0, y, z))


def tray():
    m = bench("fuse_tray", "Caddy", 0., (85, 194), "687380")
    for i, y in enumerate((-64, 0, 64)):
        cradle(m, "Seat"+str(i), y, "Charcoal")
    m.detail("Dividers", union(plate(0, y, 21, 76, 2.4, 2, .9) for y in (-32, 32)), "Ink")
    m.export(NOTES, STOCK+[ABS])


def tester():
    m = bench("fuse_checker", "Checker", 29., (146, 94), "e3a529")
    cradle(m, "Seat", 0., "Brass")
    m.material("Green", rgb("096040"), .25, 0., 1100.)
    prism(m, "Dial", (65, 0, 22), (56, 84, 4), "Ink", 6, .6)
    m.part("Collar", disk(64, 0, 25.5, 17.5, 3), "Steel")
    m.convex_collider("Collar", disk(64, 0, 25.5, 17.5, 3), "Steel")
    m.detail("Lens", disk(64, 0, 27.05, 14.8, .12), "Green")
    m.detail("Label", place(text_solid("FUSE", 6., .05), (37., 0, 24.02), roll=90.), "Ivory")
    m.detail("Pass", place(text_solid("OK", 5., .05), (86., 0, 24.02), roll=90.), "Ivory")
    m.detail("Diagram", place(text_solid("2 A", 4., .06), (-28., 0, 20.), roll=90.), "Ink")
    lamp = UsdLux.DiskLight.Define(m.geometry, "/Checker/Light")
    lamp.AddTranslateOp().Set(Gf.Vec3d(.064, 0., .0273))
    lamp.AddRotateXOp().Set(180.)
    lamp.CreateRadiusAttr(.0148)
    radiance(lamp, 18000., 5000.)
    lamp.CreateColorAttr(Gf.Vec3f(.018, 1., .12))
    m.export(NOTES, STOCK+[ABS])


def lamp():
    m = bench("battery_work_light", "Lamp", 37., (172, 139), "bc5027")
    cradle(m, "Seat", 0., "Brass")
    prism(m, "Battery", (88., 0., 40.), (62., 125., 40.), "Charcoal", 5, 1.35)
    prism(m, "Case", (89., 0., 105.), (49., 118., 90.), "Shell", 6., 1.5)
    prism(m, "Bezel", (60.5, 0., 106.), (8., 114., 81.), "Ink", 2., .7)
    diffuser = face(55., 0., 106., 3., 101., 70., 6., .7)
    m.part("Diffuser", diffuser, "Ivory")
    m.collider("Diffuser", (55., 0., 106.), (3., 100., 69.), "Ivory")
    m.detail("Border", place(surround(101., 70., 6., .7, .22), (53.48, 0, 106.), "-x"), "Steel")
    m.detail("Chips", union(face(53.45, y, z, .11, 14., 11., 1.8) for y in range(-38, 39, 19)
                            for z in (86, 106, 126)), "Shell")
    for i, sign in enumerate((-1, 1)):
        prism(m, f"Post{i}", (88, 45*sign, 166), (21, 14, 32), "Ink", 2.2, .8)
    prism(m, "Handle", (88, 0, 189), (21, 104, 14), "Ink", 5, 1.)
    m.detail("FuseRating", place(text_solid("2 A", 5., .06), (-36., 0, 20.), roll=90.), "Ivory")
    m.detail("Grips", union(box(113.5, 0, z, 1., 81, 2.2) for z in range(71, 139, 7)), "Ink")
    screws(m, "Rim", [(56.5, y, z) for y in (-52, 52) for z in (70, 141)],
           "Steel", "Charcoal", side="-x", radius=1.8)
    light = UsdLux.RectLight.Define(m.geometry, "/Lamp/Light")
    light.AddTranslateOp().Set(Gf.Vec3d(.0531, 0., .106))
    light.AddRotateYOp().Set(90.)
    light.CreateWidthAttr(.065)
    light.CreateHeightAttr(.096)
    radiance(light, 14200., 4050.)
    m.export(NOTES, STOCK+[ABS])


def build():
    fuse()
    tray()
    tester()
    lamp()


if __name__ == "__main__":
    build()
