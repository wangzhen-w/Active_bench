"""Build room-specific daylight and luminaires with bash scripts/usd_python.sh -m code_assets_gen.lighting."""

from dataclasses import dataclass
from math import radians, sin

from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux

from env.paths import ASSETS
from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import plate, union
from code_assets_gen.scene_models import StaticModel, cylinder


@dataclass(frozen=True)
class Panorama:
    """Unmodified Poly Haven HDR, dome multiplier and azimuth facing +X in the room."""

    filename: str
    intensity: float
    yaw: float


# Select the view through the actual apertures. Use separate gains because the
# maps have different radiance scales. Each orientation is fixed across tasks.
DAYLIGHT = {
    "maker_workshop": {
        "overcast": Panorama("overcast_industrial_courtyard_4k.hdr", 1250, 134),
        "cloudy": Panorama("factory_yard_2k.hdr", 1530, 292),
        "sunny": Panorama("brick_factory_02_4k.hdr", 4370, 246),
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
        Panel("Key", 340, 160, 820, 25200, 5250),
        Panel("Fill", -300, 320, 1120, 6800, 5550),
    ),
    "inspection_bars": (
        Panel("Key", 340, 115, 1080, 27300, 5650),
        Panel("Fill", -320, 115, 1080, 10400, 5650),
        Panel("Centre", 0, 115, 1080, 6200, 5650),
    ),
    "softbox": (
        Panel("Panel", 0, 850, 1150, 5050, 4350),
    ),
    # Keep the ceiling panel out of the inspection lamp's reflection path.
    "rear_fill": (
        Panel("Fill", -230, 400, 1100, 10000, 4850),
    ),
}


ROOM_FILLS = {
    "maker_workshop": Panel("Panel", 0, 320, 1280, 17680, 5150),
    "inspection_lab": Panel("Panel", 0, 560, 1120, 8700, 5750),
    "pantry_studio": Panel("Panel", 0, 390, 820, 9300, 4150),
}


def radiance(light, luminance, kelvin):
    light.CreateNormalizeAttr(False)
    light.CreateIntensityAttr(float(luminance))
    light.CreateEnableColorTemperatureAttr(True)
    light.CreateColorTemperatureAttr(float(kelvin))
    light.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool).Set(True)


def emitter(stage, panel, z_mm):
    light = UsdLux.RectLight.Define(stage, "/Rig/Lights/" + panel.name)
    light.AddTranslateOp().Set(Gf.Vec3d(panel.x * .001, 0, z_mm * .001))
    light.CreateWidthAttr(panel.width * .001)
    light.CreateHeightAttr(panel.length * .001)
    radiance(light, panel.luminance, panel.kelvin)


def room_light(name, panel):
    rig = StaticModel(
        ASSETS / "lighting" / "room_light", name, "Rig",
        dict(case="cream_enamel", trim="satin_metal", lens="white_plastic"),
        "Flush ceiling panel. Top face at the origin, long dimension along Y, downlight along -Z.",
    )
    w, h = panel.width, panel.length
    rig.part("Enclosure", plate(0, 0, -22, w + 54, h + 54, 44, 15, 5), "case")
    trim = plate(0, 0, -50, w + 42, h + 42, 12, 12, 2)
    opening = plate(0, 0, -50, w + 6, h + 6, 16, 4)
    rig.part("Bezel", trim - opening, "trim")
    rig.part("Lens", plate(0, 0, -50, w + 6, h + 6, 12, 4, 1), "lens")
    stage = rig.save()
    emitter(stage, panel, -58)
    stage.GetRootLayer().Save()


def rail(name):
    rig = StaticModel(
        ASSETS / "lighting" / "ceiling_lamp", name, "Rig",
        dict(frame="charcoal_powder_coat", housing="cream_enamel",
             lens="white_plastic", steel="satin_steel"),
        "Top face of the central rail at the origin. Suspend along Y. Emit downwards into the room.",
    )
    rig.part("Spine", plate(0, 0, -17, 60, 1030, 34, 8, 2), "frame")
    return rig


def panel_case(rig, p):
    w, h = p.width, p.length
    rig.part(p.name + "Case", plate(p.x, 0, -81, w + 40, h + 40, 34, 14, 6), "housing")
    bezel = plate(p.x, 0, -108, w + 30, h + 30, 20, 10, 2)
    opening = plate(p.x, 0, -108, w + 8, h + 8, 26, 5)
    rig.part(p.name + "Trim", bezel - opening, "frame")
    rig.part(p.name + "Lens", plate(p.x, 0, -108, w + 8, h + 8, 20, 5, 1), "lens")


def build(name, panels):
    """The light sits 2 mm below its lens. Only the area emitters contribute radiance."""
    rig = rail(name)
    rig.part("Arms", union(plate(0, y, -49, 868, 48, 30, 7, 2) for y in (-300, 300)), "frame")
    studs = []
    for p in panels:
        w, h = p.width, p.length
        panel_case(rig, p)
        for sign in (-1, 1):
            studs.append(cylinder(p.x, 300 * sign, -32, 8, 4, 6))
            for side in (-1, 1):
                studs.append(cylinder(p.x + side * (w / 2 + 9), sign * h / 2, -119, 3, 2, 16))
    rig.part("Fasteners", union(studs), "steel")
    stage = rig.save()
    for p in panels:
        emitter(stage, p, -120)
    stage.GetRootLayer().Save()


def card_spot():
    """Fixed yoke with a tilted round work light, counterbalanced by a soft side panel."""
    rig = rail("card_spot")
    fill = Panel("Fill", -300, 280, 900, 9000, 5350)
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
