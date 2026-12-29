"""A desktop with three complete mechanical cable paths and six rear-panel wirings."""

from itertools import permutations

import numpy as np
from pxr import Gf, UsdGeom, UsdPhysics
from scipy.interpolate import CubicSpline
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation

from . import desktop_devices as devices
from .desktop_devices import FOLDER, NOTES, PITCH, SOURCES
from .instrument_parts import Assembly


# Millimetres, measured at the underside of each product.
CASE = (-76., 220., 0.)
YAW = -150.
KEYBOARD = (-280., -35., 0.)
OUTLETS = {"M": ("Mouse", (-180., -248., 0.), 18.),
           "K": ("Gland", np.add(KEYBOARD, (51.5, 0., 6.)), 0.),
           "W": ("Webcam", (16., -14., 0.), 0.)}

# Lay the slack around the three devices, leaving clearance where cables cross.
# Only the initial conditions are specified. Nothing guides the cables in play.
ROUTES = {
    "M": (35, [(-160, 54, 11), (-102, -34, 3.2), (-61, -161, 3.4), (-77, -206, 4.3)]),
    "K": (31, [(-178, 41, 44), (-84, -3, 26), (-121, -63, 21), (-175, -36, 3)]),
    "W": (38, [(-132, 89, 3), (-61, 88, 3.5), (37, 82, 3.5), (93, 39, 4), (82, -13, 22)]),
}


def _rotation(yaw):
    return Rotation.from_euler("z", yaw, degrees=True).as_matrix()


def _route(start, end, key):
    """Fit fixed-length links to a loose bend without axial pre-load."""
    count, turns = ROUTES[key]
    first = _rotation(YAW)[:, 0]
    last = -_rotation(OUTLETS[key][2])[:, 0]
    guides = np.array([start, start+[-25, -24, -19], start+[-33 if key == "K" else -25, -50, -82 if key == "W" else -50],
                       *turns, end])
    arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(guides, axis=0), axis=1))]
    line = CubicSpline(arc, guides, bc_type=((1, first), (1, last)))
    initial = line(np.linspace(0., arc[-1], count+1)[1:-1]).ravel()

    def points(v):
        return np.vstack((start, v.reshape(-1, 3), end))

    def cost(v):
        directions = np.vstack((PITCH*first, np.diff(points(v), axis=0), PITCH*last))
        bend = np.diff(directions, axis=0)
        low = np.minimum(v[2::3]-2.6, 0.)
        return np.sum((v-initial)**2) + 11*(np.sum(bend**2) + .5*np.sum(bend[[0, -1]]**2)) + 50*low@low

    def pitch_error(v):
        return np.linalg.norm(np.diff(points(v), axis=0), axis=1) - PITCH

    result = minimize(cost, initial, method="SLSQP", constraints={"type": "eq", "fun": pitch_error},
                      tol=1.e-6)
    if not result.success or max(abs(pitch_error(result.x))) > .001:
        raise ValueError(f"Unresolved cable length on {key}: {result.message}")
    return points(result.x)


def _joint(stage, first, second, a, b=(0, 0, 0), *, fixed=False):
    cls = UsdPhysics.FixedJoint if fixed else UsdPhysics.SphericalJoint
    joint = cls.Define(stage, second.GetPath().AppendChild("Collar" if fixed else "Flex"))
    joint.CreateBody0Rel().SetTargets([first.GetPath()])
    joint.CreateBody1Rel().SetTargets([second.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*(np.asarray(a)*.001)))
    joint.CreateLocalPos1Attr(Gf.Vec3f(*(np.asarray(b)*.001)))
    joint.CreateCollisionEnabledAttr(False)
    if not fixed:
        joint.CreateAxisAttr("X")
        joint.CreateConeAngle0LimitAttr(30.)
        joint.CreateConeAngle1LimitAttr(30.)
    return joint


def _outlet(prim):
    return 1000*np.array(UsdGeom.Xformable(prim.GetChild("Outlet")).GetLocalTransformation())[3, :3]


def _place(assembly, name, xyz, yaw=0., source=None):
    body = assembly.body(name, xyz, source)
    if yaw:
        UsdGeom.XformCommonAPI(body).SetRotate(Gf.Vec3f(0., 0., yaw))
    return body


def _wire(assembly, i, plug, device, route):
    parent, local = plug, _outlet(plug)
    for j, (a, b) in enumerate(zip(route, route[1:])):
        link = assembly.body(f"Lead{i}_{j:02}", a, "Lead")
        x, y, z = b-a
        pitch, yaw = np.degrees([-np.arctan2(z, np.hypot(x, y)), np.arctan2(y, x)])
        UsdGeom.XformCommonAPI(link).SetRotate(Gf.Vec3f(0., float(pitch), float(yaw)))
        _joint(assembly.stage, parent, link, local)
        parent, local = link, (PITCH, 0., 0.)
    joint = _joint(assembly.stage, parent, device, local, _outlet(device))
    joint.CreateLocalRot1Attr(Gf.Quatf(0., 0., 0., 1.))


def assemble():
    assembly = Assembly(FOLDER, "Desktop")
    _place(assembly, "PC", CASE, YAW, "../mini_pc")
    keyboard = _place(assembly, "Keyboard", KEYBOARD, source="../compact_keyboard")
    devices = {key: _place(assembly, *pose) for key, pose in OUTLETS.items()}
    _joint(assembly.stage, keyboard, devices["K"], (51.5, 0., 6.), fixed=True)

    plugs, routes = [], {}
    for i, y in enumerate((-26., 0., 26.)):
        # Tip at -36 mm, 9.9 mm inside the 10.3 mm pocket. There is no joint
        # to the case. Its retaining leaves bear directly on the shield.
        centre = CASE + _rotation(YAW) @ [70+36-9.9, y, 103.92]
        plug = _place(assembly, f"Plug{i}", centre, YAW, "Plug")
        plugs.append(plug)
        start = centre + _rotation(YAW) @ _outlet(plug)
        for key, (_, pos, yaw) in OUTLETS.items():
            end = pos + _rotation(yaw) @ _outlet(devices[key])
            routes[i, key] = _route(start, end, key)

    variants = assembly.root.GetVariantSets().AddVariantSet("connections")
    for order in permutations("MKW"):
        name = "".join(order)
        variants.AddVariant(name)
        variants.SetVariantSelection(name)
        with variants.GetVariantEditContext():
            for i, key in enumerate(order):
                _wire(assembly, i, plugs[i], devices[key], routes[i, key])
    assembly.save([*NOTES, "Matching black overmoulds. Each USB-A shell is held by real socket contacts.",
                   "14 mm jacket links are joined by bend-limited ball joints, including both cable ends.",
                   "Strain reliefs and the camera clip are treated as rigid. All other wire pairs can collide."],
                  SOURCES)


def build():
    devices.mouse()
    devices.webcam()
    devices.gland()
    devices.lead()
    devices.plug()
    assemble()


if __name__ == "__main__":
    build()
