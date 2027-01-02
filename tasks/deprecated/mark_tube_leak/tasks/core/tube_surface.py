"""Skin and water observations driven by a physical ring of short moving arcs."""

import numpy as np

from tasks.core.immersion import SurfaceWaves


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
    """Visible air/water boundary, including displacement by the moving rubber."""

    def __init__(self, mesh):
        self.mesh = mesh
        # The authored, closed volume supplies the water mass. Only its top
        # faces meet air. The other interfaces sit inside the opaque bowl.
        pts = np.asarray(mesh.GetPointsAttr().Get())
        faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        top = pts[:, 2] > pts[:, 2].max()-1e-6
        indices, inverse = np.unique(faces[top[faces].all(axis=1)], return_inverse=True)
        self.faces = inverse.reshape(-1, 3).astype('int32')
        self.points = pts[indices]
        # Only at the liquid surface does the optical index change. Supply
        # smooth vertex normals, updated with the slopes on every exposure.
        mesh.SetNormalsInterpolation("vertex")
        self.wave = SurfaceWaves()
        self.uv = self.wave.coordinates(self.points[:, :2]).T
        self.radial = np.linalg.norm(self.points[:, :2], axis=1)
        self.mask = None
        self.active = False
        self.meniscus = np.zeros_like(self.radial)
        self.slope = np.zeros_like(self.points[:, :2])
        # The capillary length sets the width of the raised edge.
        self.rim = .00094*np.exp((self.radial-.1604)/.0024)
        self.rim_slope = self.points[:, :2]*(self.rim/(.1604*.0024))[:, None]
        self.update([])

    def expose(self, centreline, section, level, scale=1.):
        from pxr import Vt
        from scipy.spatial import cKDTree

        # Keep the air/water interface out of the rubber. The short-range
        # distance query also locates the moving contact line on the tube.
        sites = self.points.copy()
        sites[:, :2] *= scale
        sites[:, 2] = level
        distance, nearest = cKDTree(centreline).query(sites, distance_upper_bound=section+.009)
        wet = distance[self.faces].sum(axis=1) >= 3.*section
        # Water recedes slightly against the rubber. The depression vanishes
        # as the section leaves the surface in either direction.
        self.meniscus.fill(0.)
        self.slope.fill(0.)
        near = np.isfinite(distance)
        delta = sites[near]-centreline[nearest[near]]
        z = np.abs(delta[:, 2])
        width = np.sqrt(np.maximum(0., section**2-z*z))
        radial = np.linalg.norm(delta[:, :2], axis=1)
        depth = .00048*np.clip((section-z)/.002, 0., 1.)
        depth *= np.exp(-np.maximum(0., radial-width)/.0022)
        self.meniscus[near] = -depth
        self.slope[near] = delta[:, :2]*(depth/(.0022*np.maximum(radial, 1.e-7)))[:, None]
        if not np.array_equal(wet, self.mask):
            self.mask = wet
            faces = self.faces[wet]
            counts = np.full(len(faces), 3, dtype='int32')
            self.mesh.GetFaceVertexCountsAttr().Set(Vt.IntArray.FromNumpy(counts))
            self.mesh.GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(faces.ravel()))

    def update(self, crests, displacement=None, dt=.02):
        from scipy.ndimage import map_coordinates

        pts = self.points.copy()
        xy = self.points[:, :2]
        if displacement is not None:
            if not self.active and not np.any(displacement[1]) and not crests:
                return
            self.wave.advance(*displacement, dt)
            self.active = True
        # Sample the short waves at the higher resolution of the mesh.
        dz = np.zeros_like(self.radial)
        slope = np.zeros_like(xy)
        if self.active:
            h = self.wave.h[self.wave.extension]
            dz[:] = map_coordinates(h, self.uv, order=1)
            for axis, gradient in enumerate(np.gradient(h, self.wave.dx)):
                slope[:, axis] = map_coordinates(gradient, self.uv, order=1)
        dz += self.rim+self.meniscus
        slope += self.rim_slope+self.slope
        for origin, age, radius in crests:
            # A capillary wave leaves each bursting bubble.
            d = np.linalg.norm(xy-origin, axis=1)
            x = (d-radius-.23*age)/.0025
            ids = (abs(x) < 5.) & (self.radial < .159)
            u = x[ids]
            wave = .24*radius*np.exp(-.5*u*u-15.*age)
            dz[ids] += wave*(1.-u*u)
            gradient = wave*u*(u*u-3.)/.0025
            slope[ids] += (xy[ids]-origin)*(gradient/np.maximum(1.e-7, d[ids]))[:, None]
        pts[:, 2] += dz
        normals = _unit(np.column_stack((-slope, np.ones(len(pts)))))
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
        self.skin = _mesh(stage, "Rubber", bath.paths[0]+"/Looks/Printed")
        n, m = len(poses)*6, 48
        self.u = np.linspace(0., 2*np.pi, n+1)[:, None]
        self.v = np.linspace(0., 2*np.pi, m+1)[None, :]
        first = np.arange((n+1)*(m+1)).reshape(n+1, m+1)[:-1, :-1].reshape(-1, 1)
        faces = first+[0, m+1, m+2, 1]
        self.skin.CreateFaceVertexCountsAttr([4]*(m*n))
        self.skin.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.ravel().astype('int32')))
        uv = np.stack(np.broadcast_arrays(self.u*2, self.v), -1)/(2*np.pi)
        texture = UsdGeom.PrimvarsAPI(self.skin).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "vertex")
        texture.Set(Vt.Vec2fArray.FromNumpy(uv.reshape(-1, 2).astype('float32')))
        self.wax = _mesh(stage, "Wax", bath.paths[0]+"/Looks/Chalk")
        self.wax.MakeInvisible()
        self.count = 0
        water = UsdGeom.Mesh.Get(stage, "/World/Basin/Visuals/Water")
        basin = np.asarray(cache.GetLocalToWorldTransform(stage.GetPrimAtPath("/World/Basin"))).T
        bath.origin, bath.rotation = basin[:3, 3], basin[:3, :3]
        # RTX shadows otherwise treat the entire clear volume as opaque.
        # Keep refraction at the moving surface and shadows from the tube and hand.
        water.GetPrim().CreateAttribute("primvars:doNotCastShadows", Sdf.ValueTypeNames.Bool,
                                        custom=False).Set(True)
        self.ripples = Ripples(water)
        self.water = water.AddScaleOp()
        self.update(np.array(poses)[:, :3, 3], np.array(poses)[:, :3, :3], [])

    def update(self, positions, frames, marks):
        from pxr import Gf, Vt

        radius, section = self.bath.radius, self.bath.section
        skin, normals = surface(positions, frames, radius, section, self.u, self.v)
        _points(self.skin, skin, normals)
        centre = skin[:-1, 0, :] - section*normals[:-1, 0, :]
        local = (centre-self.bath.origin) @ self.bath.rotation
        # Follow the taper of the basin as the average water level changes.
        growth = 1. + .114*(self.bath.level-self.bath.rest)/.1604
        self.ripples.expose(local, section, self.bath.level, growth)
        self.water.Set(Gf.Vec3f(growth, growth, self.bath.level/self.bath.rest))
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

    # For a slowly leaking tube a thin column rises a few millimetres
    # before the bubbles spread sideways and burst at the air interface.
    speed = .144
    surface_life = .145

    def __init__(self, stage):
        from pxr import Sdf, UsdGeom, UsdShade

        root = "/World/Basin/Air"
        mat = UsdShade.Material.Define(stage, root+"/Film")
        shader = UsdShade.Shader.Define(stage, root+"/Film/Surface")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set((.76, .88, .92))
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(.048)
        # Use a light dielectric film. A metallic surface mostly mirrors the black rubber.
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.)
        shader.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(.48)
        shader.CreateInput("ior", Sdf.ValueTypeNames.Float).Set(1.333)
        shader.CreateInput("clearcoat", Sdf.ValueTypeNames.Float).Set(.82)
        shader.CreateInput("clearcoatRoughness", Sdf.ValueTypeNames.Float).Set(.03)
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
        # Reserve enough for an 80 mm water column at the shortest interval.
        self.cloud = []
        for i in range(24):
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
                r = .00179+.0004*np.sin(k*2.4)+.00021*np.cos(k*.93)
                self.air.append((source.copy(), 0., r, k))
                self.emitted += 1
                self.delay += .044+.011*np.cos(k*1.93)
        else:
            self.delay = .04
        self.air = [(p, t+dt, r, k) for p, t, r, k in self.air
                    if p[2]+self.speed*(t-self.surface_life) < level]

    def update(self, level):
        from pxr import Gf

        crests = []
        for i, (origin, t, r, k) in enumerate(self.air):
            bubble, offset, scale = self.cloud[i]
            z = origin[2]+self.speed*t
            age = (z-level)/self.speed
            spread = np.clip(age/self.surface_life, 0., 1.)
            heading = 2.4*k+.3*np.sin(27.*t)
            drift = .00085*np.sin(min(28.*t, np.pi/2))+.0078*spread
            if spread:
                crests.append((origin[:2], age, r))
            offset.Set(Gf.Vec3d(origin[0]+drift*np.cos(heading), origin[1]+drift*np.sin(heading), min(z, level)))
            # Round bubbles flatten into caps, then the film ruptures.
            size = r/.002*min(1., t/.012, (1.-spread)*6.)
            scale.Set(Gf.Vec3f(1.+.24*spread, 1.+.24*spread, 1.-.55*spread)*max(.001, size))
            if i >= self.visible:
                bubble.MakeVisible()
        for bubble, _, _ in self.cloud[len(self.air):self.visible]:
            bubble.MakeInvisible()
        self.visible = len(self.air)
        return crests
