"""Angle-weighted corner normals shared by static furnishings and rigid products."""

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def smooth_normals(mesh, path, angle):
    """Join corners across a shallow dihedral. Preserve creases, bores and part boundaries."""
    pairs = mesh.face_adjacency
    join = mesh.face_adjacency_angles < np.deg2rad(angle)
    if not join.any():
        return None
    pair = pairs[join]
    edge = mesh.face_adjacency_edges[join]
    indices = mesh.faces[pair]
    # Each shared edge connects two pairs of corners, one pair at each endpoint.
    corners = 3*pair[:, :, None] + (indices[:, :, :, None] == edge[:, None, None, :]).argmax(axis=2)
    links = (corners[:, 0].ravel(), corners[:, 1].ravel())
    n = mesh.faces.size
    graph = coo_matrix((np.ones(links[0].size), links), shape=(n, n))
    count, groups = connected_components(graph, directed=False)
    directions = np.zeros((count, 3))
    weighted = mesh.face_angles[:, :, None] * mesh.face_normals[:, None, :]
    np.add.at(directions, groups, weighted.reshape(-1, 3))
    length = np.linalg.norm(directions, axis=1)
    if np.any(length < 1e-12):
        raise ValueError(f"Degenerate corner normal at {path}")
    normals = (directions / length[:, None])[groups]
    return normals.astype("float32")
