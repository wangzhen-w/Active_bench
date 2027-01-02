"""Read a kink in a travelling reflection and surround the ding with an open ring."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.transfer_task import TransferLimits, TransferTask, WorkstationConfig, arrange, tilt_deg


class DentLimits(TransferLimits):
    radius_mm: PositiveFloat


class DoorConfig(WorkstationConfig):
    assets = {"Door": "door_station", "Ring": "dent_ring"}
    success: DentLimits


def dent(seed):
    """Centre, radii and depth of a small smooth impression in millimetres."""
    return (sample_uniform(seed, "ding.x", -82, 53), sample_uniform(seed, "ding.y", -132, 132),
            sample_uniform(seed, "ding.width", 10., 14.), sample_uniform(seed, "ding.length", 11., 16.),
            sample_uniform(seed, "ding.depth", 1.3, 2.1))


def press_skin(door, shape):
    """Move paint and contact triangles together, including the change to their optical normals."""
    from pxr import UsdGeom, Vt

    surface = UsdGeom.Mesh(door.GetChild("Visuals").GetChild("Skin"))
    pts = np.array(surface.GetPointsAttr().Get(), dtype=float)
    cx, cy, rx, ry, depth = shape
    delta = (pts[:, :2]*1000-[cx, cy]) / [rx, ry]
    d = depth*np.exp(-.5*np.square(delta).sum(axis=1))
    d[pts[:, 2] < .76] = 0.
    # Local tangent of the undamaged sheet under the rim. Use a neighbourhood
    # fit so the scoring height does not depend on the nearest vertex.
    xy = pts[:, :2]*1000-[cx, cy]
    mask = (pts[:, 2] > .76) & (np.linalg.norm(xy, axis=1) < 9.)
    a, b, h = np.linalg.lstsq(np.c_[xy[mask], np.ones(mask.sum())], pts[mask, 2]*1000, rcond=None)[0]
    normal = np.array([-a, -b, 1.])
    normal /= np.linalg.norm(normal)
    x = np.array([1., 0., a])
    x /= np.linalg.norm(x)
    frame = np.eye(4)
    frame[:3, :3] = np.column_stack((x, np.cross(normal, x), normal))
    frame[:3, 3] = np.array([cx, cy, h])*.001

    pts[:, 2] -= .001*d
    points = Vt.Vec3fArray.FromNumpy(pts.astype('float32'))
    contact = UsdGeom.Mesh(door.GetChild("Collision").GetChild("Skin"))
    for mesh in (surface, contact):
        mesh.GetPointsAttr().Set(points)
        mesh.GetExtentAttr().Set(mesh.ComputeExtent(points))
    gradient = d[:, None]*delta/[rx, ry]
    n = np.array(surface.GetNormalsAttr().Get())
    indices = np.array(surface.GetFaceVertexIndicesAttr().Get())
    n[:, :2] -= n[:, 2:]*gradient[indices]
    n /= np.linalg.norm(n, axis=1)[:, None]
    surface.GetNormalsAttr().Set(Vt.Vec3fArray.FromNumpy(n))
    return frame


class MarkDoorDent(TransferTask):
    Config = DoorConfig
    station, item = "Door", "Ring"
    station_mm = (1130, 1070, 1464)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        x, y = sample_xy(seed, "jig", 12, 17)
        door = self.objects["Door"]
        arrange(door, self.config.objects["Door"], dx_mm=x, dy_mm=y)
        self._spot = press_skin(door, dent(seed))
        side = sample_choice(seed, "ring.side", [-1, 1])
        dx, dy = sample_xy(seed, "ring", 10, 24)
        arrange(self.objects["Ring"], self.config.objects["Ring"], dx_mm=x+dx, dy_mm=y+side*243+dy)

    def placement(self, relative):
        goal = np.linalg.solve(self._spot, relative)
        error = float(np.linalg.norm(goal[:2, 3])*1000)
        height, tilt = float(goal[2, 3]*1000.), tilt_deg(goal)
        limits = self.config.success
        centred = error < limits.radius_mm
        flat = abs(height) < limits.height_mm and tilt < limits.tilt_deg
        return centred and flat, dict(centre_error_mm=error, height_mm=height, tilt_deg=tilt, encircled=centred)

    def play_once(self, p):
        p.look("left reflection")
        p.look("sweep right")
        p.look("place ring")
        side = "L" if p.pose("Ring")[1, 3] > 0. else "R"
        grip = p.rotation("y", -35) @ p.vertical(0)
        initial = p.pose("Ring")
        rot = initial[:3, :3] @ grip
        offset = initial[:3, :3] @ [-31, 0, 21]
        p.pick(side, "Ring", offset, rot, 42., 22.6, 113.)
        frame = p.fixture("Door", self._spot)
        # Turn the tab towards the working shoulder. The round opening has
        # no preferred yaw, so there is room to approach either half of the door.
        toward = frame[1, 3] + (300. if side == "R" else -300.)
        angle = np.degrees(np.arctan2(toward, frame[0, 3]+450.))
        frame[:3, :3] = frame[:3, :3] @ p.rotation("z", angle)
        above = frame[:3, 3] + frame[:3, :3] @ [-31, 0, 76]
        rot = frame[:3, :3] @ grip
        try:
            p.chains[side].solve(above, seed=p.current(side)[:6], rot=rot)
        except ValueError:
            # The opposite corner can lie beyond the fully extended elbow.
            # Approach a little lower and extend the last 24 mm on descent.
            above = frame[:3, 3] + frame[:3, :3] @ [-55, 0, 60]
        p.move(side, above, rot=rot, t=2.16, linear=True, wait=.24, tag="carry ring")
        p.guide(side, "Ring", frame, (0, 0, 7), 1.04, "lower ring")
        p.guide(side, "Ring", frame, (0, 0, .6), .52, "surround dent")
        p.grip(side, 42., t=.36, wait=.28, tag="release ring")
        p.move(side, above, rot=rot, t=.92, linear=True, tag="clear ring")
        p.home(side, t=2.44)
        # Revisit the part of the sweep where the stripes crossed the opening.
        y = frame[1, 3]
        if abs(y) > 26.:
            side = "left" if y > 0 else "right"
            p.look(("inspect " if abs(y) > 82. else "inspect inner ") + side)
        p.hold(.64, tag="verify ring")
