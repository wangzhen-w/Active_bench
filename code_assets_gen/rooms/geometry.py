"""Bake millimetre architectural assemblies into compact, static USD triangle meshes."""

from collections import defaultdict
from functools import lru_cache
from math import atan2, cos, degrees, hypot, radians, sin
from pathlib import Path
from tempfile import NamedTemporaryFile

from manifold3d import Manifold
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt
import trimesh

from code_assets_gen.normals import smooth_normals
from code_assets_gen.objects.craft import front_print
from .placement import Placement


# Floor maps with 2.25× UV tiling span 2 m, giving 133 mm for each of the 15 oak strips.
REPEAT = {
    "studio_floor": 4500, "studio_plaster": 2100, "wood_wall": 2450,
    "marble": 2400, "granite_paving": 2500, "walnut": 1450, "white_oak": 1550,
    "pale_wood_panel": 1700, "ash": 1450, "slate": 1800, "paper": 540,
    "Kraft": 596, "Recycled": 624, "Stripe": 895, "zinc_sheet": 820,
    "Linen": 270, "Madder": 330, "Towel": 364, "ivory_paint": 1730,
    "appliance_paint": 480,
    "glazed_stoneware": 185, "bread_crust": 310, "fruit_skin": 135, "kilim": 360,
}

# UV axis carrying the longer fibres, determined from the grain in each diffuse texture.
GRAIN = {"white_oak": 1, "ash": 1, "walnut": 1, "pale_wood_panel": 1, "dark_timber": 1}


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

    def rod(self, finish, start, end, r, *, sides=16, contact=True):
        delta = np.subtract(end, start)
        tilt = degrees(atan2(hypot(*delta[:2]), delta[2]))
        azimuth = degrees(atan2(delta[1], delta[0]))
        shape = pin(r, np.linalg.norm(delta), sides).rotate((0, tilt, azimuth))
        self.part(finish, shape.translate((np.array(start) + end) / 2), contact=contact)

    def label(self, finish, text, x, y, z, height):
        glyphs = front_print(text, height, (0, 0, 0), depth=.35)
        self.part(finish, glyphs.rotate((0, 0, -90)).translate((x, y, z)), contact=False)

    def decal(self, name, image, x, y, z, width, height, *, angle=0, luminous=False):
        """Flat printed label or LCD on a -X face. U points right and V points up."""
        if name in self.room.surfaces:
            raise ValueError(f"Duplicate printed surface {name} in {self.room.name}")
        self.room.surfaces[name] = "graphite_plastic" if luminous else "paper"
        self.room.graphics[name] = image, luminous
        corners = [(1, -1), (-1, -1), (-1, 1), (1, 1)]
        c, s = cos(radians(angle)), sin(radians(angle))
        points = [self.local(x, y+(sy*width*c-sz*height*s)/2, z+(sy*width*s+sz*height*c)/2).origin
                  for sy, sz in corners]
        self.room.meshes[self.name, name, False].append(
            (np.asarray(points, dtype="float32"), np.array([[0, 1, 2], [0, 2, 3]], "int32")))


class Room:
    """Batch by material within each assembly, preserving openings in static collision meshes."""

    def __init__(self, name, ceiling, floor, wall, *, fill_mount, default_table="rectangular_table",
                 references=(), placement=Placement()):
        self.name = name
        self.ceiling = ceiling
        self.fill_mount = fill_mount
        self.default_table = default_table
        self.references = references
        self.placement = placement
        self.surfaces = {"studio_floor": floor, "studio_plaster": wall}
        self.colours = {}
        self.graphics = {}
        self.emission = {}
        self.luminaires = {}
        self.accents = {}
        self.displays = []
        self.proxies = set()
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
        if name in self.graphics:
            from .graphics import bind

            image, luminous = self.graphics[name]
            bind(material, image, luminous)
        elif name in self.colours:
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
        # A zero-area triangle must not replace the installed interior with an empty USD.
        # Use the real parent so relative references resolve during construction.
        with NamedTemporaryFile(dir=path.parent, suffix=".usdc", delete=False) as file:
            staged = Path(file.name)
        try:
            self._write(staged)
            staged.chmod(0o644)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)

    def _write(self, path):
        stage = Usd.Stage.CreateNew(str(path))
        UsdGeom.SetStageMetersPerUnit(stage, 1)
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
        stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/Interior").GetPrim())
        self.placement.place(UsdGeom.Xform.Define(stage, "/Interior/Room"))
        UsdGeom.Scope.Define(stage, "/Interior/Room/Looks")
        stage.GetRootLayer().documentation = (
            f"Original {self.name} interior, built with code_assets_gen.rooms.build. "
            "Fixed architecture, cabinetry and dressings. Print, surface relief and small fittings "
            "on larger assemblies use the backing geometry for contact. "
            "Static triangle collision meshes retain doorways, windows and recesses."
        )
        for (group, finish, contact), parts in self.meshes.items():
            if group == "Ground":
                location = "/Interior/Ground"
            else:
                UsdGeom.Xform.Define(stage, f"/Interior/Room/{group}")
                location = f"/Interior/Room/{group}/{finish}" + ("" if contact else "_print")
            mesh = UsdGeom.Mesh.Define(stage, location)
            if group == "Ground":
                self.placement.place(mesh)
            stock = self.surfaces.get(finish, finish)
            repeat = REPEAT.get(finish, REPEAT.get(stock, 1000))
            _mesh(mesh, parts, finish, repeat, decal=finish in self.graphics)
            if stock == "thin_window_glass":
                # Let the exterior sources through the clear panes. The opaque frames,
                # gaskets, blinds and all the objects inside still cast their shadows.
                mesh.GetPrim().CreateAttribute("primvars:doNotCastShadows", Sdf.ValueTypeNames.Bool,
                                               custom=False).Set(True)
            material = self._material(stage, finish)
            binding = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
            binding.Bind(material)
            if contact:
                binding.Bind(material, materialPurpose="physics")
                UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
                UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr("none")
            if finish in self.proxies:
                mesh.CreateVisibilityAttr(UsdGeom.Tokens.invisible)
                mesh.CreatePurposeAttr(UsdGeom.Tokens.guide)
        for name, model, variant, centre, yaw, scale in self.displays:
            prop = UsdGeom.Xform.Define(stage, f"/Interior/Room/{name}")
            prim = prop.GetPrim()
            prim.GetReferences().AddReference(f"../../object/{model}/display.usda")
            options = prim.GetVariantSet("coat")
            if variant not in options.GetVariantNames():
                raise ValueError(f"{model}: missing display finish {variant}")
            options.SetVariantSelection(variant)
            prop.AddTranslateOp().Set(Gf.Vec3d(*centre)*.001)
            prop.AddRotateZOp().Set(yaw)
            prop.AddScaleOp().Set(Gf.Vec3f(scale))
        stage.GetRootLayer().Save()


def _mesh(mesh, parts, finish, repeat, *, decal=False):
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
    coords = triangles
    if finish == "kilim":
        # Anchor the guard stripes at the two long edges of the runner.
        coords = triangles - np.array([points[:, 0].min(), points[:, 1].min(), 0], "float32")
    uv = np.take_along_axis(coords, axes[:, None, :], axis=2).reshape(-1, 2) / repeat
    if decal:
        uv = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], dtype="float32")[faces.ravel()]
    coords = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                    UsdGeom.Tokens.faceVarying)
    coords.Set(Vt.Vec2fArray.FromNumpy(uv))
    mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    metres = Vt.Vec3fArray.FromNumpy(points / 1000)
    mesh.CreatePointsAttr(metres)
    mesh.CreateExtentAttr(UsdGeom.PointBased.ComputeExtent(metres))
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(faces), 3, dtype="int32")))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.ravel()))
    # A small dihedral is a curved surface on the turned hardware and draped fabric.
    # Keep true flat faces uniform. Avoid storing three times as many normals on boxes.
    smooth = None
    if not decal and len(faces) >= 24:
        shape = trimesh.Trimesh(points, faces, process=False)
        smooth = smooth_normals(shape, str(mesh.GetPath()), 29)
    if smooth is not None and np.any(np.abs(smooth.reshape(-1, 3, 3)-normals[:, None, :]) > 1e-4):
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(smooth))
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)
    else:
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals))
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.uniform)
