"""Skin and water observations driven by a physical ring of short moving arcs."""

import numpy as np


def _unit(v):
    return v/np.linalg.norm(v, axis=-1, keepdims=True)


def surface(positions, frames, radius, section, u, v):
    """Cubic centre line through the links, with a rotating circular cross section."""
    n = len(frames)
    index = np.asarray(u)*(n/(2*np.pi))
    i = np.floor(index).astype(int)
    w = (index-i)[..., None]
    i, j = i % n, (i+1) % n
    a, b = frames[i], frames[j]
    span = 2*np.pi*radius/n
    blend = w*w*(3.-2.*w)
    centre = (1.-blend)*positions[i]+blend*positions[j]
    centre += span*w*(1.-w)*((1.-w)*a[..., 1]-w*b[..., 1])
    x = _unit((1.-w)*a[..., 0]+w*b[..., 0])
    y = (1.-w)*a[..., 1]+w*b[..., 1]
    z = _unit(np.cross(x, y))
    normal = np.cos(v)[..., None]*x + np.sin(v)[..., None]*z
    return centre+section*normal, normal


def _points(mesh, pts, normals=None):
    from pxr import Vt

    data = Vt.Vec3fArray.FromNumpy(pts.reshape(-1, 3).astype('float32'))
    mesh.GetPointsAttr().Set(data)
    mesh.GetExtentAttr().Set(mesh.ComputeExtent(data))
    if normals is not None:
        mesh.GetNormalsAttr().Set(Vt.Vec3fArray.FromNumpy(normals.reshape(-1, 3).astype('float32')))


def _mesh(stage, name, material):
    from pxr import UsdGeom, UsdShade

    mesh = UsdGeom.Mesh.Define(stage, "/World/Tube/"+name)
    mesh.SetResetXformStack(True)
    mesh.CreateSubdivisionSchemeAttr("none")
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(UsdShade.Material.Get(stage, material))
    return mesh


class Ripples:
    """Short, damped surface waves from bubbles that reach the waterline."""

    def __init__(self, mesh):
        self.mesh = mesh
        self.points = np.array(mesh.GetPointsAttr().Get())
        self.normals = np.array(mesh.GetNormalsAttr().Get())
        # The water volume is closed. Keep the side and bottom normals
        # unchanged, including the corners that share a vertex at the rim.
        self.top = np.flatnonzero(self.points[:, 2] > self.points[:, 2].max() - 1e-6)
        self.corners = np.flatnonzero(self.normals[:, 2] > .999)
        vertices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())[self.corners]
        self.indices = np.searchsorted(self.top, vertices)
        self.active = False

    def update(self, crests):
        if not crests and not self.active:
            return
        self.active = bool(crests)
        pts = self.points.copy()
        normals = self.normals.copy()
        xy = pts[self.top, :2]
        up = np.zeros((len(xy), 3), dtype=np.float32)
        up[:, 2] = 1.
        for origin, age, radius in crests:
            # A millimetre-scale wave packet spreads over a few centimetres.
            # Use its analytic slope for the refracted and reflected rays.
            diff = xy-origin
            d = np.linalg.norm(diff, axis=1)
            x = (d-radius-.23*age)/.0025
            ids = (abs(x) < 5.) & (np.linalg.norm(xy, axis=1) < .159)
            u = x[ids]
            wave = .24*radius*np.exp(-.5*u*u-15.*age)
            pts[self.top[ids], 2] += wave*(1.-u*u)
            slope = wave*u*(u*u-3.)/.0025
            up[ids, :2] -= (slope/np.maximum(d[ids], .0001))[:, None]*diff[ids]
        if crests:
            normals[self.corners] = _unit(up)[self.indices]
        _points(self.mesh, pts, normals)


class TubeSurface:
    """Smooth over the articulation seams. Keep the valve and the collision bodies intact."""

    def __init__(self, stage, bath):
        from pxr import Sdf, UsdGeom, Vt

        self.bath = bath
        poses = []
        cache = UsdGeom.XformCache()
        for path in bath.paths:
            poses.append(np.asarray(cache.GetLocalToWorldTransform(stage.GetPrimAtPath(path))).T)
            UsdGeom.Imageable.Get(stage, path+"/Visuals/Wall").MakeInvisible()
        self.skin = _mesh(stage, "Rubber", bath.paths[0]+"/Looks/Butyl")
        n, m = len(poses)*6, 48
        self.u = np.linspace(0., 2*np.pi, n+1)[:, None]
        self.v = np.linspace(0., 2*np.pi, m+1)[None, :]
        first = np.arange((n+1)*(m+1)).reshape(n+1, m+1)[:-1, :-1].reshape(-1, 1)
        faces = first+[0, m+1, m+2, 1]
        self.skin.CreateFaceVertexCountsAttr([4]*(m*n))
        self.skin.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.ravel().astype('int32')))
        uv = np.stack(np.broadcast_arrays(self.u*14, self.v*2), -1)/(2*np.pi)
        texture = UsdGeom.PrimvarsAPI(self.skin).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "vertex")
        texture.Set(Vt.Vec2fArray.FromNumpy(uv.reshape(-1, 2).astype('float32')))
        self.wax = _mesh(stage, "Wax", bath.paths[0]+"/Looks/Chalk")
        self.wax.MakeInvisible()
        self.count = 0
        water = UsdGeom.Mesh.Get(stage, "/World/Basin/Visuals/Water")
        self.ripples = Ripples(water)
        self.water = water.AddScaleOp()
        self.update(np.array(poses)[:, :3, 3], np.array(poses)[:, :3, :3], [])

    def update(self, positions, frames, marks):
        from pxr import Gf, Vt

        radius, section = self.bath.radius, self.bath.section
        _points(self.skin, *surface(positions, frames, radius, section, self.u, self.v))
        self.water.Set(Gf.Vec3f(1., 1., self.bath.level/self.bath.rest))
        if not marks:
            return
        # A ragged-edged 8 mm dab lies flush against the curved surface.
        n = 32
        if len(marks) != self.count:
            self.count = len(marks)
            self.wax.CreateFaceVertexCountsAttr([3]*(n*self.count))
            k = np.arange(n)
            indices = np.column_stack((k*0, k+1, (k+1)%n+1))
            triangles = indices[None]+(n+1)*np.arange(self.count)[:, None, None]
            self.wax.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(triangles.ravel().astype('int32')))
            self.wax.MakeVisible()
        u, v = np.array(marks).T
        phi = np.arange(n)*(2*np.pi/n)
        r = .0042+.0004*np.sin(7*phi)+.00028*np.cos(13*phi)
        s = u[:, None]+np.r_[0., r*np.cos(phi)/radius]
        t = v[:, None]+np.r_[0., r*np.sin(phi)/section]
        _points(self.wax, *surface(positions, frames, radius, section+.00035, s, t))


class AirLeak:
    """A stream of detached bubbles rises from the moving hole. No particles exist while dry."""

    def __init__(self, stage):
        from pxr import Sdf, UsdGeom, UsdShade

        root = "/World/Basin/Air"
        mat = UsdShade.Material.Define(stage, root+"/Film")
        shader = UsdShade.Shader.Define(stage, root+"/Film/Surface")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set((.76, .88, .92))
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(.048)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(.62)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(.63)
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
        # At most ten are in flight for a 70 mm water column and 65 ms cadence.
        self.cloud = []
        for i in range(10):
            bubble = UsdGeom.Sphere.Define(stage, root+f"/Bubble{i}")
            bubble.CreateRadiusAttr(.002)
            UsdShade.MaterialBindingAPI.Apply(bubble.GetPrim()).Bind(mat)
            self.cloud.append((bubble, bubble.AddTranslateOp(), bubble.AddScaleOp()))
            bubble.MakeInvisible()
        self.visible = 0
        self.air = []
        self.delay = .04
        self.emitted = 0

    def advance(self, dt, wet, source, level):
        if wet:
            self.delay -= dt
            if self.delay <= 0.:
                k = self.emitted
                self.air.append((source.copy(), 0., .00243+.00046*np.sin(k*2.4), k))
                self.emitted += 1
                self.delay += .074+.009*np.cos(k*3.)
        else:
            self.delay = .04
        self.air = [(p, t+dt, r, k) for p, t, r, k in self.air if p[2]+.164*t < level+.021]

    def update(self, level):
        from pxr import Gf

        crests = []
        for i, (origin, t, r, k) in enumerate(self.air):
            bubble, offset, scale = self.cloud[i]
            z = origin[2]+.164*t
            # Bubbles flatten as they meet the free surface, then burst.
            spread = np.clip((z-level)/.021, 0., 1.)
            drift = .00086+spread*.0032
            if spread:
                crests.append((origin[:2], (z-level)/.164, r))
            offset.Set(Gf.Vec3d(origin[0]+drift*np.sin(k*3.+22*t), origin[1]+drift*np.cos(k+14*t), min(z, level)))
            scale.Set(Gf.Vec3f(1.+.28*spread, 1.+.28*spread, 1.-.65*spread)*(r/.002))
            if i >= self.visible:
                bubble.MakeVisible()
        for bubble, _, _ in self.cloud[len(self.air):self.visible]:
            bubble.MakeInvisible()
        self.visible = len(self.air)
        return crests
