"""Dual 13-inch monitors on a freestanding video rack. Dimensions in millimetres."""

from hashlib import sha256

import numpy as np
from pxr import Gf, Sdf, UsdPhysics, UsdShade

from .craft import smooth_turns, text_solid
from .instrument_parts import Assembly, NOTES, STOCK, bolts, disk, link
from .model import box, face, plate, union
from .trim import data_plate, place, ring, screws, sticker, surround


FOLDER = "dual_monitors"
HEIGHT = 765
PITCH = 300


def frame():
    m = link(FOLDER, "Frame", ("Charcoal", "Steel", "Alloy", "Rubber"), brushed=True)
    feet = []
    for i, y in enumerate((-205, 205)):
        for j, x in enumerate((-143, 247)):
            feet.append(disk(x, y, 6, 24, 12))
            m.collider(f"Pad{i}{j}", (x, y, 6), (33, 33, 12), "Rubber")
        foot = plate(52, y, 23, 464, 67, 22, 22, 3)
        m.part(f"Runner{i}", foot, "Charcoal")
        m.convex_collider(f"Runner{i}", foot, "Charcoal")
    m.part("Pads", union(feet), "Rubber")
    bridge = plate(95, 0, 41, 174, 475, 14, 19, 1.5)
    m.part("Ballast", bridge, "Steel")
    m.convex_collider("Ballast", bridge, "Steel")
    bolts(m, "Anchors", [(x, y, 48) for x in (27, 162) for y in (-205, 205)])
    post = plate(127, 0, 327, 64, 91, 558, 10)
    m.part("Mast", post - plate(127, 0, 327, 58, 85, 560, 7), "Charcoal")
    m.convex_collider("Mast", post, "Charcoal")
    brace = plate(127, 0, 625, 53, 358, 38, 7, 2)
    m.part("Crossbar", brace - box(127, 0, 625, 46, 340, 31), "Charcoal")
    m.convex_collider("Crossbar", brace, "Charcoal")
    for i, y in enumerate((-PITCH/2, PITCH/2)):
        tube = plate(127, y, 744, 32, 41, 200, 4, .6)
        m.part(f"Post{i}", tube - box(127, y, 744, 27, 36, 202), "Alloy")
        m.convex_collider(f"Post{i}", tube, "Alloy")
        cap = plate(127, y, 847, 35, 45, 6, 5, 1)
        m.part(f"EndCap{i}", cap, "Charcoal")
        m.convex_collider(f"EndCap{i}", cap, "Charcoal")
        m.detail(f"EndSeal{i}", surround(33, 42, 4.5, 1.1, .25).translate((127, y, 850)), "Rubber")
    m.detail("MastTrim", surround(68, 95, 12, 1.9, .66).translate((127, 0, 48)), "Rubber")
    m.detail("CableTrack", union(box(159.2, y, 326, .4, 1.8, 551) for y in (-21, 21)), "Rubber")
    smooth_turns(m, "Mast", "Runner0", "Runner1", "Pads", "Ballast", "Crossbar")
    m.export(["Two weighted runners and a hollow pedestal on adjustable rubber feet."] + NOTES, STOCK)


def lift():
    m = link(FOLDER, "Lift", ("Charcoal", "Steel"), brushed=True)
    shell = plate(0, 0, 0, 46, 57, 68, 7, 1.5)
    m.part("Carriage", shell - plate(0, 0, 0, 33, 42, 70, 4), "Charcoal")
    m.convex_collider("Carriage", shell, "Charcoal")
    outer = face(-96, 0, 0, 146, 33, 30, 5, 1)
    sleeve = outer - face(-96, 0, 0, 148, 25, 20, 3)
    m.part("Sleeve", sleeve, "Charcoal")
    for i, sign in enumerate((-1, 1)):
        m.collider(f"Wall{i}", (-96, sign*14.5, 0), (146, 4, 20), "Charcoal")
        m.collider(f"Flange{i}", (-96, 0, sign*12.5), (146, 33, 5), "Charcoal")
    bolts(m, "Bolts", [(0, y, 34) for y in (-24, 24)])
    m.detail("SleeveCuff", place(surround(33.82, 30.82, 5.41, .6, 5.2), (-169, 0, 0), "x"), "Steel")
    m.detail("SlideLine", union(box(-96, y, 15.16, 124, 1.4, .32) for y in (-10, 10)), "Steel")
    smooth_turns(m, "Carriage", "Sleeve")
    m.export(["A vertical gas-spring carriage with a depth-adjustment sleeve.",
              "The collar uses an outer hull against everything except its own upright."] + NOTES, STOCK)


def spindle():
    m = link(FOLDER, "Arm", ("Charcoal", "Alloy"), brushed=True)
    slide = face(67, 0, 0, 120, 24, 19, 3, .7)
    pivot = disk(0, 0, 0, 11, 23)
    m.part("Slider", slide - pivot, "Alloy")
    m.part("Journal", pivot, "Charcoal")
    m.convex_collider("Slider", slide, "Alloy")
    m.convex_collider("Journal", pivot, "Charcoal")
    smooth_turns(m, "Journal", "Slider")
    m.export(["Nested extrusion ending at the vertical swivel."] + NOTES, STOCK)


LAKE = "lago_disola_4k.hdr"
SOURCE = "https://polyhaven.com/a/lago_disola"
LAKE_HASH = "49b02525462f1e518bc39907277300d38bc611bbbc4703979d7881a9193c882c"


def wallpaper(m, offset):
    """Sample two LCD windows in one photographed landscape. The panel gap hides 20 mm."""
    file = m.path.parent / "material" / LAKE
    if sha256(file.read_bytes()).hexdigest() != LAKE_HASH:
        raise ValueError(f"Expected the original {LAKE} from {SOURCE}")
    m.material("LCD", (.012, .016, .019), .28, .06, 1440)
    types = Sdf.ValueTypeNames
    path = "/Looks/LCD/"
    surface = UsdShade.Shader.Get(m.looks, path+"Surface")
    uv = UsdShade.Shader.Define(m.looks, path+"PanelUV")
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname", types.Token).Set("st")
    panel = UsdShade.Shader.Define(m.looks, path+"Panorama")
    panel.CreateIdAttr("UsdUVTexture")
    panel.CreateInput("file", types.Asset).Set(Sdf.AssetPath("../../material/"+LAKE))
    panel.CreateInput("st", types.Float2).ConnectToSource(uv.CreateOutput("result", types.Float2))
    panel.CreateInput("sourceColorSpace", types.Token).Set("raw")
    panel.CreateInput("scale", types.Float4).Set(Gf.Vec4f(.53, .53, .53, 1.))
    surface.CreateInput("emissiveColor", types.Color3f).ConnectToSource(panel.CreateOutput("rgb", types.Float3))

    def crop(xyz):
        # Ridge at the panel join, horizon slightly below centre. The observer looks along +X.
        return np.column_stack(((709 - .62*(xyz[:, 1]+offset))/1024,
                                (276 + .62*(xyz[:, 2]-1.))/512))

    m.part("Image", box(-33.635, 0, 1, .65, 280, 158), "LCD", uv=crop)


def monitor(name, offset):
    m = link(FOLDER, name, ("Charcoal", "Alloy", "Steel", "Rubber", "Ink", "Ivory"), brushed=True)
    housing = face(-27, 0, 0, 14, 292, 176, 6, 1)
    window = box(-33.81, 0, 1, 1, 280, 158)
    cavity = face(-26.5, 0, 0, 9, 287, 171, 4)
    slots = union(face(-21, y, -52, 6, 2.3, 21, 1) for y in range(-98, 99, 7))
    m.part("Bezel", housing - window - cavity - slots, "Charcoal")
    m.part("VentMesh", box(-22.1, 0, -52, .2, 204, 23), "Ink")
    # The soft-touch case and the flush glass share a collision hull.
    m.convex_collider("Housing", housing, "Rubber")
    m.part("PowerDot", face(-34.04, -126, -83, .08, 2.5, 1.8, .8), "Ivory")
    m.detail("PartingLine", place(surround(292.24, 176.24, 6.12, .2, .67), (-29, 0, 0), "x"), "Ink")
    m.detail("Seal", place(surround(282.6, 160.6, 1.31, 1.28, .09), (-34, 0, 1), "-x"), "Ink")
    m.detail("Brand", place(text_solid("A T L A S", 2.85), (-34, 0, -83), "-x"), "Alloy")
    sticker(m, "Tag", (-20, 91, 0), 55, 18, data_plate("AV 13", "VIDEO PANEL", dark=True), side="x")
    screws(m, "RearFasteners", [(-20, y, z) for y in (-130, 130) for z in (-73, 73)],
           "Steel", "Ink", side="x", radius=2.34)
    m.detail("Button", place(ring(5., 1., .46), (-20, -113, -23), "x"), "Ink")
    wallpaper(m, offset)
    bracket = face(-18, 0, 0, 4, 88, 86, 7, .8)
    lugs = union(disk(0, 0, z, 11, 5) + box(-8, 0, z, 16, 22, 5) for z in (-14.5, 14.5))
    m.part("VesaPlate", bracket + lugs, "Alloy")
    m.convex_collider("Bracket", bracket, "Alloy")
    m.collider("Hinge", (-2.5, 0, 0), (27, 22, 34), "Alloy")
    m.part("Fasteners", union(disk(0, 0, 0, 3.4, 2, 6).rotate((0, 90, 0)).translate((-15, y, z))
                              for y in (-37.5, 37.5) for z in (-37.5, 37.5)), "Steel")
    m.frame("Top", (-27, 0, 78))
    m.frame("Glass", (-34, 0, 1))
    smooth_turns(m, "Bezel", "VesaPlate")
    m.export(["292 × 176 × 14 mm panel with a recessed emissive LCD and 75 mm mount.",
              "The panel is a uniformly grippy outer hull. Vent slots, fasteners and internal wiring are omitted from collision.",
              "The LCD shows Lago d'Isola, Andreas Mischok / Poly Haven (CC0). Indoor emission is estimated."] + NOTES,
             STOCK + [SOURCE, "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/4k/" + LAKE])


def build():
    frame()
    lift()
    spindle()
    monitor("Left", PITCH/2)
    monitor("Right", -PITCH/2)
    rack = Assembly(FOLDER, "DualMonitors")
    stand = rack.body("Frame")
    for side, y in (("Left", PITCH/2), ("Right", -PITCH/2)):
        support = rack.body(side+"Lift", (127, y, HEIGHT), source="Lift")
        arm = rack.body(side+"Arm", (-76, y, HEIGHT), source="Arm")
        display = rack.body(side, (-76, y, HEIGHT))
        if side == "Left":
            for name, base, link_prim, origin in (
                ("Clamp", stand, support, (.127, y*.001, HEIGHT*.001)),
                ("Lock", support, arm, (-.203, 0, 0)),
                ("LockAngle", arm, display, (0, 0, 0)),
            ):
                joint = UsdPhysics.FixedJoint.Define(rack.stage, rack.root.GetPath().AppendChild(name))
                joint.CreateBody0Rel().SetTargets([base.GetPath()])
                joint.CreateBody1Rel().SetTargets([link_prim.GetPath()])
                joint.CreateLocalPos0Attr(Gf.Vec3f(*origin))
            continue
        # A preloaded, nearly constant force spring balances all three moving links.
        # The spring is independent of the reference screen's sampled position.
        weight = 9.81 * sum(UsdPhysics.MassAPI(p).GetMassAttr().Get() for p in (display, arm, support))
        # Trim measured under the actual suspended load at the 4 ms physics step.
        preload = weight + .168
        rack.bearing("Height", stand, support, "Z", (127, y, HEIGHT), (-37, 37),
                     stiffness=.035, damping=39., target=1000*preload/.035)
        rack.bearing("Depth", support, arm, "X", (-203, 0, 0), (-36, 36), damping=35.)
        rack.bearing("Swivel", arm, display, "Z", (0, 0, 0), (-13, 13), angular=True, damping=.14)
    rack.save(["Adjustable dual display stand. The left controls are locked, the right slide and swivel have passive damping.",
               "A shallow spring rate plus preload approximates a constant force counterbalance. No alignment drive."], [])


if __name__ == "__main__":
    build()
