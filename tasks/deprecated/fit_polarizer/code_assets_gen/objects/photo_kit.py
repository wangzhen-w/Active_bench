"""A pair of unlabelled photographic filters, a phone LCD and a camera with a drop-in lens collar."""

from pxr import Gf, Sdf, UsdShade

from .craft import ABS, ALUMINIUM, ESTIMATES, annular_contacts, disk, lathe, rgb, smooth_turns, text_solid
from .instrument_parts import MATERIALS, STOCK, prism
from .model import Model, box, plate, union
from .trim import place, ring, screws, surround

NOTES = [
    "Original photo kit. A grey neutral-density filter and a linear polariser share the same ring.",
    "The transparent panes use the same mean transmission under unpolarised light.",
    "A white LCD lights the aperture. The task models mean transmission near the screen at normal incidence.",
    "The camera lies on its back. Its filter shoulder is a gravity fit with a short pilot, no thread.",
    ESTIMATES,
]


def coating(m, names):
    for name in names:
        m.material(name, *MATERIALS[name])
    plastics = [k for k in names if k in ("Ink", "Ivory", "Amber", "Green")]
    if plastics:
        m.finish(plastics, tile_mm=48)


def lens_filter():
    m = Model("photographic_filter", "Filter")
    m.material("Ring", rgb("272930"), .43, .70, 2700., (.63, .51))
    m.material("Glass", rgb("96999d"), .03, .0, 2490., (.38, .29))
    m.material("Gold", rgb("cd9951"), .33, .8, 8500.)
    m.finish(["Ring"], tile_mm=46, pattern="brushed")
    material = UsdShade.Material.Get(m.looks, "/Looks/Glass")
    preview = UsdShade.Shader.Get(m.looks, "/Looks/Glass/Surface")
    preview.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(.36)
    optics = UsdShade.Shader.Define(m.looks, "/Looks/Glass/Optics")
    optics.SetSourceAsset(Sdf.AssetPath("OmniGlass.mdl"), "mdl")
    optics.SetSourceAssetSubIdentifier("OmniGlass", "mdl")
    optics.CreateInput("thin_walled", Sdf.ValueTypeNames.Bool).Set(True)
    optics.CreateInput("glass_color", Sdf.ValueTypeNames.Color3f).Set((.64, .64, .64))
    optics.CreateInput("glass_ior", Sdf.ValueTypeNames.Float).Set(1.48)
    optics.CreateInput("frosting_roughness", Sdf.ValueTypeNames.Float).Set(.006)
    material.CreateSurfaceOutput("mdl").ConnectToSource(optics.CreateOutput("out", Sdf.ValueTypeNames.Token))
    rim = lathe([(22.8, 0.), (25.6, 0.), (26., .5), (26., 3.), (30.1, 3.), (30.5, 3.4),
                 (30.5, 16.4), (30., 17.), (25., 17.), (24., 16.), (24., 4.), (22.8, 3.)])
    m.part("Rim", rim, "Ring")
    # The glass and ring form a filled disc at grasp scale. The lower pilot
    # and upper shoulder have separate collision radii for seating.
    m.convex_collider("Pilot", disk(0., 0., 1.5, 25.9, 3., 40), "Ring")
    m.convex_collider("Rim", disk(0., 0., 10., 30.5, 14., 48), "Ring")
    m.part("Pane", disk(0., 0., 6.1, 23.9, 2.1), "Glass")
    m.detail("Brass", ring(28.8, .64, .1).translate((0, 0, 16.99)), "Gold")
    m.detail("Index", box(0., 27., 17.07, 3., 5., .16), "Gold")
    m.detail("Knurl", union(box(30.5, 0., 10., .48, .56, 8.).rotate((0, 0, a))
                            for a in range(0, 360, 4)), "Ring")
    smooth_turns(m, "Rim", "Pane")
    m.export(NOTES, [ALUMINIUM])


def rack():
    m = Model("filter_tray", "Tray")
    coating(m, ("Ink", "Rubber", "Ivory"))
    m.material("Cork", rgb("a46b42"), .7, 0., 240., (.72, .53))
    m.finish(["Cork"], tile_mm=32, pattern="powder")
    prism(m, "Base", (0., 0., 2.), (92., 195., 4.), "Rubber", 9., .6)
    prism(m, "Shell", (0., 0., 8.), (96., 199., 8.), "Ink", 9., 1.)
    for i, y in enumerate((-51., 51.)):
        mat = disk(0., y, 14., 38., 4.)
        m.part(f"Liner{i}", mat, "Cork")
        m.convex_collider(f"Liner{i}", mat, "Cork")
        m.detail(f"Seam{i}", ring(36., .58).translate((0., y, 16.)), "Ink")
        m.frame("Rest"+str(i), (0, y, 16))
    m.detail("Edge", surround(90, 193, 8, .4).translate((0, 0, 12)), "Ivory")
    m.export(NOTES, [ABS])


def phone():
    m = Model("lcd_handset", "Phone")
    coating(m, ("Rubber", "Ink", "Steel", "Ivory"))
    m.material("Blue", rgb("406ea4"), .47, .43, 2520., (.48, .36))
    m.material("Screen", rgb("78909c"), .19, .02, 2490., (.38, .28))
    m.finish(["Blue"], tile_mm=42, pattern="brushed")
    prism(m, "Back", (0., 0., 1.), (158., 83., 2.), "Rubber", 11., .8)
    prism(m, "Band", (0., 0., 6.5), (159., 84., 9.), "Blue", 11., 1.3)
    frame = plate(0., 0., 12., 157., 83., 2., 10., .6)
    display = plate(0., 0., 12., 147., 77., 2., 8.)
    m.part("Bezel", frame-display, "Ink")
    m.part("LCD", display, "Screen")
    m.collider("Top", (0., 0., 12.), (155., 82., 2.), "Screen")
    panel = UsdShade.Shader.Get(m.looks, "/Looks/Screen/Surface")
    panel.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(.72, .76, .8))
    m.detail("Notch", plate(71., 0., 13.04, 6., 27., .09, 2.), "Ink")
    m.detail("Camera", disk(71., 8., 13.12, 1.46, .14), "Blue")
    m.detail("Speaker", plate(71., -2., 13.12, 1., 11., .1, .35), "Steel")
    m.detail("Bar", plate(-70, 0, 13.08, 1., 24., .18, .39), "Ink")
    m.detail("Volume", plate(20., 42., 6., 29., 1.8, 4., .7), "Steel")
    m.frame("Face", (0, 0, 13))
    m.export(NOTES, STOCK)


def camera():
    m = Model("field_camera", "Camera")
    coating(m, ("Ink", "Rubber", "Steel", "Ivory", "Red", "Charcoal"))
    m.material("Lens", rgb("194c4e"), .095, .56, 2180., (.36, .27))
    m.finish(["Charcoal", "Steel"], tile_mm=56, pattern="brushed")
    prism(m, "Back", (0, -6, 3), (80, 145, 6), "Rubber", 5, 1.)
    prism(m, "Case", (0, -6, 20), (84, 150, 28), "Ink", 6, 1.6)
    prism(m, "Grip", (0, -65, 45), (80, 31, 22), "Rubber", 7, 2.)
    prism(m, "Top", (35, 7, 37), (11, 109, 6), "Charcoal", 3, .7)
    dial = disk(31, -61., 59., 7.5, 6)
    m.part("Shutter", dial, "Steel")
    m.convex_collider("Shutter", dial, "Steel")
    m.detail("Red", disk(31, -61, 62.1, 5.6, .18), "Red")
    m.detail("Model", place(text_solid("FIELD", 6., .07), (3., 53., 34.), roll=90.), "Ivory")
    for i, (lo, hi, radius, material) in enumerate(((34, 42, 32, "Steel"), (42, 53, 34, "Ink"),
                                                    (53, 73, 35, "Rubber"), (73, 82, 32, "Ink"))):
        shell = disk(0., 0., (hi+lo)*.5, radius, hi-lo)
        if i == 0:
            shell -= box(35., 7., 37., 11., 109., 6.)
        m.part("Barrel"+str(i), shell, material)
        m.convex_collider("Barrel"+str(i), shell, material)
    m.detail("Focus", union(box(35., 0., 63., .84, 1.3, 15.).rotate((0., 0., a))
                            for a in range(0, 360, 5)), "Ink")
    hood = lathe([(27.6, 82.), (32., 82.), (32., 87.), (31.3, 87.6), (27.6, 87.6)])
    m.part("Collar", hood, "Ink")
    annular_contacts(m, "Collar", 27.6, 32., 82., 87.6, "Ink", n=32)
    m.part("FrontGlass", disk(0., 0., 82.65, 26., 1.3), "Lens")
    m.convex_collider("FrontGlass", disk(0., 0., 82.65, 26., 1.3), "Lens")
    m.detail("Fresnel", union(ring(r, .47, .05).translate((0, 0, 83.3)) for r in (11., 16., 22.)), "Ink")
    m.detail("Mark", box(-30., 0., 87.65, 2.6, 1.8, .16), "Ivory")
    m.frame("Seat", (0., 0., 84.6))
    m.export(NOTES, STOCK+[ABS])


def build():
    lens_filter()
    rack()
    phone()
    camera()


if __name__ == "__main__":
    build()
