"""Bake millimetre architectural assemblies into compact, static USD triangle meshes."""

from collections import defaultdict
from functools import lru_cache
from math import atan2, cos, degrees, hypot, radians, sin

from manifold3d import Manifold
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt

from code_assets_gen.objects.craft import front_print


# Floor maps with 2.25× UV tiling span 2 m, giving 133 mm for each of the 15 oak strips.
REPEAT = {
    "studio_floor": 4500, "studio_plaster": 1500, "wood_wall": 2450,
    "marble": 2400, "granite_paving": 2500, "walnut": 1350, "white_oak": 1400,
    "pale_wood_panel": 1700, "ash": 1250, "slate": 1800, "paper": 540,
    "Kraft": 370, "Recycled": 320,
}

# UV axis carrying the longer fibres, determined from the grain in each diffuse texture.
GRAIN = {"white_oak": 1, "ash": 0, "walnut": 0, "pale_wood_panel": 1, "dark_timber": 1}


@lru_cache(maxsize=500)
def blank(dx, dy, dz, bevel):
    """A six-sided core with full-depth 45-degree bevels along all edges."""
    dims = np.array([dx, dy, dz], dtype=float)
    if min(dims) <= 2 * bevel or bevel < 0:
        raise ValueError(f"Invalid edge break {bevel} for {dims} mm")
    if not bevel:
        return Manifold.cube(dims, center=True)
    profiles = [Manifold.cube(dims - 2 * bevel * (1 - axis), center=True) for axis in np.eye(3)]
    return Manifold.batch_hull(profiles)


@lru_cache(maxsize=200)
def pin(radius, length, sides):
    return Manifold.cylinder(length, radius, circular_segments=sides, center=True)


class Group:
    """Local +X points into a wall, +Y is viewer's left, and +Z is up."""

    def __init__(self, room, name, yaw, origin):
        self.room = room
        self.name = name
        self.yaw = yaw
        self.origin = origin

    def local(self, x, y, z, yaw=0):
        angle = radians(self.yaw)
        delta = (x*cos(angle)-y*sin(angle), x*sin(angle)+y*cos(angle), z)
        return Group(self.room, self.name, self.yaw+yaw, np.add(self.origin, delta))

    def part(self, finish, solid, *, contact=True):
        geometry = solid.rotate((0, 0, self.yaw)).translate(self.origin).to_mesh()
        if not len(geometry.tri_verts):
            raise ValueError(f"Empty {finish} component in {self.name}")
        self.room.meshes[self.name, finish, contact].append((geometry.vert_properties[:, :3], geometry.tri_verts))

    def box(self, finish, x, y, z, dx, dy, dz, bevel=0, *, contact=True):
        self.part(finish, blank(dx, dy, dz, bevel).translate((x, y, z)), contact=contact)

    def cyl(self, finish, x, y, z, r, length, axis="z", *, sides=24, contact=True):
        rotation = {"x": (0, 90, 0), "y": (90, 0, 0), "z": (0, 0, 0)}[axis]
        shape = pin(r, length, sides).rotate(rotation).translate((x, y, z))
        self.part(finish, shape, contact=contact)

    def rod(self, finish, start, end, r, *, sides=16):
        delta = np.subtract(end, start)
        tilt = degrees(atan2(hypot(*delta[:2]), delta[2]))
        azimuth = degrees(atan2(delta[1], delta[0]))
        shape = pin(r, np.linalg.norm(delta), sides).rotate((0, tilt, azimuth))
        self.part(finish, shape.translate((np.array(start) + end) / 2))

    def label(self, finish, text, x, y, z, height):
        glyphs = front_print(text, height, (0, 0, 0), depth=.35)
        self.part(finish, glyphs.rotate((0, 0, -90)).translate((x, y, z)), contact=False)


class Room:
    """Batch by material within each assembly, preserving openings in static collision meshes."""

    def __init__(self, name, ceiling, floor, wall, *, fill_mount):
        self.name = name
        self.ceiling = ceiling
        self.fill_mount = fill_mount
        self.surfaces = {"studio_floor": floor, "studio_plaster": wall}
        self.colours = {}
        self.emission = {}
        self.luminaires = {}
        self.meshes = defaultdict(list)

    def group(self, name, yaw=0, origin=(0, 0, 0)):
        return Group(self, name, yaw, origin)

    def colour(self, name, base, rgb, *, emission=None):
        """Add a pigment. Retain the dry contact parameters and surface detail of the base."""
        self.surfaces[name] = base
        self.colours[name] = rgb
        if emission is not None:
            self.emission[name] = emission

    def strip(self, name, x, y, top, width, length, depth, intensity, kelvin, trim):
        """Flush linear LED with its upper face on the mounting surface and diffuser facing down."""
        g = self.group(name, origin=(x, y, top))
        g.box(trim, 0, 0, -(depth-4)/2, width, length, depth-4, 2)
        g.box("white_plastic", 0, 0, -depth+2, width-8, length-12, 4, 1)
        for sign in (-1, 1):
            g.box(trim, sign*(width/2-2), 0, -depth+1.5, 4, length, 5, .8)
        self.luminaires[name] = (x, y, top-depth-1, width-12, length-16, intensity, kelvin)

    def _material(self, stage, name):
        path = "/Interior/Room/Looks/" + name
        material = UsdShade.Material.Get(stage, path)
        if material:
            return material
        material = UsdShade.Material.Define(stage, path)
        stock = self.surfaces.get(name, name)
        material.GetPrim().GetReferences().AddReference(f"../../material/{stock}/material.usda")
        if not material.GetPrim().HasAPI(UsdPhysics.MaterialAPI):
            raise ValueError(f"{self.name}/{name} is missing a contact material")
        if name in self.colours:
            # Keep the referenced physics and finish, use the universal surface for a paint tint.
            material.GetPrim().GetAttribute("outputs:mdl:surface").SetConnections([])
            shader = material.ComputeSurfaceSource()[0]
            pigment = self.colours[name]
            source = shader.GetInput("diffuseColor").GetConnectedSource()
            if source:
                texture = UsdShade.Shader(source[0].GetPrim())
                if texture.GetIdAttr().Get() != "UsdUVTexture":
                    raise ValueError(f"Expected a base colour texture in {stock}")
                scale = texture.CreateInput("scale", Sdf.ValueTypeNames.Float4)
                scale.Set(Gf.Vec4f(*pigment, 1.))
            else:
                shader.GetInput("diffuseColor").Set(Gf.Vec3f(*pigment))
            if name in self.emission:
                channel = shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f)
                channel.Set(Gf.Vec3f(*self.emission[name]))
        return material

    def write(self, path):
        stage = Usd.Stage.CreateNew(str(path))
        UsdGeom.SetStageMetersPerUnit(stage, 1)
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
        stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/Interior").GetPrim())
        UsdGeom.Xform.Define(stage, "/Interior/Room")
        UsdGeom.Scope.Define(stage, "/Interior/Room/Looks")
        stage.GetRootLayer().documentation = (
            f"Original {self.name} interior, built with code_assets_gen.rooms.build. "
            "Fixed architecture, cabinetry and dressings. Printed details have no contacts. "
            "Static triangle collision meshes retain doorways, windows and recesses."
        )
        for (group, finish, contact), parts in self.meshes.items():
            if group == "Ground":
                location = "/Interior/Ground"
            else:
                UsdGeom.Xform.Define(stage, f"/Interior/Room/{group}")
                location = f"/Interior/Room/{group}/{finish}" + ("" if contact else "_print")
            mesh = UsdGeom.Mesh.Define(stage, location)
            _mesh(mesh, parts, finish)
            material = self._material(stage, finish)
            binding = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
            binding.Bind(material)
            if contact:
                binding.Bind(material, materialPurpose="physics")
                UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
                UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr("none")
        stage.GetRootLayer().Save()


def _mesh(mesh, parts, finish):
    offsets = np.cumsum([0] + [len(p) for p, _ in parts[:-1]])
    points = np.concatenate([p for p, _ in parts])
    faces = np.concatenate([f + offset for (_, f), offset in zip(parts, offsets)]).astype("int32")
    triangles = points[faces]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    if not np.isfinite(normals).all():
        raise ValueError(f"Degenerate face in {mesh.GetPath()}")
    # Box-map each triangle at a physical scale, sharing the UV origin across adjacent wall pieces.
    axis = np.argmax(np.abs(normals), axis=1)
    axes = np.array([[1, 2], [0, 2], [0, 1]])[axis]
    if finish in GRAIN:
        # Follow each plank on both its top and edge, even when it faces a side wall.
        longest = np.repeat([np.argmax(np.ptp(p, axis=0)) for p, _ in parts],
                            [len(f) for _, f in parts])
        swap = axes[:, 1-GRAIN[finish]] == longest
        axes[swap] = axes[swap, ::-1]
    uv = np.take_along_axis(triangles, axes[:, None, :], axis=2).reshape(-1, 2) / REPEAT.get(finish, 1000)
    coords = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                    UsdGeom.Tokens.faceVarying)
    coords.Set(Vt.Vec2fArray.FromNumpy(uv))
    mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    metres = Vt.Vec3fArray.FromNumpy(points / 1000)
    mesh.CreatePointsAttr(metres)
    mesh.CreateExtentAttr(UsdGeom.PointBased.ComputeExtent(metres))
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(faces), 3, dtype="int32")))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.ravel()))
    mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals))
    mesh.SetNormalsInterpolation(UsdGeom.Tokens.uniform)
