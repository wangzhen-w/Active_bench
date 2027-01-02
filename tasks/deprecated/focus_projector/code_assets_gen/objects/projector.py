"""Portable battery projector and a pull-up tabletop screen. Dimensions in millimetres."""

import numpy as np
from manifold3d import CrossSection, Manifold
from pxr import Gf, Sdf, UsdShade

from .craft import (ABS, ALUMINIUM, ESTIMATES, disk, footpads, lathe, metal, rgb,
                    rubber, smooth_turns, text_solid)
from .instrument_parts import Assembly
from .model import Model, box, face, plate, shaft, union
from .travel_slide import lake_days
from .trim import data_plate, place, ring, screws, sticker, surround

# Product classes and scale only. No manufacturer geometry, artwork or logos.
PROJECTOR = "https://www.asus.com/displays-desktops/projectors/portable/p3b/techspec/"
SCREEN = "https://elitescreens.com/products/picoscreen-series/"
NOTES = [
    ESTIMATES,
    "Manual short-throw projector. Designed for an image 544 mm wide at 450 mm, with a vertical image offset.",
    "The removable battery, drive and light engine are simplified mass blocks in a hollow body.",
    "The index stripe rotates with the wheel. It indicates travel only. Focus is internal to the barrel.",
    "The housing collision envelope bridges vents and sockets. The focus grip uses the crest diameter.",
]
PIVOT = (40., -51., 111.)


def materials(m):
    metal(m)
    rubber(m)
    m.material("Ivory", rgb("ebdfc6"), .44, .01, 1040., (.47, .36))
    m.material("Charcoal", rgb("282f36"), .45, .04, 1040., (.48, .35))
    m.material("Enamel", rgb("176c73"), .34, .24, 2700., (.46, .33))
    m.finish(["Steel", "Aluminium"], tile_mm=69., pattern="brushed")
    m.finish(["Charcoal", "Ivory", "Rubber"], tile_mm=42.)
    m.finish(["Enamel"], tile_mm=48., pattern="powder")
    m.coating("Amber", rgb("ff8a21"), .37)
    m.coating("Shadow", rgb("080e14"), .65)


def housing():
    m = Model("album_projector/Body", "Body")
    materials(m)
    footpads(m, 64, 87, (25, 22, 5))
    base = plate(0, 0, 9.5, 165, 212, 9, 21, 1.25)
    m.part("BatteryCover", base, "Charcoal")
    m.convex_collider("Base", base, "Charcoal")
    screws(m, "BaseScrews", [(x, y, 5) for x in (-63, 63) for y in (-49, 49)],
           "Steel", "Shadow", side="-z")
    sticker(m, "Rating", (0, 0, 5), 76, 25, data_plate("S 25", "LED PROJECTOR"), side="-z")
    shell = plate(0, 0, 49, 174, 222, 70, 23, 1.25)
    inner = plate(0, 0, 51, 168, 216, 70, 20)
    sides = union(place(plate(x, 0, 0, 3.4, 39, 230, 1.65), (0, 0, 48), "-y")
                  for x in range(-52, 53, 7))
    outlets = face(-86, -2, 35, 12, 146, 23, 5)
    barrel = place(disk(0, 0, 0, 30., 42., 80), (87., 44., 52.), "x")
    m.part("LowerCase", shell-inner-sides-outlets-barrel, "Ivory")
    m.convex_collider("Shell", shell, "Ivory")
    m.part("AirFilters", union(box(0, y, 48, 116, 1, 46) for y in (-107.5, 107.5)), "Charcoal")
    m.detail("BottomSeam", surround(167, 215, 21.5, 1., .8).translate((0, 0, 13.2)), "Shadow")

    # Recessed sockets and speakers face the audience. The battery is inside.
    m.part("Sockets", face(-83., -2., 35., 2., 148., 25., 5.5), "Charcoal")
    m.detail("USB", face(-84.13, -47, 35, .26, 14.6, 6.2, .8), "Shadow")
    m.detail("USBShield", place(surround(16., 7.4, 1., .65, .32), (-84., -47, 35), "-x"), "Steel")
    m.detail("Contacts", box(-84.32, -47, 36, .12, 12.6, 1.4), "Ivory")
    for i, (y, w) in enumerate(((-17, 15), (13, 11))):
        m.detail(f"Port{i}", face(-84.11, y, 35, .22, w, 5.6, 2.), "Shadow")
        m.detail(f"Socket{i}", place(surround(w+1., 6.6, 2.4, .48, .3), (-84., y, 35), "-x"), "Steel")
        m.detail(f"Tongue{i}", box(-84.25, y, 35, .06, w-3.2, 1.25), "Aluminium")
    m.detail("Audio", shaft(-84.13, 48, 35, 3., .26), "Shadow")
    m.detail("Sleeve", place(ring(4., .95, .43), (-84., 48, 35), "-x"), "Steel")
    for name, y, label in (("USB", -47, "USB"), ("HDMI", -17, "HDMI"), ("In", 13, "DC IN"), ("Jack", 48, "OUT")):
        m.detail(name+"Legend", place(text_solid(label, 2.55), (-87., y, 49), "-x"), "Charcoal")
    grille = union(face(-87., y, 66, .38, 2.3, 14, 1.1) for y in range(-78, 79, 5) if abs(y) > 26)
    m.detail("RearGrille", grille, "Charcoal")
    m.detail("Badging", place(text_solid("S  2 5", 8.), (-87., 0., 66.), "-x"), "Enamel")
    screws(m, "PanelScrews", [(-84., y, 35.) for y in (-68, 64)], "Steel", "Shadow", side="-x")

    # Moving optical groups are represented by the internal focus cam, not a translating housing.
    lens = (87., 44., 52.)
    sleeve = lathe([(24., -13.), (30., -13.), (30., 9.), (29., 12.), (24., 12.)])
    m.part("LensTube", place(sleeve, lens, "x"), "Charcoal")
    m.convex_collider("Barrel", shaft(93., 44., 52., 30., 12.), "Charcoal")
    m.detail("Ferrule", place(ring(30.45, .45, 4.), (89., 44., 52.), "x"), "Aluminium")
    m.detail("TrimRing", place(ring(26.5, 1.1, .18), (99., 44., 52.), "x"), "Amber")
    m.material("Glass", rgb("07345b"), .13, .25, 2510.)
    m.gloss(["Glass"], roughness=.045)
    m.part("FrontGlass", place(lathe([(0., 0.), (24., 0.), (24., 3.), (20., 4.8),
                                      (14., 6.), (8., 6.75), (0., 7.)]), (91., 44., 52.), "x"), "Glass")
    light = m.coating("Beam", rgb("fff1d6"), .21)
    light.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(3.8, 3.7, 3.2))
    m.detail("ExitPupil", place(lathe([(0., 6.), (17., 4.), (17., 5.58), (14., 6.15),
                                      (8., 6.9), (0., 7.15)]), (91., 44., 52.), "x"), "Beam")
    m.frame("Pupil", (99., 44., 52.))
    m.detail("Speaker", face(87.18, -41., 49., .38, 70., 45., 12.), "Charcoal")
    m.detail("Slats", union(face(87.42, -41.+i*5., 49., .54, 2., 39.-.52*i*i, .91)
                            for i in range(-6, 7)), "Ivory")
    m.material("Modules", rgb("202733"), .52, .34, 940.)
    m.part("Cells", box(-39., 0., 28., 74., 154., 22.), "Modules")
    m.part("OpticalEngine", box(36., 43., 49., 75., 75., 59.), "Modules")
    m.part("Electronics", box(38., -45., 42., 75., 87., 42.), "Modules")

    rim = plate(0, 0, 84.7, 172, 220, 1.4, 22)
    m.part("Seal", rim, "Charcoal")
    cap = Manifold.batch_hull([plate(0, 0, z, w, w+48, h, r) for z, w, h, r in (
        (87.4, 174., 4., 23.), (91., 173., 3.2, 22.5), (92., 169., 4., 20.5), (92., 163., 6., 17.5))])
    m.part("Cover", cap-plate(0, 0, 88.6, 168., 216., 8., 20.)-disk(40, -51, 95, 10., 12.), "Enamel")
    m.convex_collider("Cover", cap+rim, "Enamel")
    m.part("Bearing", ring(25., 16., 2.).translate((40, -51, 95)), "Charcoal")
    m.convex_collider("Bearing", disk(40, -51, 96., 25., 2.), "Charcoal")
    m.detail("Scale", union(box(28.3, 0., .08, 4.1 if i % 3 == 0 else 1.95, 1.25, .16)
                            .rotate((0, 0, 12*i)).translate((40., -51., 95.))
                            for i in range(-6, 7)), "Ivory")
    m.detail("Focus", place(text_solid("FOCUS", 6.2), (5.8, -51., 95.), roll=-90.), "Ivory")
    m.detail("Model", place(text_solid("S L I D E", 9.), (47., 45., 95.), roll=-90.), "Ivory")
    m.detail("Rule", plate(37., 45., 95.08, 1.3, 60., .16, .54), "Amber")
    m.detail("Type", place(text_solid("SHORT  THROW", 3.6), (29., 45., 95.), roll=-90.), "Ivory")

    keys = plate(-39., 0., 95.35, 32., 148., .7, 12.)
    m.part("ControlPad", keys, "Charcoal")
    m.collider("Keys", (-39., 0., 96.4), (30., 142., 2.8), "Charcoal")
    m.detail("KeyRim", surround(31., 147., 11., .48, .11).translate((-39., 0., 95.7)), "Aluminium")
    m.part("Buttons", union(disk(-39., y, 96.75, 9., 2.1) for y in (-53, -25, 0, 25, 53)), "Rubber")
    for i, y in enumerate((-25, 25)):
        arrow = CrossSection([[(-4., -4.5), (3.5, 0), (-4., 4.5)]]).extrude(.15)
        m.detail(f"Skip{i}", place(arrow, (-39., y, 97.8), roll=-90+i*180), "Ivory")
    m.detail("Pause", union(box(-39., y, 97.88, 9., 2.45, .16) for y in (-2.7, 2.7)), "Ivory")
    m.detail("Menu", union(box(x, -53., 97.88, 1.2, 9., .16) for x in (-42., -39., -36.)), "Ivory")
    m.detail("Power", (ring(5., 1.3, .15) - box(4., 0., 0., 4., 4., 2.) +
                       box(3.3, 0., .075, 6., 1.5, .15)).translate((-39, 53, 97.8)), "Beam")
    smooth_turns(m, "Cover", "LowerCase", "BatteryCover", "LensTube", "FrontGlass", "Buttons")
    m.export(NOTES, [PROJECTOR, ABS, ALUMINIUM])


def wheel():
    m = Model("album_projector/Wheel", "Wheel")
    rubber(m)
    m.material("Cap", rgb("e5dbbf"), .28, .74, 2700., (.4, .3))
    m.material("Mandarin", rgb("ff700c"), .37, .04, 1040.)
    m.finish(["Cap"], tile_mm=46., pattern="brushed")
    m.finish(["Rubber"], tile_mm=34.)
    spindle = lathe([(0, -21.), (8.7, -21.), (8.7, -13.5), (18., -13.5), (18., 13.), (0., 13.)], 96)
    m.part("Hub", spindle, "Cap")
    grip = lathe([(18., -13.5), (21.6, -13.5), (22.5, -12.6), (22.5, 12.6),
                  (21.6, 13.5), (18., 13.5)], 96)
    grooves = union(box(22.56, 0., 0., .94, 1.1, 24.7).rotate((0, 0, a)) for a in range(0, 360, 6))
    m.part("Grip", grip-grooves, "Rubber")
    top = lathe([(0, 13.), (18., 13.), (18., 13.5), (17.1, 14.4), (0., 14.4)], 96)
    mark = plate(10., 0., 14.25, 13., 4., 1., 1.9)
    paint, cap = top.split(mark)
    m.part("Crown", cap, "Cap")
    m.part("Index", paint, "Mandarin")
    m.detail("Band", ring(21.1, 2.4, .13).translate((0., 0., 13.5)), "Mandarin")
    # One hull would be reduced to a noticeable polygon when cooked. Four
    # quarters keep the finger band round to 0.05 mm, including at the seams.
    section = CrossSection([[(0., -13.5), (21.6, -13.5), (22.5, -12.6),
                             (22.5, 12.6), (21.6, 13.5), (0., 13.5)]])
    quarter = section.revolve(12, 90.)
    for i in range(4):
        m.convex_collider(f"Band{i}", quarter.rotate((0., 0., 90.*i)), "Rubber", cook_scale=12.)
    crown = lathe([(0., 13.5), (18., 13.5), (17.1, 14.4), (0., 14.4)], 28)
    m.convex_collider("Crown", crown, "Cap", cook_scale=16.)
    m.frame("Grip", (0., 0., 7.))
    smooth_turns(m, "Hub", "Grip", "Crown")
    m.export(NOTES, [PROJECTOR, ABS, ALUMINIUM])


def build_projector():
    housing()
    wheel()
    assembly = Assembly("album_projector", "Projector")
    case, knob = assembly.body("Body"), assembly.body("Wheel", PIVOT)
    assembly.bearing("Focus", case, knob, "Z", PIVOT, (-72., 72.), angular=True,
                     damping=.018, max_force=.032)
    assembly.save(NOTES + ["The wheel is a damped revolute joint without a position drive."], [PROJECTOR])


def canvas(m):
    """A matte grey projection surface. The live scene replaces the sharp source with the optical image."""
    from PIL import Image

    m.material("Matte", rgb("333536"), .93, 0., 1050.)
    # The projected image is 544 × 306 mm inside a 584 × 346 mm cloth. Each
    # border accepts overspill from a defocused lens. Store the source in sRGB.
    field = Image.new("RGB", (876, 519))
    field.paste(lake_days().resize((816, 459), Image.Resampling.LANCZOS), (30, 30))
    m.textures["album.png"] = field
    types = Sdf.ValueTypeNames
    path = "/Looks/Matte/"
    uv = UsdShade.Shader.Define(m.looks, path+"UV")
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname", types.Token).Set("st")
    slide = UsdShade.Shader.Define(m.looks, path+"Slide")
    slide.CreateIdAttr("UsdUVTexture")
    slide.CreateInput("file", types.Asset).Set(Sdf.AssetPath("./album.png"))
    slide.CreateInput("st", types.Float2).ConnectToSource(uv.CreateOutput("result", types.Float2))
    slide.CreateInput("sourceColorSpace", types.Token).Set("sRGB")
    slide.CreateInput("wrapS", types.Token).Set("clamp")
    slide.CreateInput("wrapT", types.Token).Set("clamp")
    slide.CreateInput("scale", types.Float4).Set(Gf.Vec4f(.72, .72, .72, 1.))
    surface = UsdShade.Shader.Get(m.looks, path+"Surface")
    surface.CreateInput("emissiveColor", types.Color3f).ConnectToSource(slide.CreateOutput("rgb", types.Float3))
    m.part("Fabric", box(.22, 0., 220., .44, 584., 346.), "Matte",
           uv=lambda xyz: np.column_stack((.5-xyz[:, 1]/584., .5+(xyz[:, 2]-220.)/346.)))
    m.frame("Centre", (0., 0., 220.))
    m.part("Blackout", box(.76, 0., 221.5, .64, 604., 352.), "Binding")
    m.collider("Fabric", (.54, 0., 221.5), (1.08, 604., 352.), "Binding")


def screen():
    m = Model("tabletop_screen", "Screen")
    metal(m)
    rubber(m)
    m.material("Satin", rgb("333945"), .32, .58, 2700., (.4, .3))
    m.material("Polymer", rgb("252930"), .45, .03, 1040., (.45, .32))
    m.material("Binding", rgb("141920"), .82, .0, 780., (.58, .41))
    m.finish(["Satin", "Aluminium", "Steel"], tile_mm=76., pattern="brushed")
    m.finish(["Rubber", "Polymer"], tile_mm=43.)
    m.finish(["Binding"], tile_mm=56., pattern="felt")
    footpads(m, 71., 218., (22., 22., 3.))
    for i, y in enumerate((-218., 218.)):
        runner = plate(0, y, 6., 174., 30., 6., 14., .65)
        m.part(f"Runner{i}", runner, "Satin")
        m.convex_collider(f"Runner{i}", runner, "Satin")
        m.part(f"Pivot{i}", disk(0, y, 9.5, 13., 1.), "Steel")
        m.detail(f"Sole{i}", union(disk(x, y, 9.1, 6., .2) for x in (-70, 70)), "Polymer")
    screws(m, "FootScrews", [(x, y, 9.2) for x in (-70, 70) for y in (-218, 218)], "Steel", "Rubber")

    def rail(x, z, w, h, length, radius, bevel=0.):
        return place(plate(0, 0, 0, w, h, length, radius, bevel), (x, 0, z), "y")

    case = rail(0., 30., 62., 40., 618., 11., .9)
    m.part("RollCase", case-rail(0., 30., 58., 36., 620., 9.)-box(0., 0., 49., 6., 606., 6.), "Satin")
    m.convex_collider("RollCase", case, "Satin")
    roller = rail(0., 30., 31., 31., 618., 15.4)
    m.part("Spool", roller-rail(0., 30., 27., 27., 620., 13.4), "Polymer")
    m.detail("Seam", box(-31., 0., 29., .33, 618., 1.45), "Rubber")
    m.detail("Stripe", box(-31., 0., 27.5, .28, 618., .75), "Aluminium")
    for i, sign in enumerate((-1., 1.)):
        cap = place(plate(0, 0, 0, 63., 41., 14., 11., 1.), (0., sign*316., 30.5), "y")
        m.part(f"EndCap{i}", cap, "Polymer")
        m.convex_collider(f"EndCap{i}", cap, "Polymer")
        screws(m, f"EndScrews{i}", [(x, sign*323., 30.) for x in (-16., 16.)],
               "Steel", "Rubber", side="y" if sign > 0 else "-y")
    m.detail("Label", place(text_solid("P U L L   2 5", 5.7), (-31., 0., 35.2), "-x"), "Aluminium")
    canvas(m)
    # The deployed pull bar and the crossed risers are locked to the base.
    top = rail(2., 405., 26., 15., 620., 4., .75)
    m.part("TopBar", top-rail(2., 405., 23., 12., 622., 2.5), "Satin")
    m.convex_collider("TopBar", top, "Satin")
    for i, sign in enumerate((-1., 1.)):
        end = place(plate(0., 0., 0., 27., 16., 9., 4., .8), (2., sign*314.5, 405.), "y")
        m.part(f"Clip{i}", end, "Polymer")
        m.convex_collider(f"Clip{i}", end, "Polymer")
        # The bars pass on opposite sides of the hinge pin.
        x = 11. + 2.6*sign
        angle = sign*np.degrees(np.arctan2(341., 380.))
        length = np.hypot(341., 380.)
        centre = (x, 0., 223.75)
        bar = face(0, 0, 0, 4., length, 13., 5.8, .42).rotate((angle, 0, 0)).translate(centre)
        m.part(f"Stay{i}", bar, "Satin")
        m.collider(f"Stay{i}", centre, (4., length, 13.), "Satin", angles=(angle, 0., 0.))
        for j, z in enumerate((50., 392.)):
            y = sign*(185. if j else -185.)
            m.part(f"Hinge{i}_{j}", face(x, y, z+2.75, 5., 14., 5.5, 1.)-bar, "Polymer")
    m.part("Spacer", shaft(11., 0., 223.75, 4.5, 1.2), "Steel")
    m.detail("Rivet", shaft(16.6, 0., 223.75, 4.5, 2.), "Steel")
    handle = face(2., 0., 420., 12., 90., 32., 13., 1.) - face(2., 0., 419., 16., 72., 21., 9.)
    m.part("Handle", handle-box(2., 0., 396.5, 16., 100., 32.), "Polymer")
    m.collider("Handle", (2., 0., 432.75), (12., 72., 6.5), "Polymer")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Grip{i}", (2., 40.*sign, 421.5), (12., 9., 18.), "Polymer")
    smooth_turns(m, "RollCase", "TopBar", "EndCap0", "EndCap1", "Handle", "Spool")
    m.export([ESTIMATES,
              "An original tabletop pull-up screen with grey projection cloth and a light-absorbing backing.",
              "Blackout panel, feet and folding frame form one rigid body in the locked viewing position.",
              "Reflectance approximates ambient light rejection. No fabric flutter or roller mechanism.",
              "Original Lake Days artwork rendered with the bundled DejaVu Sans font. Only the emitted component "
              "is live. Ambient lighting and the physical screen surround are independent of focus."],
             [SCREEN, ABS, ALUMINIUM])


def build():
    build_projector()
    screen()


if __name__ == "__main__":
    build()
