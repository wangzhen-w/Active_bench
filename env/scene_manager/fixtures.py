"""Mount a complete ceiling fixture without changing its physical size."""

import math
from typing import NamedTuple


class Fixture(NamedTuple):
    center: tuple  # centre of its top face in the rig's authored coordinates
    width: float
    depth: float
    room_frame: object  # inherited transform for rigs that contribute prims under Room


def measure_fixture(path):
    from pxr import Usd, UsdGeom

    stage = Usd.Stage.Open(str(path))
    root = stage.GetDefaultPrim()
    bounds = UsdGeom.BBoxCache(0, ["default", "render"]).ComputeWorldBound(root).ComputeAlignedRange()
    if bounds.IsEmpty():
        raise ValueError(f"Ceiling fixture {path} has no measurable bounds.")
    center, size = bounds.GetMidpoint(), bounds.GetSize()
    room = root.GetChild("Room")
    frame = UsdGeom.XformCache().GetLocalToWorldTransform(room) if room else None
    return Fixture((center[0], center[1], bounds.GetMax()[2]), size[0], size[1], frame)


def fitting_angle(fixture, span):
    """Yaw in degrees at which the rig's rectangular footprint fits the mounting area."""
    a, b = fixture.width, fixture.depth
    w, h = span
    # Between 0 and 90 degrees each projected extent is concave. Their larger
    # normalized value is minimized at an endpoint or at their crossing.
    balanced = math.atan2(h * a - w * b, w * a - h * b) % math.pi
    for angle in (0.0, math.pi / 2, balanced):
        if 0 <= angle <= math.pi / 2:
            c, s = math.cos(angle), math.sin(angle)
            if a * c + b * s <= w + 1e-6 and a * s + b * c <= h + 1e-6:
                return math.degrees(angle)
    return None


def mounting_transform(room_root, path):
    """Keep a rig at its authored position when it already fits, otherwise align its top to the mount."""
    from pxr import Gf, UsdGeom

    fixture = measure_fixture(path)
    mount = room_root.GetAttribute("activeBench:ceilingMount").Get()
    span = room_root.GetAttribute("activeBench:ceilingSpan").Get()
    angle = fitting_angle(fixture, span)
    if angle is None:
        raise ValueError(f"{path.stem} will not fit the ceiling of {room_root.GetStage().GetRootLayer().realPath}.")
    frame = UsdGeom.XformCache().GetLocalToWorldTransform(room_root.GetChild("Room"))
    x, y, z = fixture.center
    # Original flush mounts can be recessed a few millimetres. Preserve existing
    # prim paths so saved layout layers can still address the room's native lamps.
    if (angle == 0 and abs(z - mount[2]) <= 0.01
            and 2 * abs(x - mount[0]) + fixture.width <= span[0]
            and 2 * abs(y - mount[1]) + fixture.depth <= span[1]
            and (fixture.room_frame is None or Gf.IsClose(frame, fixture.room_frame, 1e-6))):
        return None
    shift = Gf.Matrix4d().SetTranslate(-Gf.Vec3d(*fixture.center))
    rotate = Gf.Matrix4d().SetRotate(Gf.Rotation(Gf.Vec3d.ZAxis(), angle))
    return shift * rotate * Gf.Matrix4d().SetTranslate(Gf.Vec3d(mount))
