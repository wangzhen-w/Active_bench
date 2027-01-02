"""One continuous, non-colliding jacket over a chain of physical cable joints."""

import numpy as np
from scipy.spatial.transform import Rotation


def _unit(vectors):
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


def _frames(points, reference, samples=5):
    """Round the turns with quadratic arcs confined to the adjacent half-links.

    A frame parallel transported from the first tangent avoids both a seam
    at a straight section and texture spin from rolling capsule colliders.
    The end rings coincide with the actual two cable attachments.
    """
    links = np.diff(points, axis=0)
    direction = _unit(links)
    bisectors = _unit(direction[:-1]+direction[1:])
    across = np.empty_like(direction)
    if abs(reference @ direction[0]) > .999:
        reference = np.eye(3)[np.argmin(abs(direction[0]))]
    across[0] = _unit(reference-(reference@direction[0])*direction[0])
    for i, axis in enumerate(bisectors):
        across[i+1] = across[i]-2.*(axis@across[i])*axis

    # The midpoint of each link joins two curves with the same tangent.
    t = np.arange(samples)[None, :, None]/samples
    shift = .5*(t**2*links[1:, None] - (1.-t)**2*links[:-1, None])
    corners = points[1:-1, None]+shift
    last = .5*(points[-1]+points[-2])
    centres = np.vstack((points[0], corners.reshape(-1, 3), last, points[-1]))

    def interpolate(v):
        middle = (1.-t)*v[:-1, None]+t*v[1:, None]
        return np.vstack((v[0], middle.reshape(-1, 3), v[-1], v[-1]))

    tangent = _unit(interpolate(links))
    side = _unit(np.cross(tangent, interpolate(across)))
    return centres, np.cross(side, tangent), side


class CableSurface:
    """Draw a round cable from measured world-space pivots in metres.

    Only the segmented outer surfaces are hidden. Mass, motion and contacts
    remain entirely on the existing bodies.
    """

    def __init__(self, stage, path, material, points, radius, *, tile=.03):
        from pxr import Sdf, UsdGeom, UsdShade, Vt

        mesh = self.mesh = UsdGeom.Mesh.Define(stage, path)
        mesh.SetResetXformStack(True)
        mesh.CreateSubdivisionSchemeAttr("none")
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
        UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(UsdShade.Material.Get(stage, material))
        self.radius = radius
        self.previous = None
        self.reference = np.eye(3)[np.argmin(abs(np.subtract(points[1], points[0])))]
        sides = 20
        angle = np.linspace(0., 2*np.pi, sides+1)
        self.cos = np.cos(angle)[None, :, None]
        self.sin = np.sin(angle)[None, :, None]
        self.update(points)

        rings = len(self.centres)
        begin = np.arange(rings*(sides+1)).reshape(rings, -1)[:-1, :-1].reshape(-1, 1)
        faces = begin + [0, 1, sides+2, sides+1]
        mesh.CreateFaceVertexCountsAttr([4]*len(begin))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.ravel().astype("int32")))
        length = np.r_[0., np.linalg.norm(np.diff(self.centres, axis=0), axis=1).cumsum()]
        uv = np.stack(np.broadcast_arrays(length[:, None], radius*angle[None, :]), axis=-1)/tile
        st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "vertex")
        st.Set(Vt.Vec2fArray.FromNumpy(uv.reshape(-1, 2).astype("float32")))

    def update(self, points):
        """Refresh the full cross-section without filtering the motion in time."""
        from pxr import Vt

        points = np.asarray(points, dtype=float)
        if self.previous is not None:
            if np.max(abs(points-self.previous)) < 2.e-6:
                return
        self.previous = points.copy()
        self.centres, normal, side = _frames(points, self.reference)
        self.reference = normal[0]
        normals = self.cos*normal[:, None, :] + self.sin*side[:, None, :]
        xyz = self.centres[:, None, :] + self.radius*normals
        vertices = Vt.Vec3fArray.FromNumpy(xyz.reshape(-1, 3).astype("float32"))
        self.mesh.GetPointsAttr().Set(vertices)
        self.mesh.GetExtentAttr().Set(self.mesh.ComputeExtent(vertices))
        self.mesh.GetNormalsAttr().Set(Vt.Vec3fArray.FromNumpy(normals.reshape(-1, 3).astype("float32")))


def _pivots(poses, end):
    # Each link starts at a joint. At the far end there is no following
    # link, so use the end of the last segment in its own local frame.
    tip = poses[-1, :3] + Rotation.from_quat(poses[-1, 3:]).apply(end)
    return np.vstack((poses[:, :3], tip))


def attach_cable_surfaces(simulation, root, tiles, *, jacket, direction):
    """Use one transform read per assembly for all of its visible cables.

    Each key in tiles is the prefix of a run of numbered links. The value
    gives the repeat length of the original jacket texture in metres.
    Direction is the sign of local X from the first pivot to the next.
    """
    from pxr import UsdGeom, UsdShade

    context = simulation.context
    if context.render_mode < context.RenderMode.PARTIAL_RENDERING:
        return
    stage = root.GetStage()
    parent = str(root.GetPath()) + "/"
    view = context.physics_sim_view.create_rigid_body_view(parent + "*")
    paths = view.prim_paths
    poses = view.get_transforms().cpu().numpy()
    surfaces = []
    for prefix, tile in tiles.items():
        links = sorted(path for path in paths if path.startswith(parent + prefix))
        indices = np.array([paths.index(link) for link in links])
        link = stage.GetPrimAtPath(links[-1])
        end = np.array([direction * link.GetAttribute("cable:pitch").Get(), 0., 0.])
        radius = link.GetAttribute("cable:radius").Get()
        visual = stage.GetPrimAtPath(links[0] + "/Visuals/" + jacket)
        material, _ = UsdShade.MaterialBindingAPI(visual).ComputeBoundMaterial()
        for path in links:
            UsdGeom.Imageable.Get(stage, path + "/Visuals/" + jacket).MakeInvisible()
        skin = CableSurface(stage, parent + "Jacket_" + prefix, material.GetPath(),
                            _pivots(poses[indices], end), radius, tile=tile)
        surfaces.append((skin, indices, end))

    def update():
        current = view.get_transforms().cpu().numpy()
        for skin, indices, end in surfaces:
            skin.update(_pivots(current[indices], end))

    simulation.add_visual_update(update)
