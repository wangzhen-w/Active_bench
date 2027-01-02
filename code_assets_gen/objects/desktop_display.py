"""A desktop panel, its stand and a separate compact wireless speaker. Millimetres."""
from hashlib import sha256

import numpy as np
from pxr import Gf, Sdf, UsdShade
from scipy.spatial.transform import Rotation

from .craft import ABS, ALUMINIUM, ESTIMATES, STEEL, disk, smooth_turns, text_solid
from .desktop_devices import FOLDER
from .desktop_service import relief
from .dual_monitor import LAKE, LAKE_HASH, SOURCE
from .model import Model, box, face, plate, shaft, union
from .monitor import DISPLAYS, _enclosure, _paint
from .trim import data_plate, place, ring, screws, sticker, surround


def _wallpaper(m, panel, surface):
    """The same CC0 lake panorama as the dual-screen workstation."""
    source = m.path.parent.parent / "dual_monitors" / "material" / LAKE
    if sha256(source.read_bytes()).hexdigest() != LAKE_HASH:
        raise ValueError(f"Missing screen source at {source}")
    m.material("LCD", (.012, .018, .026), .29, .06, 1950)
    types = Sdf.ValueTypeNames
    surface_shader = UsdShade.Shader.Get(m.looks, "/Looks/LCD/Surface")
    uv = UsdShade.Shader.Define(m.looks, "/Looks/LCD/PanelUV")
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname", types.Token).Set("st")
    screen = UsdShade.Shader.Define(m.looks, "/Looks/LCD/Wallpaper")
    screen.CreateIdAttr("UsdUVTexture")
    screen.CreateInput("file", types.Asset).Set(Sdf.AssetPath("../../../dual_monitors/material/"+LAKE))
    screen.CreateInput("st", types.Float2).ConnectToSource(uv.CreateOutput("result", types.Float2))
    screen.CreateInput("sourceColorSpace", types.Token).Set("raw")
    screen.CreateInput("scale", types.Float4).Set(Gf.Vec4f(.54, .54, .54, 1.))
    surface_shader.CreateInput("emissiveColor", types.Color3f).ConnectToSource(screen.CreateOutput("rgb", types.Float3))

    def crop(xyz):
        p = (xyz - surface[0]) @ surface[1]
        return np.c_[(709-.68*p[:, 1])/1024, (272+.68*(p[:, 2]-113))/512]

    m.part("Image", panel, "LCD", uv=crop)


def display():
    m = Model(FOLDER+"/Display", "Display")
    _paint(m)
    m.material("Alloy", (.45, .49, .53), .36, .92, 2700, (.38, .3))
    m.material("Steel", (.12, .14, .16), .36, .84, 7850, (.42, .36))
    m.material("Guide", (.41, .45, .5), .37, 0, 890)
    m.material("Status", (.04, .5, .55), .31, .05, 1210)
    m.finish(["Alloy"], tile_mm=106., pattern="brushed")
    lean = (0., 9., 0.)
    rot = Rotation.from_euler("xyz", lean, degrees=True)
    foot = np.array([0., 0., 103.])

    def panel(solid):
        return solid.rotate(lean).translate(foot)

    # Reuse the low-profile enclosure, rocker controls and mounting trim on a short pedestal.
    outer = face(10., 0, 110.5, 20., 392., 221., 7., .95)
    cavity = face(10.9, 0, 110.5, 14.8, 387., 216., 5.5)
    opening = face(1., 0, 113., 5., 372., 209.25, 2.)
    vents = union(face(19, y, 200., 6., 2.25, 18., 1.) for y in range(-147, 148, 6))
    m.part("Shell", panel(outer-cavity-opening-vents), "Shell")
    m.part("Grille", panel(box(17.7, 0, 200, 1.2, 300, 19)), "Ink")
    m.part("LightGuide", panel(face(7, 0, 112, 7, 381, 212, 2.) ^ cavity), "Guide")
    m.part("Label", panel(place(text_solid("N O R T H", 3.7), (0., 0, 4.2), "-x")), "Pearl")
    m.part("LED", panel(shaft(-.19, -168., 4.4, 1.22, .38)), "Status")
    _wallpaper(m, panel(face(2.1, 0, 113., 2.8, 372., 209.25, 2., .3)), (foot, rot.as_matrix()))
    m.collider("Housing", foot+rot.apply((10, 0, 110.5)), (20, 391., 220.8), "Shell", angles=lean)
    _enclosure(m, DISPLAYS["graphite"], lean, foot)

    # Two plugged rear sockets. The cables are articulated from the ends of the boots.
    ledge = panel(face(21.2, 118., 91., 2.4, 76., 33., 3., .48))
    m.part("IO", ledge, "Ink")
    m.convex_collider("IO", ledge, "Ink")
    for name, y in (("Video", 100.), ("Power", 136.)):
        if name == "Video":
            plug = face(34.4, y, 91., 24., 20., 10.8, 2.3, .73)
        else:
            plug = shaft(34.4, y, 91., 5.2, 24.)
        m.part(name+"Plug", panel(plug), "Shell")
        m.convex_collider(name+"Plug", panel(plug), "Shell")
        seal = panel(relief().translate((46.4, y, 91.)))
        m.part(name+"Boot", seal, "Feet")
        m.convex_collider(name+"Boot", seal, "Feet")
        legend = "HD" if name == "Video" else "DC IN"
        m.detail(name+"Legend", panel(place(text_solid(legend, 3.6), (22.4, y, 101.5), "x")), "Pearl")
        m.frame(name, foot+rot.apply((60.4, y, 91.)))

    # Hinge bosses and the cast foot are separate silhouettes at a low rear view.
    pad = panel(face(24.5, 0, 103, 8, 84, 84, 6, .8))
    neck = plate(84, 0, 98.5, 27, 43, 179, 5)-plate(84, 0, 98.5, 23, 39, 181, 4)
    lug = box(64.6, 0, 200, 42, 32, 21) - pad
    pivot = disk(0, 0, 0, 14, 48).rotate((90, 0, 0)).translate((84, 0, 200))
    m.part("Hinge", lug+pivot+pad, "Shell")
    m.convex_collider("VESA", pad, "Shell")
    m.collider("Hinge", (67, 0, 200), (50, 42, 25), "Shell")
    m.part("Column", neck-pivot, "Alloy")
    m.collider("Column", (84, 0, 98.5), (27, 43, 179), "Alloy")
    for j, sign in enumerate((-1, 1)):
        side = "y" if sign > 0 else "-y"
        m.detail(f"Pivot{j}", place(ring(12.84, .9, .37), (84., sign*24., 200.), side), "Alloy")
    footplate = plate(60., 0, 6., 140., 192., 6., 18., 1.25)
    insert = plate(60., 0, 6., 126., 178., 3., 14.)
    m.part("Plate", footplate-insert, "Alloy")
    m.part("Ballast", insert, "Steel")
    m.convex_collider("Base", footplate, "Alloy")
    m.detail("Crown", surround(29, 45, 6, 1., .34).translate((84, 0, 9)), "Ink")
    for i, x in enumerate((8., 112.)):
        for j, y in enumerate((-76., 76.)):
            name = f"Pad{i}{j}"
            m.part(name, disk(x, y, 1.5, 9., 3.), "Feet")
            m.collider(name, (x, y, 1.5), (13., 13., 3.), "Feet")
    smooth_turns(m, "Shell", "Hinge", "Column", "Plate", "Image")
    m.export([ESTIMATES, "Compact 16:9 LCD on a weighted stand. Stand and tilt hinge are locked for desktop use.",
              "Shared CC0 Poly Haven Lago di Isola panorama. Screen image is independent of the USB wiring."],
             [ABS, ALUMINIUM, STEEL, SOURCE, "https://i.dell.com/sites/csdocuments/Product_Docs/en/dell_19_monitor_p1917s_product_spec_sheet.pdf"])


def soundbar():
    m = Model(FOLDER+"/Soundbar", "Soundbar")
    _paint(m)
    m.material("Cloth", (.038, .046, .051), .83, 0, 490)
    m.material("Alloy", (.43, .47, .48), .26, .89, 2700, (.4, .32))
    m.material("Steel", (.18, .21, .23), .34, .75, 7850)
    m.material("Pairing", (.01, .45, .44), .34, .05, 1150)
    m.finish(["Cloth"], tile_mm=34., pattern="acoustic")
    m.finish(["Alloy"], tile_mm=54., pattern="brushed")
    shell = face(0, 0, 36, 58, 259, 52, 14, 2.1)
    inside = face(-2, 0, 36, 56, 254, 47, 12)
    grille = face(-29.4, 0, 36, 3.2, 252, 46, 12., .9)
    m.part("Housing", shell-inside, "Shell")
    m.part("Grille", grille, "Cloth")
    m.detail("Edge", place(surround(253, 47, 12.5, .7, .3), (-29., 0, 36), "-x"), "Ink")
    m.detail("Badge", place(text_solid("S O N O R A", 3.6), (-31.1, 0, 36), "-x"), "Pearl")
    for i, y in enumerate((-77., 77.)):
        m.part(f"Driver{i}", shaft(-20, y, 36, 21, 15.3), "Ink")
        m.part(f"Magnet{i}", shaft(-7, y, 36, 15, 10.7), "Steel")
    m.convex_collider("Shell", shell+grille, "Shell")
    # Both rubber feet fit on the flat front portion of the monitor base.
    for i, y in enumerate((-72., 72.)):
        pad = plate(0, y, 5., 44, 15, 10, 5, .92)
        m.part(f"Foot{i}", pad, "Feet")
        m.collider(f"Foot{i}", (0, y, 5), (43., 14., 10.), "Feet")
    dial = disk(0, -91, 65.5, 13, 7)
    m.part("Volume", dial, "Alloy")
    m.convex_collider("Dial", dial, "Alloy")
    m.detail("Indicator", plate(-8., -91., 69.1, 6., 1.27, .2, .56), "Ink")
    m.detail("Band", disk(0, -91, 62.35, 13.25, .7), "Ink")
    strip = plate(0, 74., 62.3, 19., 56., .6, 8)
    m.detail("Keys", strip, "Ink")
    for i, y in enumerate((59., 74., 89.)):
        key = disk(0, y, 63., 6.1, .8)
        m.part(f"Button{i}", key, "Shell")
        m.convex_collider(f"Button{i}", key, "Shell")
    m.detail("Power", ring(3.3, .66, .13).translate((0, 89., 63.4)) + box(3., 89., 63.5, 3., .72, .2), "Pearl")
    m.detail("Pause", union(box(0, y, 63.5, 5., 1.2, .2) for y in (72.8, 75.2)), "Pearl")
    m.detail("LED", disk(0., 59., 63.5, 1.6, .2), "Pairing")
    screws(m, "Rear", [(29, y, 36) for y in (-115, 115)], "Steel", "Ink", side="x", radius=1.64)
    sticker(m, "Rating", (29, 3, 34), 63, 19, data_plate("S 24", "WIRELESS AUDIO", dark=True), side="x")
    smooth_turns(m, "Housing", "Volume", "Grille", "Foot0", "Foot1")
    m.export([ESTIMATES, "Rechargeable wireless desktop speaker. Two full-range drivers and a cloth baffle.",
              "Two rubber skids support the cabinet on a flat surface. Controls do not actuate."],
             [ABS, ALUMINIUM, STEEL, "https://support.creative.com/kb/ShowArticle.aspx?sid=200692"])
