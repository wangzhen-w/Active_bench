"""Matched hen eggs with a passive internal spin response and a glazed breakfast cup."""

from math import asin, cos, degrees, pi, sin, sqrt

from manifold3d import Manifold
import numpy as np
from PIL import ImageDraw, ImageFont
from pxr import Gf, Usd, UsdGeom, UsdPhysics

from .craft import ESTIMATES, disk, lathe, rgb, smooth_turns
from .instrument_parts import Assembly
from .model import Model, _physx, save_product

NOTES = [
    ESTIMATES,
    "58 by 44 mm two-half-ellipsoid egg. Effective density combines yolk, white and shell.",
    "An inscribed spherical core turns freely under viscous drag in a raw egg. It co-rotates "
    "with the exterior when cooked. This approximates angular momentum storage, not slosh or breakage.",
    "The drag coefficient is an estimate for a sub-second spin test, not fitted to one egg.",
]
SOURCES = [
    "https://www.jpl.nasa.gov/edu/resources/lesson-plan/planetary-egg-wobble-and-newtons-first-law/",
    "https://arxiv.org/abs/2202.10243",
]
BROAD, TIP, RADIUS, CORE = 27., 31., 22., 21.25


def axial_bias():
    # Integrate the piecewise linear profile used for the mesh. The 3/8 limit
    # for a continuous half-ellipsoid leaves a small rolling torque after meshing.
    t = np.linspace(0., pi/2, 33)
    a, b = np.cos(t[:-1]), np.cos(t[1:])
    u, v = np.sin(t[:-1]), np.sin(t[1:])
    volume = (v-u) * (a*a+a*b+b*b)/3.
    moment = (v-u) * ((3*u+v)*a*a + (2*u+2*v)*a*b + (u+3*v)*b*b)/12.
    return (TIP-BROAD)*moment.sum()/volume.sum()


BIAS = axial_bias()


def ball_radius(a, centre):
    """Radius of the inscribed sphere tangent to the ellipsoid at this axial centre."""
    return RADIUS * sqrt(1. - (centre + BIAS)**2/(a*a-RADIUS**2))


def ball(m, name, xyz, radius, material):
    sphere = UsdGeom.Sphere.Define(m.geometry, m._path("", "Collision", name))
    sphere.CreateRadiusAttr(radius/1000)
    sphere.AddTranslateOp().Set(Gf.Vec3d(*(np.asarray(xyz)*.001)))
    m._bind(sphere.GetPrim(), material, True)


def egg():
    from matplotlib import get_data_path
    from pathlib import Path

    # At rest the table normal runs through the COM. Put an analytic sphere at that
    # contact to avoid the flat spots and spurious yaw friction of a coarse convex hull.
    rho = ball_radius(TIP, 0.)
    tilt = asin(RADIUS**2 * BIAS / ((TIP**2 - RADIUS**2) * rho))
    profile = [(RADIUS*cos(t), (BROAD if t < 0 else TIP)*sin(t)-BIAS)
               for t in np.linspace(-pi/2, pi/2, 65)]
    shape = lathe(profile, 80).rotate((0., 90.+degrees(tilt), 0.))
    sphere = Manifold.sphere(CORE, 64)
    shell = Model("breakfast_egg/Shell", "Shell")
    shell.material("Tan", rgb("dca875"), .52, 0., 1040, (.44, .35), .035)
    shell.finish(["Tan"], tile_mm=68, pattern="glaze")
    # Identical packing stamps make shell rotation easy to track from above.
    draw = ImageDraw.Draw(shell.textures["basecolor_Tan.png"])
    font = Path(get_data_path()) / "fonts/ttf/DejaVuSans-Bold.ttf"
    draw.text((243, 248), "A • 07", font=ImageFont.truetype(str(font), 45),
              fill="#9c342b", anchor="mm")
    shell.part("Egg", shape-sphere, "Tan", uv=lambda pts: pts[:, :2]/68 + .5)
    smooth_turns(shell, "Egg")
    shoulder = -BIAS * (1 + sqrt((BROAD**2-RADIUS**2)/(TIP**2-RADIUS**2)))
    centres = [*np.linspace(RADIUS**2/BROAD-BROAD-BIAS, shoulder, 5),
               *np.linspace(0., TIP-RADIUS**2/TIP-BIAS, 6)]
    for i, x in enumerate(centres):
        r = ball_radius(BROAD if x < -BIAS else TIP, x)
        ball(shell, f"Surface{i}", (x*cos(tilt), 0., -x*sin(tilt)), r, "Tan")
    shell.frame("Tip", (TIP-BIAS)*np.array([cos(tilt), 0., -sin(tilt)]))
    shell.export([*NOTES, "Contact uses eleven tangent spheres along the tilted major axis."], SOURCES)
    inside = Model("breakfast_egg/Inside", "Inside")
    inside.material("Contents", rgb("f1b644"), .65, 0., 1040, (.35, .28))
    inside.finish(["Contents"], tile_mm=34)
    inside.part("Contents", sphere, "Contents")
    ball(inside, "Core", (0, 0, 0), CORE, "Contents")
    inside.export(NOTES, SOURCES)

    m = Assembly("breakfast_egg", "Egg")
    outer, core = m.body("Shell"), m.body("Inside")
    # Keep a resting egg reporting contacts even if it is never touched.
    _physx(outer, "RigidBody", linearDamping=.65, angularDamping=1.25, sleepThreshold=0.)
    _physx(core, "RigidBody", angularDamping=0., sleepThreshold=0.)
    coupling = UsdPhysics.Joint.Define(m.stage, "/Egg/Coupling")
    coupling.CreateBody0Rel().SetTargets([outer.GetPath()])
    coupling.CreateBody1Rel().SetTargets([core.GetPath()])
    coupling.CreateCollisionEnabledAttr(False)
    for axis in "XYZ":
        translation = UsdPhysics.LimitAPI.Apply(coupling.GetPrim(), "trans"+axis)
        translation.CreateLowAttr(1.)
        translation.CreateHighAttr(-1.)
    variants = m.root.GetVariantSets().AddVariantSet("Contents")
    for kind in ("Liquid", "Solid"):
        variants.AddVariant(kind)
        variants.SetVariantSelection(kind)
        with variants.GetVariantEditContext():
            for axis in "XYZ":
                if kind == "Solid":
                    lock = UsdPhysics.LimitAPI.Apply(coupling.GetPrim(), "rot"+axis)
                    lock.CreateLowAttr(1.)
                    lock.CreateHighAttr(-1.)
                else:
                    # I_core ~ 7.6e-6 kg m², giving a spin-down constant ~0.23 s
                    # while the shell is held. USD specifies angular gains per degree.
                    drag = UsdPhysics.DriveAPI.Apply(coupling.GetPrim(), "rot"+axis)
                    drag.CreateTypeAttr("force")
                    drag.CreateStiffnessAttr(0.)
                    drag.CreateDampingAttr(3.3e-5*pi/180.)
    save_product(m.stage, m.directory, NOTES, SOURCES, {"links": ["Shell", "Inside"]})


def cup():
    m = Model("stoneware_egg_cup", "EggCup")
    for name, colour in [("Blue", "15567d"), ("Cream", "f4e5c6")]:
        m.material(name, rgb(colour), .24, 0., 2200, (.5, .36), .05)
    m.finish(["Blue", "Cream"], tile_mm=56, pattern="glaze")
    m.gloss(["Blue", "Cream"], roughness=.14)
    # Turn the inside of the bowl as well as the foot. The egg seats on the
    # steep upper band. Keep the same taper on the sector collision shapes.
    profile = [(0, 0), (29, 0), (30, .9), (30, 3), (28, 4.5), (20, 6), (14, 8),
               (10, 11), (9, 15), (9, 23), (10, 26), (14, 30), (17, 32),
               (21, 36), (24, 42), (26, 50), (27.4, 61), (27.6, 65),
               (27, 66.4), (25.5, 67), (21.8, 67), (20.42, 66),
               (9.92, 41), (0., 41)]
    body = lathe(profile, 96)
    stripe = disk(0, 0, 65.9, 34, 5) + disk(0, 0, 60., 34, 1.35) + disk(0, 0, 3.2, 34, 1.1)
    cream, blue = body.split(stripe)
    m.part("Rim", cream, "Cream")
    m.part("Body", blue, "Blue")
    smooth_turns(m, "Body", "Rim")
    for i, (z0, z1) in enumerate(zip((0, 11, 24), (11, 24, 41))):
        m.convex_collider(f"Foot{i}", body ^ disk(0, 0, .5*(z0+z1), 32, z1-z0), "Blue")
    for i in range(24):
        wedge = Manifold.cube((32, 32, 30)).rotate((0, 0, -45)).translate((0, 0, 41.01))
        wedge = wedge ^ Manifold.cube((40, 40, 30)).rotate((0, 0, -82.5)).translate((0, 0, 41.01))
        wedge = wedge ^ Manifold.cube((40, 40, 30)).rotate((0, 0, -7.5)).translate((0, 0, 41.01))
        m.convex_collider(f"Bowl{i}", body ^ wedge.rotate((0, 0, 15*i)), "Blue")
    m.frame("Seat", (0., 0., 78.))
    m.export([ESTIMATES, "Wheel-thrown stoneware estimate. Twenty-four collision sectors leave the bowl open."], [])


def build():
    egg()
    cup()


if __name__ == "__main__":
    build()
