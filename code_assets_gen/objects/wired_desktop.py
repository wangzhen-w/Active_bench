"""Free USB cabling for the mouse, keyboard and webcam on a working desktop."""

from itertools import permutations

import numpy as np
from pxr import Gf, UsdGeom, UsdPhysics
from scipy.interpolate import CubicSpline
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation

from . import desktop_devices as devices
from . import desktop_service as service
from .desktop_display import display, soundbar
from .desktop_devices import FOLDER, NOTES, PITCH, SOURCES
from .instrument_parts import Assembly
from .model import _quat


# Millimetres at the underside of each product. The user sits towards -X.
CASE = (-72., 266., 0.)
KEYBOARD = (-325., -116., 0.)
DISPLAY = (-23., -116., 0.)
# Both skids rest on the front of the monitor base, with the volume wheel in reach.
SPEAKER = np.add(DISPLAY, (14., 0., 9.))
GROMMET = (339., 288., 0.)
OUTLETS = {
    "M": ("Mouse", (-188., -306., 0.), 10.),
    "K": ("Gland", np.add(KEYBOARD, (51.5, 0., 6.)), 0.),
    "W": ("Webcam", np.add(DISPLAY, (42., 0., 321.5)), 0.),
}
CABLE_LENGTHS = {"M": 57, "K": 47, "W": 60}
PANEL_TILT = Rotation.from_euler("y", 9., degrees=True).as_matrix()
DOWN = Rotation.from_euler("y", 90., degrees=True).as_matrix()
FORWARD = np.eye(3)


def _rotation(yaw):
    return Rotation.from_euler("z", yaw, degrees=True).as_matrix()


def _guides(i, device):
    side = i-1
    # The mouse lead arcs over the keyboard lead and around the monitor
    # base. The longer camera lead climbs behind the screen.
    if device == "M":
        return [(84+4*side, 253+26*side, 103), (106+2*side, 219+17*side, 99),
                (95+4*side, 165+7*side, 65), (59+12*side, 124+12*side, 35),
                (-55, 80, 21), (-118, 39, 15), (-156, -58, 9),
                (-137, -177, 3), (-86, -234, 3), (-80, -263, 3)]
    if device == "K":
        return [(78+2*side, 251+26*side, 90), (90+3*side, 205+21*side, 43),
                (93+7*side, 160+17*side, 15), (59+12*side, 124+12*side, 5),
                (-85, 81, 2.4), (-179, -17, 2.4), (-207, -92, 2.4)]
    return [(94+7*side, 265+26*side, 88), (136+11*side, 238+26*side, 39),
            (150+8*side, 172, 27), (170, 95, 23), (203, 49, 3.2),
            (222, -23, 31), (195, -104, 177), (155, -125, 300), (109, -129, 347)]


def _route(nodes, first, last, count, *, device=None):
    """Fit equal-length links, trading off guide error, curvature and initial clearance."""
    pitch = PITCH if device else service.PITCH
    radius = devices.RADIUS if device else service.RADIUS
    arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(nodes, axis=0), axis=1))]
    curve = CubicSpline(arc, nodes, bc_type=((1, first), (1, last)))
    guess = curve(np.linspace(0, arc[-1], count+1)[1:-1])
    weight = np.ones_like(guess)
    weight[:, 2] = 3.
    weight[:11, :2] = 2.
    # Weight the guides near crossings and the monitor base more heavily.
    # No guide remains in the simulation once the cables settle.
    gx, gy = guess[:, :2].T
    if device == "M":
        weight[(gx < -20.) & (gy > -55.)] = (7., 6., 10.)
        weight[:11, 2] = 16.
        weight[(gy < -143.) & (gy > -206.), 0] = 4.
    if device == "K":
        weight[(gy > -35.) & (gx < 0.)] = (2., 2., 7.)
    bend = np.full((count+1, 1), 58.)
    bend[[0, -1]] *= 2.4
    bend[[1, -2]] *= 1.65
    bend[[2, -3]] *= 1.3

    def pts(x):
        return np.vstack((nodes[0], x.reshape(-1, 3), nodes[-1]))

    def objective(x):
        p = pts(x)
        d = np.vstack((pitch*first, np.diff(p, axis=0), pitch*last))
        b = np.diff(d, axis=0)
        error = p[1:-1]-guess
        short = np.minimum(0., p[1:-1, 2]-radius-.85)
        total = (weight*error**2).sum() + (bend*b**2).sum() + 600*short@short
        jac = 2*(weight*error+np.diff(b*bend, n=2, axis=0))
        jac[:, 2] += 1200*short
        return total, jac.ravel()

    idx = np.arange(count-1)

    def lengths(x):
        return (np.diff(pts(x), axis=0)**2).sum(axis=1)-pitch**2

    def jac(x):
        mat = np.zeros((count, count-1, 3))
        delta = np.diff(pts(x), axis=0)
        mat[idx, idx] = 2*delta[:-1]
        mat[idx+1, idx] = -2*delta[1:]
        return mat.reshape(count, -1)

    result = minimize(objective, guess.ravel(), method="SLSQP", jac=True, tol=1.e-7,
                      options={"maxiter": 240}, constraints={"type": "eq", "fun": lengths, "jac": jac})
    if not result.success:
        raise ValueError(result.message)
    return pts(result.x)


def _joint(stage, first, second, a, b=(0., 0., 0.), *, fixed=False, name="Flex", stiffness=1.):
    cls = UsdPhysics.FixedJoint if fixed else UsdPhysics.Joint
    joint = cls.Define(stage, second.GetPath().AppendChild("Collar" if fixed else name))
    joint.CreateBody0Rel().SetTargets([first.GetPath()])
    joint.CreateBody1Rel().SetTargets([second.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*(np.asarray(a)*.001)))
    joint.CreateLocalPos1Attr(Gf.Vec3f(*(np.asarray(b)*.001)))
    joint.CreateCollisionEnabledAttr(False)
    if not fixed:
        for axis in "XYZ":
            lock = UsdPhysics.LimitAPI.Apply(joint.GetPrim(), "trans"+axis)
            lock.CreateLowAttr(1.)
            lock.CreateHighAttr(-1.)
        # Twist is softer than bending. Bend drives use k = EI / pitch
        # in N m/rad and viscous damping in N m s/rad, converted to USD
        # degrees. Both are estimates from simulation, not measured gains.
        for axis in "XYZ":
            angle = 36. if axis == "X" else 19.
            limit = UsdPhysics.LimitAPI.Apply(joint.GetPrim(), "rot"+axis)
            limit.CreateLowAttr(-angle)
            limit.CreateHighAttr(angle)
            if axis == "X":
                k, c = .00065, .000015
            else:
                k, c = .0064*stiffness, .000058*stiffness
            spring = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "rot"+axis)
            spring.CreateTypeAttr("force")
            spring.CreateTargetPositionAttr(0.)
            spring.CreateStiffnessAttr(k*np.pi/180)
            spring.CreateDampingAttr(c*np.pi/180)
    return joint


def _point(prim, name="Outlet"):
    return 1000*np.array(UsdGeom.Xformable(prim.GetChild(name)).GetLocalTransformation())[3, :3]


def _place(assembly, name, xyz, yaw=0., source=None):
    body = assembly.body(name, xyz, source)
    if yaw:
        UsdGeom.XformCommonAPI(body).SetRotate(Gf.Vec3f(0., 0., yaw))
    return body


def _material_frames(route, start, end):
    """Parallel transport the cable section, spreading any end twist over its length."""
    tangents = np.diff(route, axis=0)
    tangents /= np.linalg.norm(tangents, axis=1, keepdims=True)
    frame, frames = start, []
    for tangent in np.vstack((tangents, end[:, 0])):
        axis = np.cross(frame[:, 0], tangent)
        q = np.r_[axis, 1.+frame[:, 0]@tangent]
        frame = Rotation.from_quat(q).as_matrix() @ frame
        frames.append(frame)
    roll = Rotation.from_matrix(frame.T @ end).as_rotvec()[0]
    twist = Rotation.from_euler("x", np.linspace(0., roll, len(frames)+1)[1:-1])
    return Rotation.from_matrix(np.asarray(frames[:-1]) @ twist.as_matrix()).as_euler("xyz", degrees=True)


def _wire(assembly, prefix, plug, device, route, *, start=FORWARD, end=None, inlet="Outlet", outlet="Outlet"):
    parent, local = plug, _point(plug, outlet)
    pitch, source, stiffness = (PITCH, "Lead", 1.) if inlet == "Outlet" else (service.PITCH, "Cord", 2.)
    end = _rotation(180.) if end is None else end
    # End frames are body-local. The mouse outlet follows the yaw of its shell.
    basis = np.array(UsdGeom.Xformable(device).GetLocalTransformation())[:3, :3].T
    frames = _material_frames(route, start, basis @ end)
    # Grade the bending resistance out from each moulded strain relief.
    for j, angles in enumerate(frames):
        link = assembly.body(f"{prefix}_{j:02}", route[j], source)
        UsdGeom.XformCommonAPI(link).SetRotate(Gf.Vec3f(*angles))
        relief = (1.8, 1.4, 1.15, 1.)[min(j, len(frames)-j, 3)]
        joint = _joint(assembly.stage, parent, link, local, stiffness=stiffness*relief)
        if j == 0:
            joint.CreateLocalRot0Attr(_quat(start))
        parent, local = link, (pitch, 0., 0.)
    joint = _joint(assembly.stage, parent, device, local, _point(device, inlet),
                   name=inlet+"Flex", stiffness=1.8*stiffness)
    joint.CreateLocalRot1Attr(_quat(end))


def _services(assembly, pc, monitor):
    """Beneath the removable row, a downturned DC and video plug feed separate cables."""
    def mounted(name, xyz):
        body = _place(assembly, name, np.add(CASE, xyz))
        _joint(assembly.stage, pc, body, xyz, fixed=True)
        return body

    mounted("Fascia", (-70., 0., 0.))
    power = mounted("PowerElbow", (69.3, -29., 80.))
    video = mounted("VideoElbow", (69.3, 0., 80.))
    hole = _place(assembly, "Grommet", GROMMET)
    pc_power = CASE + np.array([69.3, -29., 80.]) + _point(power)
    pc_video = CASE + np.array([69.3, 0., 80.]) + _point(video)
    panel_video = DISPLAY + _point(monitor, "Video")
    panel_power = DISPLAY + _point(monitor, "Power")
    nodes = [pc_power, (12., 252., 16.), (57., 310., 3.), (179., 330., 3.),
             (277., 296., 3.), GROMMET + _point(hole, "PC")]
    line = _route(nodes, DOWN[:, 0], FORWARD[:, 0], 21)
    _wire(assembly, "CasePower", power, hole, line, start=DOWN, end=FORWARD, inlet="PC")
    nodes = [pc_video, (28., 269., 14.), (107., 247., 3.), (135., 150., 3.),
             (144., 54., 35.), (136., -4., 121.), (99., -15., 170.), panel_video]
    line = _route(nodes, DOWN[:, 0], -PANEL_TILT[:, 0], 30)
    _wire(assembly, "Video", video, monitor, line, start=DOWN, end=PANEL_TILT @ _rotation(180.), inlet="Video")
    nodes = [panel_power, (154., 44., 155.), (252., 113., 91.), (317., 202., 18.),
             GROMMET + _point(hole, "Screen")]
    line = _route(nodes, PANEL_TILT[:, 0], FORWARD[:, 1], 24)
    _wire(assembly, "ScreenPower", monitor, hole, line, start=PANEL_TILT, end=_rotation(90.), inlet="Screen", outlet="Power")


def assemble():
    assembly = Assembly(FOLDER, "Desktop")
    pc = _place(assembly, "PC", CASE, source="../mini_pc")
    keyboard = _place(assembly, "Keyboard", KEYBOARD, source="../compact_keyboard")
    peripherals = {key: _place(assembly, *pose) for key, pose in OUTLETS.items()}
    _joint(assembly.stage, keyboard, peripherals["K"], (51.5, 0., 6.), fixed=True)
    monitor = _place(assembly, "Display", DISPLAY)
    _place(assembly, "Soundbar", SPEAKER)
    _joint(assembly.stage, monitor, peripherals["W"], np.subtract(OUTLETS["W"][1], DISPLAY), fixed=True)
    _services(assembly, pc, monitor)

    plugs, routes = [], {}
    for i, y in enumerate((-26., 0., 26.)):
        # Tip at -36 mm, 9.9 mm inside the 10.3 mm pocket. There is no joint
        # to the case. Its retaining leaves bear directly on the shield.
        centre = np.add(CASE, (70+36-9.9, y, 103.92))
        plug = _place(assembly, f"Plug{i}", centre, source="Plug")
        plugs.append(plug)
        start = centre + _point(plug)
        for key, (_, pos, yaw) in OUTLETS.items():
            end = pos + _rotation(yaw) @ _point(peripherals[key])
            nodes = [start, *_guides(i, key), end]
            routes[i, key] = _route(nodes, FORWARD[:, 0], -_rotation(yaw)[:, 0], CABLE_LENGTHS[key], device=key)

    variants = assembly.root.GetVariantSets().AddVariantSet("connections")
    for order in permutations("MKW"):
        name = "".join(order)
        variants.AddVariant(name)
        variants.SetVariantSelection(name)
        with variants.GetVariantEditContext():
            for i, key in enumerate(order):
                _wire(assembly, f"Lead{i}", plugs[i], peripherals[key], routes[i, key])
    assembly.save([*NOTES, "Matching black overmoulds. Each USB-A shell is held by real socket contacts.",
                   "The wireless speaker rests on the monitor base, clear of the arc swept by the mouse cord.",
                   "Damped, bend- and twist-limited joints at both ends and every 14 mm along each USB lead.",
                   "Bending stiffness EI is estimated at 8.96e-5 N m^2 for USB and 2.43e-4 N m^2 for service cords.",
                   "Gains and damping are simulation estimates. The end joints are up to 1.8 times stiffer.",
                   "A 3.8 mm PVC cable with a 28.5 mm static bend radius served as a routing reference.",
                   "The grey video and supply cables use 19 mm links. Power leads enter a fixed desk grommet.",
                   "Non-target connectors, the front fascia and webcam clip are rigidly installed.",
                   "Contact pairs are disabled only between directly joined parts."],
                  [*SOURCES, "https://newnex.com/documents/USB2Thin.pdf"])


def build():
    display()
    soundbar()
    devices.mouse()
    devices.webcam()
    devices.gland()
    devices.lead()
    devices.plug()
    service.build()
    assemble()


if __name__ == "__main__":
    build()
