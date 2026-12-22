"""Copy stand, phone, movable task light and Bluetooth shutter release."""

from pxr import Gf, Sdf, UsdGeom, UsdLux, UsdShade

from code_assets_gen.lighting import radiance
from . import worksheet
from .craft import ABS, ALUMINIUM, ESTIMATES, STEEL, disk, lathe, smooth_turns, text_solid
from .dispatch import SILICONE
from .instrument_parts import Assembly, MATERIALS, NOTES, STOCK, link
from .model import Model, box, plate, union
from .trim import place, ring, screws, surround


def luminous(m, name, colour, gain):
    m.material(name, tuple(v*.16 for v in colour), .4, 0., 1140)
    shader = UsdShade.Shader.Get(m.looks, f"/Looks/{name}/Surface")
    shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*colour)*gain)


def _handset(m):
    """Chamfered case, side keys and lens coatings. The two display windows stay clear."""
    m.coating("AnodisedEdge", (.18, .187, .194), .23, .78)
    m.coating("LensCoat", (.003, .018, .043), .078, .46)
    m.detail("ScreenSeal", surround(150.78, 68.78, 8.36, .53, .083).translate((-63, -25, 240.5)), "Ink")
    m.detail("Antenna", union(box(x, y, 236.25, 1.73, .17, 5.78)
                              for x in (-126, 0) for y in (-61, 11)), "Ivory")
    for i, (x, y, w) in enumerate(((-43, -61, 19), (-33, 11, 13), (-53, 11, 13))):
        side = "-y" if y < 0 else "y"
        m.detail(f"ButtonSlot{i}", place(plate(0, 0, .13, w+1, 3.8, .26, 1.84),
                                         (x, y, 236.25), side), "Ink")
        key = plate(0, 0, .57, w, 3.2, .62, 1.57, .18)
        m.detail(f"Button{i}", place(key, (x, y, 236.25), side), "AnodisedEdge")
    m.detail("ChargingPort", place(plate(0, 0, .05, 9, 3.1, .1, 1.52), (-140, -25, 236.25), "-x"), "Ink")
    m.detail("SpeakerPorts", union(place(disk(0, 0, .06, .74, .12, 16),
                                         (-140, -25+s*y, 236.25), "-x")
                                   for s in (-1, 1) for y in range(10, 26, 3)), "Ink")
    m.detail("SelfieGlass", disk(5, -29, 240.615, 1.15, .07), "LensCoat")
    m.detail("SecondLens", ring(1.38, .16, .06).translate((5, -29, 240.58)), "AnodisedEdge")
    # Raised features on the camera island stay behind the optical centre at 227.9 mm.
    for i, pos in enumerate(((0, 0, 228), (-15, -15, 228))):
        m.detail(f"Chamfer{i}", place(ring(6.69, .42, .063), pos, "-z"), "Alloy")
        m.detail(f"Lens{i}", place(disk(0, 0, .028, 3.84, .056), pos, "-z"), "LensCoat")
        m.detail(f"Iris{i}", place(ring(4.8, .61, .035), pos, "-z"), "Ink")
    m.detail("FlashRim", place(ring(3.13, .34, .18), (-15, 0, 229.6), "-z"), "Charcoal")
    m.detail("ThumbWheel", union(disk(9.99, 0, 0, .52, 9, 9).rotate((0, 0, a)).rotate((90, 0, 0))
                                 .translate((-91, 212, 221)) for a in range(0, 360, 15)), "Ink")
    m.detail("PostSeat", ring(15.1, 5., .87).translate((-91, 190, 19)), "Charcoal")
    m.detail("Guide", union(box(-91, y, 228.1, 10., .69, .2) for y in range(41, 168, 9)), "Ink")
    screws(m, "AnchorBolts", [(x, y, 19) for x in (-139, -43) for y in (157, 223)],
           "AnodisedEdge", "Ink", radius=3.1)
    screws(m, "ClipBolts", [(-91, y, 242) for y in (-66.5, 16.5)], "Alloy", "Ink", radius=2.1)


def phone():
    m = Model("overhead_phone", "OverheadPhone")
    for mat in ("Steel", "Alloy", "Charcoal", "Ink", "Rubber", "Ivory"):
        m.material(mat, *MATERIALS[mat])
    m.material("Cell", (.026, .07, .08), .36, .21, 1620)
    m.material("Glass", (.009, .013, .021), .38, .1, 2410)
    m.finish(["Alloy", "Steel"], tile_mm=76, pattern="brushed")
    m.finish(["Charcoal"], tile_mm=38, pattern="powder")
    luminous(m, "Display", (.77, .89, 1.), .53)
    luminous(m, "Ready", (.13, 1., .47), .65)
    luminous(m, "Mode", (1., .71, .16), .75)
    # Matte anti-reflection coating on the live preview and photo thumbnail.
    m.material("Viewfinder", (.001, .001, .001), .35, 0., 1140)
    panel = UsdShade.Shader.Get(m.looks, "/Looks/Viewfinder/Surface")
    panel.CreateInput("useSpecularWorkflow", Sdf.ValueTypeNames.Int).Set(1)
    panel.CreateInput("specularColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(.005))

    foot = plate(-91, 190, 11, 123, 94, 16, 14, 2)
    mat = plate(-91, 190, 1.5, 117, 88, 3, 12)
    m.part("Ballast", foot, "Steel")
    m.part("Pad", mat, "Rubber")
    m.convex_collider("Ballast", foot, "Steel")
    m.convex_collider("Pad", mat, "Rubber")
    post = disk(-91, 190, 131, 10, 224)
    m.part("Post", post - disk(-91, 190, 130, 8, 225), "Alloy")
    m.convex_collider("Post", post, "Alloy")
    collar = disk(-91, 190, 221, 17, 29)
    knob = disk(0, 0, 0, 10, 12).rotate((90, 0, 0)).translate((-91, 212, 221))
    m.part("Collar", collar - post - knob, "Charcoal")
    m.convex_collider("Collar", collar, "Charcoal")
    m.part("ThumbNut", knob, "Ink")
    m.convex_collider("ThumbNut", knob, "Ink")
    boom = plate(-91, 93, 221, 21, 164, 14, 3, .8)
    m.part("Boom", boom - collar - box(-91, 93, 221, 17, 165, 10), "Charcoal")
    m.convex_collider("Boom", boom, "Charcoal")
    sole = plate(-91, -25, 226, 27, 92, 8, 5, 1)
    m.part("Clamp", sole - boom, "Ink")
    m.convex_collider("Clamp", sole, "Ink")
    m.part("Liner", plate(-91, -25, 231, 25, 72, 2, 2), "Rubber")
    for i, y in enumerate((-66.5, 16.5)):
        jaw = plate(-91, y, 236, 26, 9, 12, 2, .6)
        m.part(f"Clip{i}", jaw, "Charcoal")
        m.convex_collider(f"Clip{i}", jaw, "Charcoal")
        m.part(f"Grip{i}", plate(-91, -61.5 if not i else 11.5, 236, 24, 1, 9, .4), "Rubber")

    case = plate(-63, -25, 236.25, 154, 72, 8.5, 9, 1.35)
    glass = plate(-63, -25, 240.15, 150, 68, .7, 8, .15)
    cell = plate(-63, -25, 236.25, 151, 69, 6.7, 8.5)
    m.part("Rim", case - cell - glass, "Alloy")
    m.part("Electronics", cell, "Cell")
    m.part("Screen", glass, "Glass")
    m.convex_collider("Phone", case, "Alloy")
    bump = plate(-7, -8, 230.8, 34, 35, 2.4, 7, .45)
    m.part("CameraBlock", bump, "Cell")
    m.convex_collider("CameraBlock", bump, "Ink")
    for i, (x, y) in enumerate(((0, 0), (-15, -15))):
        lens = disk(x, y, 228.8, 6.8, 1.6)
        window = disk(x, y, 228.3, 5.7, .6)
        m.part(f"Ring{i}", lens-window, "Charcoal")
        m.part(f"Glass{i}", window, "Glass")
        m.convex_collider(f"Lens{i}", lens, "Charcoal")
    m.part("Flash", disk(-15, 0, 229.45, 2.7, .3), "Ivory")
    # The physical display occupies a 3:4 window on the glass. Its emissive
    # channel is driven by the rear lens when the simulator starts rendering.
    def window(name, x, y, width, height, u, v0, v1):
        m.part(name, box(x, y, 240.52, height, width, .04), "Viewfinder")
        display = UsdGeom.Mesh.Get(m.geometry, "/OverheadPhone/Visuals/"+name)
        uv = UsdGeom.PrimvarsAPI(display).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                       UsdGeom.Tokens.vertex)
        uv.Set([(u*(.5 + (y-1000*py)/width), v0+(v1-v0)*(.5 + (1000*px-x)/height))
                for px, py, _ in display.GetPointsAttr().Get()])

    # One texture carries the live picture and the last exposure below it.
    window("LiveView", -58, -25, 63, 84, 1., .2, 1.)
    window("LastExposure", -119, -3, 11.4, 15.2, .25, 0., .2)

    def word(text, h, x, y=-25):
        return text_solid(text, h, .05).rotate((0, 0, -90)).translate((x, y, 240.5))

    shutter = disk(-119, -25, 240.525, 9.5, .05) - disk(-119, -25, 240.525, 8.4, .09)
    m.part("Status", union([shutter, disk(-119, -25, 240.525, 6.9, .05),
                            word("4 : 3", 2.7, -7, -3), word("1x", 2.8, -7),
                            word("JPG", 2.7, -7, -46), plate(-134, -25, 240.525, 1, 20, .05, .4)]),
           "Display")
    m.part("PhotoMode", word("PHOTO", 2.5, -105), "Mode")
    m.part("Online", disk(5, -36, 240.53, 1.1, .06), "Ready")
    m.part("Notch", plate(5, -25, 240.54, 3.7, 13, .08, 1.8), "Ink")
    _handset(m)
    smooth_turns(m, "Collar", "Post", "ThumbNut", "Ring0", "Ring1", "Rim", "Ballast", "Clip0", "Clip1")
    # Place the optical centre just outside the rear lens cover.
    lens = UsdGeom.Camera.Define(m.geometry, "/OverheadPhone/Lens")
    lens.AddTranslateOp().Set(Gf.Vec3d(0, 0, .2279))
    lens.AddRotateZOp().Set(-90)
    lens.CreateHorizontalApertureAttr(7.2)
    lens.CreateVerticalApertureAttr(9.6)
    lens.CreateFocalLengthAttr(9.)
    lens.CreateClippingRangeAttr(Gf.Vec2f(.0005, 4.))
    m.export([
        "154 x 72 x 8.5 mm phone on a desktop copy stand. The clamp and collar are locked.",
        "The rear camera covers 178 x 237 mm at the sheet. Its live image is seen on the phone display.",
        "The phone core represents battery and circuitry at 1620 kg/m³. Cover glass estimated at 2410 kg/m³.",
        "Rubber linings share the clamp's collision envelope. Buttons are fixed. Internal wiring omitted.", ESTIMATES,
    ], [STEEL, ALUMINIUM, ABS, SILICONE])


def lamp():
    folder = "swing_desk_lamp"
    base = link(folder, "Base", ("Charcoal", "Steel", "Rubber"), brushed=True)
    foot = disk(0, 0, 1.5, 79, 3)
    steel = disk(0, 0, 10, 79, 14, segments=80)
    edge = lathe([(0, 17), (79, 17), (79, 3), (82, 3), (82, 17), (79, 20),
                  (32, 20), (30, 23), (30, 30), (0, 30)])
    base.part("Pad", foot, "Rubber")
    base.part("Weight", steel, "Steel")
    base.part("Cap", edge, "Charcoal")
    base.convex_collider("Pad", foot, "Rubber")
    base.convex_collider("Base", disk(0, 0, 11.5, 82, 17), "Charcoal")
    base.convex_collider("Seat", disk(0, 0, 25, 30, 10), "Charcoal")
    base.detail("Beading", ring(77.8, 1.08, .24, 96).translate((0, 0, 20)), "Steel")
    base.detail("Socket", ring(34., 1.5, .22, 80).translate((0, 0, 20)), "Rubber")
    smooth_turns(base, "Pad", "Cap")
    base.export(["Desk lamp with a solid steel ballast and high-friction foot."]+NOTES, STOCK)

    m = link(folder, "Boom", ("Alloy", "Charcoal", "Rubber", "Brass", "Ivory"), brushed=True)
    drum = disk(0, 0, 15, 25, 30)
    upright = disk(0, 0, 237, 9, 414)
    m.part("Drum", drum - disk(0, 0, 14, 21, 28), "Charcoal")
    m.part("Tube", upright - disk(0, 0, 237, 7.6, 416), "Alloy")
    m.convex_collider("Drum", drum, "Charcoal")
    m.convex_collider("Tube", upright, "Alloy")
    hinge = disk(0, 0, 0, 17, 31).rotate((0, 90, 0)).translate((0, 0, 444))
    m.part("Elbow", hinge - upright, "Charcoal")
    m.convex_collider("Elbow", hinge, "Charcoal")
    stay = plate(0, 174, 444, 20, 326, 13, 4, .8)
    m.part("Boom", stay - hinge - box(0, 174, 444, 17, 329, 10), "Alloy")
    m.convex_collider("Beam", stay, "Alloy")
    knuckle = disk(0, 337, 441, 14, 15)
    m.part("Knuckle", knuckle - stay, "Charcoal")
    m.convex_collider("Knuckle", knuckle, "Charcoal")
    shell = lathe([(0, 431), (31, 431), (31, 425), (35, 425), (35, 429),
                   (33, 432), (25, 433.5), (0, 433.5)]).translate((0, 337, 0))
    luminous(m, "Opal", (1., .947, .86), 2.5)
    m.part("Shade", shell, "Charcoal")
    m.part("Diffuser", disk(0, 337, 428, 31, 6, segments=80), "Opal")
    m.convex_collider("Shade", disk(0, 337, 429.25, 35, 8.5), "Charcoal")
    emitter = UsdLux.DiskLight.Define(m.geometry, "/Boom/Diffuser")
    # Leave 2 mm to the optical face so shadow rays clear the diffuser.
    emitter.AddTranslateOp().Set(Gf.Vec3d(0, .337, .423))
    emitter.CreateRadiusAttr(.030)
    radiance(emitter, 285_000, 4850)

    # A low pan lever moves the entire light source along a horizontal arc.
    lever = plate(-64, 0, 16, 84, 13, 9, 5.5, .8)
    grip = plate(-99, 0, 35, 23, 20, 29, 5, 1.4)
    m.part("Lever", lever - drum, "Charcoal")
    m.part("Grip", grip, "Ivory")
    m.part("Trim", plate(-99, 0, 50, 20, 17, 1, 4), "Brass")
    m.convex_collider("Lever", lever, "Charcoal")
    m.convex_collider("Grip", grip, "Ivory")
    m.frame("Handle", (-99, 0, 37))
    m.detail("Button", place(ring(10.3, 1.52, .42), (15.5, 0, 444), "x"), "Alloy")
    m.detail("OpticRim", ring(33.8, 1.7, .26, 80).translate((0, 337, 424.74)), "Brass")
    m.detail("UprightRings", union(ring(9.29, .41, 3.4).translate((0, 0, z)) for z in (36, 420)), "Charcoal")
    m.detail("Ribs", union(plate(-99, 0, z, 23.51, 20.51, .92, 5.25)
                           - plate(-99, 0, z, 22.95, 19.95, 2., 5) for z in (25, 29, 41, 45)), "Ivory")
    smooth_turns(m, "Drum", "Tube", "Elbow", "Knuckle", "Shade", "Diffuser")
    m.export(["337 mm swivel arm with a 60 mm opal LED emitter 455 mm above the desk.",
              "The tilt joint is locked. Emitter luminance is an indoor rendering estimate."]+NOTES, STOCK)
    lamp = Assembly(folder, "SwingDeskLamp")
    base = lamp.body("Base")
    top = lamp.body("Boom", (0, 0, 30))
    lamp.bearing("Swivel", base, top, "Z", (0, 0, 30), (-36, 36), angular=True, damping=.21)
    lamp.save(["Passive pan bearing with end stops. The task never commands the light."], [])


def remote():
    folder = "camera_remote"
    m = link(folder, "Case", ("Ink", "Rubber", "Steel", "Green"))
    m.finish(["Ink"], tile_mm=32)
    shell = plate(0, 0, 7.5, 62, 40, 11, 18, 2.4)
    pad = plate(0, 0, 1, 56, 34, 2, 16)
    cell = disk(16, 0, 7, 10, 4)
    m.part("Battery", cell, "Steel")
    m.part("Shell", shell - disk(-9, 0, 12, 14, 10) - cell, "Ink")
    m.part("Pad", pad, "Rubber")
    m.part("Indicator", disk(17, 0, 13.12, 1.35, .24), "Green")
    m.detail("Trim", ring(15.2, .87, .19).translate((-9, 0, 13)), "Steel")
    m.detail("Enclosure", surround(62.33, 40.33, 18.16, .23, .53).translate((0, 0, 5.7)), "Rubber")
    m.detail("Keyline", ring(2.4, .48, .21).translate((17, 0, 13)), "Steel")
    smooth_turns(m, "Shell", "Pad", "Indicator")
    m.convex_collider("Shell", shell, "Ink")
    m.convex_collider("Pad", pad, "Rubber")
    m.export(["A battery-powered camera shutter. The guided button travels inside the case hull."],
             [ABS, STEEL, SILICONE])
    m = link(folder, "Button", ("Ivory", "Ink"))
    button = disk(0, 0, 0, 13.5, 7)
    icon = plate(0, 0, 3.55, 10, 14, .1, 1.7) + plate(4.5, 0, 3.55, 4, 7, .1, 1)
    hole = disk(0, 0, 3.55, 3.6, .3) - disk(0, 0, 3.55, 2.4, .4)
    # A flush inlay keeps the plunger's contact plane flat.
    mark = (icon - hole).translate((0, 0, -.1))
    m.part("Key", button - mark, "Ivory")
    m.convex_collider("Key", button, "Ivory")
    m.part("Camera", mark, "Ink")
    smooth_turns(m, "Key")
    m.export(["27 mm circular key with a flush camera symbol."], [ABS])
    remote = Assembly(folder, "CameraRemote")
    case = remote.body("Case")
    button = remote.body("Button", (-9, 0, 13.4))
    remote.bearing("Plunger", case, button, "Z", (-9, 0, 13.4), (-2.5, 0),
                   stiffness=720., damping=2.4, target=.2)
    remote.save(["Spring return with 2.5 mm travel. Button may be pressed more than once."], [])


def build():
    worksheet.build()
    phone()
    lamp()
    remote()


if __name__ == "__main__":
    build()
