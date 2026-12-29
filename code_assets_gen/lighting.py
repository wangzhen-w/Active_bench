"""Build room-specific daylight and luminaires with bash scripts/usd_python.sh -m code_assets_gen.lighting."""

from dataclasses import dataclass
from math import radians, sin

from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux

from env.paths import ASSETS
from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import box, plate, union
from code_assets_gen.scene_models import StaticModel, cylinder
from code_assets_gen.rooms.placement import ARCADE


@dataclass(frozen=True)
class Panorama:
    """Unmodified Poly Haven HDR, dome multiplier and azimuth facing +X in the room."""

    filename: str
    intensity: float
    yaw: float


# Select the view through the actual apertures. Use separate gains because the
# maps have different radiance scales. Each orientation is fixed across tasks.
DAYLIGHT = {
    "arcade_hall": {
        "overcast": Panorama("schadowplatz_2k.hdr", 620, 145+ARCADE.yaw),
        "cloudy": Panorama("modern_buildings_2k.hdr", 705, 52+ARCADE.yaw),
        "sunny": Panorama("wide_street_02_2k.hdr", 2140, 139+ARCADE.yaw),
    },
    "maker_workshop": {
        "overcast": Panorama("overcast_industrial_courtyard_4k.hdr", 1960, 134),
        "cloudy": Panorama("factory_yard_2k.hdr", 1840, 292),
        "sunny": Panorama("brick_factory_02_4k.hdr", 5040, 246),
    },
    "pantry_studio": {
        "overcast": Panorama("residential_garden_4k.hdr", 2850, 71),
        "cloudy": Panorama("quadrangle_cloudy_2k.hdr", 6150, 282),
        "sunny": Panorama("studio_garden_2k.hdr", 4520, 254),
    },
    "inspection_lab": {
        "overcast": Panorama("urban_courtyard_02_2k.hdr", 1480, 124),
        "cloudy": Panorama("canary_wharf_4k.hdr", 1480, 47),
        "sunny": Panorama("modern_buildings_2_2k.hdr", 3450, 18),
    },
}


@dataclass(frozen=True)
class WindowLight:
    """Diffuse light just inside a window, in metres. Keep the refracted panorama unobstructed."""

    centre: tuple[float, float, float]
    rotation: tuple[int, int, int]
    width: float
    height: float
    intensity: int


# Window orientations match the openings in rooms/*.py. The key direction points
# from the work area towards an open pane. These are lighting estimates, without
# photometric calibration of the camera or an attempt to reconstruct an HDR's sun.
WINDOWS = {
    # The shopfront is behind the player. Its opposite wall is reserved for cabinets.
    "arcade_hall": (
        WindowLight((-3.265, .85, 1.425), (0, -90, 0), 2.36, 3.30, 520),
        WindowLight((-.56, 2.975, 2.415), (-90, 0, 0), 3.02, .56, 810),
    ),
    "maker_workshop": (
        WindowLight((0, 2.995, 2.64), (-90, 0, 0), 3.80, .86, 1430),
        WindowLight((2.375, -1.36, 2.145), (0, 90, 0), 1.49, 2.44, 960),
    ),
    "inspection_lab": (
        WindowLight((-.2, 2.205, 1.835), (-90, 0, 0), 4.08, 1.32, 905),
        WindowLight((2.755, 0, 1.94), (0, 90, 0), 1.40, 3.85, 590),
    ),
    "pantry_studio": (
        WindowLight((2.195, .41, 1.78), (0, 90, 0), 1.22, 1.52, 1090),
        WindowLight((.28, -2.365, 1.39), (90, 0, 0), 3.10, 2.15, 650),
    ),
}

KEYS = {
    "arcade_hall": ((-3.34, 1.62, 1.19), 1110),
    "maker_workshop": ((2.46, -1.56, 1.32), 1990),
    "inspection_lab": ((.81, 2.29, .76), 2040),
    "pantry_studio": ((.68, -2.45, 1.06), 2420),
}


def window_sources(stage, room, weather):
    # Inherit the selected environment but never the rotation used to frame its panorama.
    group = UsdGeom.Xform.Define(stage, "/Environment/Daylight")
    group.SetResetXformStack(True)
    if room == "arcade_hall":
        ARCADE.place(group)
    key_scale, angle, kelvin, sky_scale = {
        "overcast": (.88, 7.5, 5900, 1.12),
        "cloudy": (1., 5., 5400, 1.),
        "sunny": (1.35, .85, 5010, .78),
    }[weather]
    for i, pane in enumerate(WINDOWS[room]):
        rect = UsdLux.RectLight.Define(stage, f"/Environment/Daylight/Window{i+1}")
        rect.AddTranslateOp().Set(Gf.Vec3d(*pane.centre))
        rect.AddRotateXYZOp().Set(Gf.Vec3f(*pane.rotation))
        rect.CreateWidthAttr(pane.width)
        rect.CreateHeightAttr(pane.height)
        radiance(rect, pane.intensity*sky_scale, 6750, visible=False)
    source, energy = KEYS[room]
    sun = UsdLux.DistantLight.Define(stage, "/Environment/Daylight/Key")
    # In soft weather the broad key contributes diffuse light and penumbra.
    # Glass reflects the sky and the windows, avoiding a second luminous
    # disc in transmission. A clear day also has a narrow specular source.
    radiance(sun, energy*key_scale, kelvin, visible=False)
    sun.CreateSpecularAttr(1. if weather == "sunny" else 0.)
    sun.CreateAngleAttr(angle)
    rotation = Gf.Rotation(Gf.Vec3d.ZAxis(), Gf.Vec3d(*source).GetNormalized())
    sun.AddOrientOp(UsdGeom.XformOp.PrecisionDouble).Set(rotation.GetQuat())


def daylight(room, weather, panorama):
    folder = ASSETS / "lighting" / "environment_light" / room
    source = folder.parent / "hdri" / panorama.filename
    if not source.is_file():
        raise FileNotFoundError(source)
    folder.mkdir(exist_ok=True, parents=True)
    stage = Usd.Stage.CreateNew(str(folder / (weather + ".usda")))
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    dome = UsdLux.DomeLight.Define(stage, "/Environment")
    stage.SetDefaultPrim(dome.GetPrim())
    asset = source.stem.rsplit("_", 1)[0]
    stage.GetRootLayer().documentation = f"Poly Haven, CC0 1.0. https://polyhaven.com/a/{asset}"
    dome.CreateTextureFileAttr(Sdf.AssetPath("../hdri/" + source.name))
    dome.CreateTextureFormatAttr("latlong")
    dome.CreateIntensityAttr(panorama.intensity)
    dome.AddRotateZOp(opSuffix="panorama").Set(panorama.yaw)
    dome.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(True)
    dome.GetPrim().CreateAttribute("activeBench:weather", Sdf.ValueTypeNames.Token).Set(weather)
    window_sources(stage, room, weather)
    stage.GetRootLayer().Save()


@dataclass(frozen=True)
class Panel:
    """Positions and dimensions in mm relative to the rail, luminance in cd/m²."""

    name: str
    x: int
    width: int
    length: int
    luminance: int
    kelvin: int


# The broad fill lights lift shadows while the narrow keys keep a sharp edge.
RIGS = {
    "bench_key": (
        Panel("Key", 340, 160, 820, 25200, 5010),
        Panel("Fill", -300, 320, 1120, 2350, 5310),
    ),
    "inspection_bars": (
        Panel("Key", 340, 115, 1080, 27300, 5510),
        Panel("Fill", -320, 115, 1080, 5310, 5510),
        Panel("Centre", 0, 115, 1080, 3320, 5510),
    ),
    "softbox": (
        Panel("Panel", 0, 850, 1150, 2320, 4450),
    ),
    # Keep the ceiling panel out of the inspection lamp's reflection path.
    "rear_fill": (
        Panel("Fill", -230, 400, 1100, 10000, 4850),
    ),
}


ROOM_FILLS = {
    "arcade_hall": Panel("Panel", 0, 480, 1180, 4110, 4100),
    "maker_workshop": Panel("Panel", 0, 320, 1280, 8510, 4670),
    "inspection_lab": Panel("Panel", 0, 560, 1120, 4820, 5610),
    "pantry_studio": Panel("Panel", 0, 390, 820, 4260, 3960),
}


def radiance(light, luminance, kelvin, *, visible=True):
    light.CreateNormalizeAttr(False)
    light.CreateIntensityAttr(float(luminance))
    light.CreateEnableColorTemperatureAttr(True)
    light.CreateColorTemperatureAttr(float(kelvin))
    light.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(visible)


def emitter(stage, panel, z_mm, *, visible=True):
    light = UsdLux.RectLight.Define(stage, "/Rig/Lights/" + panel.name)
    light.AddTranslateOp().Set(Gf.Vec3d(panel.x * .001, 0, z_mm * .001))
    light.CreateWidthAttr(panel.width * .001)
    light.CreateHeightAttr(panel.length * .001)
    radiance(light, panel.luminance, panel.kelvin, visible=visible)


def batten(rig, panel, top):
    """Folded reflector, rotary sockets and two or three opal tubes. Project from below the glass."""
    x, w, h, name = panel.x, panel.width, panel.length, panel.name
    rig.part(name+"Housing", plate(x, 0, top-10, w+16, h+43, 20, 5, 2), "housing")
    reflectors, caps, clips, tubes = [], [], [], []
    for side in (-1, 1):
        fold = box(0, 0, 0, 2, h+38, 39).rotate((0, -side*22, 0))
        reflectors.append(fold.translate((x+side*(w/2+6), 0, top-37)))
        reflectors.append(box(x+side*(w/2+15), 0, top-55, 8, h+43, 3))
        caps.append(plate(x, side*(h/2+15), top-38, w+25, 12, 40, 4, 1))
    offsets = (-w*.325, 0, w*.325) if w > 220 else (-w*.23, w*.23)
    for dx in offsets:
        glass = cylinder(0, 0, 0, 12.5, h-42, 32).rotate((90, 0, 0))
        tubes.append(glass.translate((x+dx, 0, top-39)))
        for side in (-1, 1):
            end = cylinder(0, 0, 0, 13.3, 18, 24).rotate((90, 0, 0))
            clips.append(end.translate((x+dx, side*(h/2-12), top-39)))
            caps.append(plate(x+dx, side*(h/2+3), top-37, 31, 12, 35, 4, 2))
    rig.part(name+"Reflector", union(reflectors), "reflector")
    rig.part(name+"Sockets", union(caps), "housing")
    rig.part(name+"Ferrules", union(clips), "steel")
    rig.part(name+"Tubes", union(tubes), "opal")


def light_grid(rig, panel, bottom, rows, columns):
    """Retaining strips and corner latches on the face of a recessed opal panel."""
    w, h, x = panel.width, panel.length, panel.x
    strips = [box(x, h*(i/rows-.5), bottom+3, w+5, 8, 6) for i in range(1, rows)]
    strips += [box(x+w*(i/columns-.5), 0, bottom+3, 8, h+5, 6) for i in range(1, columns)]
    rig.part(panel.name + "Retainers", union(strips), "steel")
    latches = [plate(x+side*(w/2+4), sign*(h/2-47), bottom+2, 17, 43, 5, 4, 1)
               for side in (-1, 1) for sign in (-1, 1)]
    rig.part(panel.name + "Latches", union(latches), "housing")


def room_light(name, panel):
    rig = StaticModel(
        ASSETS / "lighting" / "room_light", name, "Rig",
        dict(housing="cream_enamel", steel="satin_metal",
             reflector="zinc_sheet", opal="ivory_diffuser"),
        "Ceiling fixture. Top at the origin, long dimension along Y, downlight along -Z.",
    )
    if name == "maker_workshop":
        batten(rig, panel, 0)
        stage = rig.save()
        emitter(stage, panel, -60, visible=False)
        stage.GetRootLayer().Save()
        return
    w, h = panel.width, panel.length
    rig.part("Enclosure", plate(0, 0, -22, w + 54, h + 54, 44, 15, 5), "housing")
    trim = plate(0, 0, -50, w + 42, h + 42, 12, 12, 2)
    opening = plate(0, 0, -50, w + 6, h + 6, 16, 4)
    rig.part("Bezel", trim - opening, "steel")
    lens = "opal"
    rig.part("Lens", plate(0, 0, -47, w + 6, h + 6, 6, 4, 1), lens)
    light_grid(rig, panel, -56, 3 if name == "inspection_lab" else 2, 2)
    stage = rig.save()
    emitter(stage, panel, -58, visible=False)
    stage.GetRootLayer().Save()


def rail(name):
    rig = StaticModel(
        ASSETS / "lighting" / "ceiling_lamp", name, "Rig",
        dict(frame="charcoal_powder_coat", housing="cream_enamel", reflector="zinc_sheet",
             lens="white_plastic", steel="satin_steel", opal="ivory_diffuser"),
        "Top face of the central rail at the origin. Suspend along Y. Emit downwards into the room.",
    )
    rig.part("Spine", plate(0, 0, -17, 60, 1030, 34, 8, 2), "frame")
    return rig


def panel_case(rig, p, *, diffuser=False):
    w, h = p.width, p.length
    rig.part(p.name + "Case", plate(p.x, 0, -81, w + 40, h + 40, 34, 14, 6), "housing")
    bezel = plate(p.x, 0, -108, w + 30, h + 30, 20, 10, 2)
    opening = plate(p.x, 0, -108, w + 8, h + 8, 26, 5)
    rig.part(p.name + "Trim", bezel - opening, "frame")
    if diffuser:
        rig.part(p.name + "Lens", plate(p.x, 0, -105, w + 8, h + 8, 14, 5, 1), "opal")
        light_grid(rig, p, -118, 3, 2)
    else:
        rig.part(p.name + "Lens", plate(p.x, 0, -108, w + 8, h + 8, 20, 5, 1), "lens")


def build(name, panels):
    """Keep the photometric rectangle and calibrated mirror footprint just below the housing."""
    rig = rail(name)
    tubes = name in ("bench_key", "inspection_bars")
    rig.part("Arms", union(plate(0, y, -49, 868, 48, 30, 7, 2) for y in (-300, 300)), "frame")
    studs = []
    for p in panels:
        w, h = p.width, p.length
        if tubes:
            batten(rig, p, -64)
        else:
            panel_case(rig, p, diffuser=name == "softbox")
        for sign in (-1, 1):
            studs.append(cylinder(p.x, 300 * sign, -32, 8, 4, 6))
            for side in (-1, 1):
                y = sign * (h/2 + 15 if tubes else h/2)
                studs.append(cylinder(p.x + side*(w/2+6), y, -123 if tubes else -119, 3, 2, 16))
    rig.part("Fasteners", union(studs), "steel")
    stage = rig.save()
    for p in panels:
        emitter(stage, p, -120, visible=name == "rear_fill")
    stage.GetRootLayer().Save()


def card_spot():
    """Fixed yoke with a tilted round work light, counterbalanced by a soft side panel."""
    rig = rail("card_spot")
    # The card has a real clear laminate. Limit the secondary reflection of
    # the soft panel so it cannot wash out the top row at reading distance.
    fill = Panel("Fill", -300, 280, 900, 825, 5350)
    panel_case(rig, fill)
    # The origin is the centre of the emitter, 2 mm in front of the diffuser.
    # Aim the reflected disc at the card at x = -70 mm.
    # The mirror image of the initial head is 525 mm below the card.
    centre, pitch = (536, -9, -155), 20.35
    pivot_x = centre[0] + 25*sin(radians(pitch))

    def tilted(solid):
        return solid.rotate((0, pitch, 0)).translate(centre)

    lens = lathe([(0, 2), (166, 2), (169, 5), (169, 9), (0, 9)])
    trim = lathe([(169, 3), (170, 2), (180, 2), (183, 5), (183, 9), (169, 9)])
    case = lathe([(0, 9), (183, 9), (183, 40), (180, 43), (150, 49), (0, 49)])
    fins = union(plate(x, 0, 56, 5, 2*(138**2 - x**2)**.5, 14, 2, 1) for x in range(-126, 127, 18))
    rig.part("Diffuser", tilted(lens), "lens")
    rig.part("Rim", tilted(trim), "frame")
    rig.part("Housing", tilted(case), "housing")
    rig.part("HeatSink", tilted(fins), "steel")

    def axle(side, offset, radius, depth, segments=32):
        return cylinder(0, 0, 0, radius, depth, segments).rotate((90, 0, 0)).translate((0, side*offset, 25))

    sides = (-1, 1)
    arms = [centre[1] + s*202 for s in sides]
    rig.part("Arms", union(plate(110, y, -49, 956, 48, 30, 7, 2) for y in arms), "frame")
    rig.part("Yoke", union(plate(pivot_x, y, -107, 48, 12, 86, 4, 2) for y in arms), "frame")
    pins = union(axle(s, 188, 12, 16) for s in sides) - case
    rig.part("Pivot", tilted(pins), "steel")
    rig.part("Locks", tilted(union(axle(s, 213, 16, 10, 12) for s in sides)), "steel")
    studs = [cylinder(x, y, -32, 8, 4, 6) for x in (pivot_x, fill.x) for y in arms]
    studs.extend(cylinder(fill.x + s*149, y, -119, 3, 2, 16) for y in (-450, 450) for s in sides)
    rig.part("Fasteners", union(studs), "steel")

    stage = rig.save()
    emitter(stage, fill, -120)
    disk = UsdLux.DiskLight.Define(stage, "/Rig/Lights/Spot")
    disk.AddTranslateOp().Set(Gf.Vec3d(*centre) * .001)
    disk.AddRotateYOp().Set(pitch)
    disk.CreateRadiusAttr(.165)
    radiance(disk, 42000, 5100)
    stage.GetRootLayer().Save()


if __name__ == "__main__":
    for room, skies in DAYLIGHT.items():
        for weather, panorama in skies.items():
            daylight(room, weather, panorama)
    for name, panels in RIGS.items():
        build(name, panels)
    card_spot()
    for name, panel in ROOM_FILLS.items():
        room_light(name, panel)
