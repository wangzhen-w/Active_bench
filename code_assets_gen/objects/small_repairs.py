"""Small hardware, its receiving dish and a practical light for raking across the bench."""

from math import cos, pi

from manifold3d import Manifold, Mesh64
import numpy as np
from pxr import Gf, Sdf, Usd, UsdLux

from code_assets_gen.lighting import radiance
from .craft import ALUMINIUM, ESTIMATES, STEEL, annular_contacts, disk, lathe, rgb, smooth_turns, text_solid
from .model import Model, box, plate, shaft, union

REFERENCES = [
    "https://www.westfieldfasteners.co.uk/Bolts-Screws-Metric/Stainless-Socket-Cap-Screw-M3x8mm.html",
    "https://www.ettinger.de/en/product-datasheet/4a03f4ff2a9093ce30507d9d47b20f27/create#page=1",
    STEEL,
]


def work_pad():
    m = Model("steel_work_pad", "Mat")
    m.material("Steel", rgb("b9bdc1"), .53, .86, 7900., (.44, .31))
    m.material("Backing", rgb("26282b"), .75, 0., 810., (.98, .74))
    m.finish(["Backing"], tile_mm=94)
    m.finish(["Steel"], tile_mm=533, pattern="brushed")
    for mat, z, h in [("Backing", 1.5, 3.), ("Steel", 3.5, 1.)]:
        m.part(mat, plate(0, 0, z, 487, 466, h, 14, .25), mat)
        m.collider(mat, (0, 0, z), (484, 463, h), mat)
    m.export(["One millimetre of stainless sheet bonded to rubber. The contact plane is uninterrupted.",
              ESTIMATES], [STEEL])


def thread():
    """A continuous right-hand 0.50 mm pitch helix with truncated crests and roots."""
    n = 32
    pitch = .5
    x = np.linspace(1.5, 9.5, 16*16+1)
    angle = 2*pi*np.arange(n)/n
    distance = np.abs((x[:, None]/pitch - angle/(2*pi)) % 1. - .5)
    radius = np.clip(1.554 - .866*distance, 1.205, 1.5)
    radius = np.minimum(radius, 1.13+9.5-x[:, None])
    points = np.column_stack((np.repeat(x, n), (radius*np.cos(angle)).ravel(), (radius*np.sin(angle)).ravel()))
    i = np.arange((len(x)-1)*n)
    j = i+1-n*(i%n == n-1)
    k = np.arange(1, n-1)
    caps = np.c_[k*0, k+1, k]
    faces = np.vstack([np.c_[i, j, i+n], np.c_[j, j+n, i+n], caps, caps[:, ::-1]+n*(len(x)-1)])
    return Manifold(Mesh64(points, faces.astype(np.uint64)))


def screw():
    m = Model("cap_screw", "Fastener")
    m.material("A2", rgb("c1c3c5"), .46, .93, 7900., (.41, .30), .07)
    m.finish(["A2"], tile_mm=11, pattern="brushed")
    # Cap centre is the pickup reference, X follows the axis into the thread.
    head = lathe([(0, -1.5), (2.46, -1.5), (2.75, -1.21), (2.75, 1.4),
                  (2.65, 1.5), (0, 1.5)], 56)
    recess = disk(0, 0, -.98, 1.25/cos(pi/6), 1.96, 6)
    m.part("Head", (head-recess).rotate((0, 90, 0)), "A2")
    m.part("Thread", thread(), "A2")
    smooth_turns(m, "Head", "Thread")
    m.convex_collider("Head", head.rotate((0, 90, 0)), "A2", cook_scale=32.)
    m.convex_collider("Shank", shaft(5.5, 0, 0, 1.50, 8.), "A2", cook_scale=32.)
    m.export(["M3 × 8 socket cap fastener, 5.5 × 3 mm head and a 2.5 mm hex socket.",
              "The contact hull spans the thread crests and the socket opening. No driver is inserted.",
              ESTIMATES], REFERENCES)


def dish():
    m = Model("parts_cup", "Dish")
    m.material("Silicone", rgb("ef7028"), .48, 0., 1120., (1.02, .76), .02)
    m.material("Rubber", rgb("383b40"), .79, 0., 940., (.87, .68), .03)
    m.finish(["Silicone", "Rubber"], tile_mm=55)
    shell = lathe([(0, 0), (37, 0), (39, 2), (39, 23), (38, 24), (36, 24),
                   (35, 23), (35, 3), (0, 3)])
    m.part("Dish", shell, "Silicone")
    m.part("Liner", disk(0, 0, 3.9, 34.9, 1.8), "Rubber")
    smooth_turns(m, "Dish", "Liner")
    m.convex_collider("Foot", disk(0, 0, 1.5, 38., 3.), "Silicone")
    m.convex_collider("Liner", disk(0, 0, 3.9, 35., 1.8), "Rubber")
    annular_contacts(m, "Wall", 35., 39., 3., 24., "Silicone", n=24)
    for i in (0, 1):
        m.detail(f"Grip{i}", lathe([(39, 12+3*i), (39.5, 12+3*i), (39.5, 13+3*i),
                                      (39, 13+3*i)]), "Silicone")
    m.export(["Open soft parts dish with a fitted rubber liner.", ESTIMATES], REFERENCES[:1])


def penlight():
    m = Model("inspection_torch", "Flashlight")
    m.material("Alloy", rgb("2e3439"), .34, .65, 1350., (.65, .45))
    m.material("Grip", rgb("222328"), .64, 0., 1110., (.9, .71))
    m.coating("Button", rgb("fd7b29"), .46)
    m.coating("Rim", rgb("c6c7c9"), .18, .89)
    m.coating("Ink", rgb("e2e0d9"), .49)
    led = m.coating("Lamp", (.95, .98, 1.), .16)
    led.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(5., 5., 5.))
    m.finish(["Grip", "Alloy"], tile_mm=32)
    # Flat faces of the octagons keep the beam level after the light is set down.
    for name, x, length in (("Tail", -48., 16.), ("Bezel", 44., 24.)):
        block = disk(0, 0, 0, 15/cos(pi/8), length, 8).rotate((0, 0, 22.5))
        block = block.rotate((0, 90, 0)).translate((x, 0, 0))
        m.part(name, block, "Alloy")
        m.convex_collider(name, block, "Alloy")
    m.part("Grip", shaft(-4., 0, 0, 12.3, 72.), "Grip")
    m.convex_collider("Grip", shaft(-4., 0, 0, 12.55, 72.), "Grip")
    smooth_turns(m, "Grip")
    for i, x in enumerate((-50., -44., 35., 39., 43., 47.)):
        band = disk(0, 0, 0, 15.24/cos(pi/8), 1., 8).rotate((0, 0, 22.5))
        m.detail(f"Rib{i}", band.rotate((0, 90, 0)).translate((x, 0, 0)), "Alloy")
    m.detail("Grooves", union(shaft(x, 0, 0, 12.59, .71) for x in range(-36, 17, 3)), "Grip")
    m.detail("Switch", disk(24, 0, 12.6, 5.7, 2.7), "Button")
    m.detail("On", disk(24, 0, 14., 2.2, .18)-disk(24, 0, 14., 1.65, 1.), "Ink")
    m.detail("Stamp", text_solid("L8", 6., .1).translate((-48, 0, 15)), "Ink")
    m.detail("Gasket", shaft(56.4, 0, 0, 14.2, .8), "Grip")
    m.detail("Polish", shaft(57.1, 0, 0, 13.4, .6), "Rim")
    m.detail("Recess", shaft(57.5, 0, 0, 11.8, .22), "Alloy")
    m.detail("LED", shaft(57.8, 0, 0, 5.2, .39), "Lamp")
    m.detail("Boot", shaft(-56.5, 0, 0, 11.4, 1.), "Grip")
    m.detail("Button", shaft(-57.2, 0, 0, 7., .6), "Button")
    m.export(["Battery and optics included in effective bulk density. The two octagonal ends have 30 mm flats.",
              "Continuous low setting. A 3.1 mm emitter and a soft 33 degree half-cone approximate the reflector. "
              "Beam spread covers the work surface under the nearest fastener at the demonstration height.",
              ESTIMATES], [ALUMINIUM])
    stage = Usd.Stage.Open(str(m.path/"object.usda"))
    light = UsdLux.DiskLight.Define(stage, stage.GetDefaultPrim().GetPath().AppendChild("Beam"))
    light.AddTranslateOp().Set((.0583, 0, 0))
    light.AddRotateYOp().Set(-90.)
    light.CreateRadiusAttr(.00155)
    radiance(light, 5.1e6, 5500, visible=False)
    shaping = UsdLux.ShapingAPI.Apply(light.GetPrim())
    shaping.CreateShapingConeAngleAttr(33.)
    shaping.CreateShapingConeSoftnessAttr(.5)
    stage.GetRootLayer().Save()


def build():
    work_pad()
    screw()
    dish()
    penlight()


if __name__ == "__main__":
    build()
