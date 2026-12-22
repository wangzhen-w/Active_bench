"""Small fixed service lines, leads and shaped metal stock in millimetres."""

from manifold3d import Manifold, Mesh
import numpy as np
from scipy.interpolate import CubicSpline


def tube(points, radius, *, steps=48, sides=12):
    """Sweep a circular section along a smooth centre line with parallel-transported axes."""
    knots = np.asarray(points, dtype=float)
    distance = np.r_[0., np.cumsum(np.linalg.norm(np.diff(knots, axis=0), axis=1))]
    curve = CubicSpline(distance, knots, bc_type="natural")
    t = np.linspace(0., distance[-1], steps+1)
    centres, tangent = curve(t), curve(t, 1)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    u = np.eye(3)[np.argmin(np.abs(tangent[0]))]
    ring = np.arange(sides)
    angles = ring[:, None] * (2*np.pi/sides)
    vertices, faces = [], []
    for i, (centre, axis) in enumerate(zip(centres, tangent)):
        u = u - np.dot(u, axis)*axis
        u /= np.linalg.norm(u)
        v = np.cross(axis, u)
        vertices.append(centre + radius*(u*np.cos(angles) + v*np.sin(angles)))
        if i:
            a = ring + (i-1)*sides
            b = np.roll(a, -1)
            faces.extend([np.column_stack((a, b, b+sides)), np.column_stack((a, b+sides, a+sides))])
    end = [(0, j, j+1) for j in range(1, sides-1)]
    faces.extend([np.fliplr(end), np.asarray(end) + steps*sides])
    return Manifold(Mesh(np.vstack(vertices).astype("float32"), np.vstack(faces).astype("uint32")))
