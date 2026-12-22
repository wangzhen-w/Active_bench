"""Author small rigid products in mm and export self-contained, metre-based USD assets."""

from contextlib import nullcontext
import json
from pathlib import Path
from zlib import crc32

from manifold3d import CrossSection, Manifold, OpType
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt
from scipy.spatial.transform import Rotation
import trimesh
import yaml

from env.object_language import descriptions
from env.paths import ASSETS
from code_assets_gen.normals import smooth_normals
from .surface import colour_map, surface_maps


DESCRIPTIONS = yaml.safe_load(Path(__file__).with_name("descriptions.yaml").read_text(encoding="utf-8"))


def save_product(stage, directory, notes, sources, properties):
    """Keep the short catalogue record separate from engineering provenance."""
    key = directory.relative_to(ASSETS / "object").as_posix()
    description = DESCRIPTIONS[key]
    stage.GetDefaultPrim().SetDocumentation(description)
    layer = stage.GetRootLayer()
    layer.documentation = "\n".join(dict.fromkeys([*notes, *sources]))
    layer.Save()
    record = {"description": description, **properties}
    (directory / "properties.yaml").write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")
    # Only complete products have public names. Individual links retain their USD documentation.
    if key in descriptions():
        text = json.dumps(descriptions()[key], ensure_ascii=False, indent=2)
        (directory / "description.json").write_text(text + "\n", encoding="utf-8")


def box(x, y, z, w, d, h):
    return Manifold.cube((w, d, h), True).translate((x, y, z))


def rounded(w, d, r):
    return CrossSection.square((w - 2*r, d - 2*r), True).offset(r, circular_segments=32)


def plate(x, y, z, w, d, h, r, bevel=0):
    xy = rounded(w, d, r)
    shape = xy.extrude(h)
    if bevel:
        rim = xy.offset(-bevel, circular_segments=32).extrude(h)
        core = xy.extrude(h - 2*bevel).translate((0, 0, bevel))
        shape = Manifold.batch_hull([core, rim])
    return shape.translate((x, y, z - h/2))


def face(x, y, z, w, d, h, r, bevel=0):
    return plate(0, 0, 0, h, d, w, r, bevel).rotate((0, 90, 0)).translate((x, y, z))


def shaft(x, y, z, r, length):
    return Manifold.cylinder(length, r, circular_segments=40, center=True).rotate(
        (0, 90, 0)).translate((x, y, z))


def union(parts):
    return Manifold.batch_boolean(list(parts), OpType.Add)


def _stage(name, schema=UsdGeom.Xform):
    stage = Usd.Stage.CreateInMemory()
    stage.SetDefaultPrim(schema.Define(stage, "/" + name).GetPrim())
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
    return stage


def _quat(matrix):
    x, y, z, w = Rotation.from_matrix(matrix).as_quat()
    return Gf.Quatf(w, x, y, z)


def _physx(prim, schema, **settings):
    # Author from standalone USD Python as well as from Kit.
    prim.AddAppliedSchema("Physx" + schema + "API")
    for name, value in settings.items():
        kind = {int: "Int", float: "Float", bool: "Bool"}[type(value)]
        prim.CreateAttribute("physx" + schema + ":" + name, getattr(Sdf.ValueTypeNames, kind),
                             custom=False).Set(value)


class Model:
    def __init__(self, folder, name):
        self.path = ASSETS / "object" / folder
        # Share the microfinish between different numbered variants of the same physical part.
        self.finish_seed = crc32(folder.rstrip("0123456789").encode())
        # Numbered parts share the same texels. Use distinct basenames to prevent
        # concurrent first loads from writing the same RTX texture cache entry.
        self.texture_tag = "_" + self.path.name if self.path.name[-1].isdigit() else ""
        self.root = "/" + name
        self.geometry = _stage(name)
        self.looks = _stage("Looks", UsdGeom.Scope)
        self.materials = {}
        self.parts = {}
        self.tile_mm = {}
        self.textures = {}
        self.wood = set()

    def coating(self, name, rgb, roughness, metallic=0.):
        """Optical properties of a surface layer, with no separate bulk or contact."""
        if self.looks.GetPrimAtPath("/Looks/" + name):
            raise ValueError(f"Duplicate material for {self.path}/{name}")
        material = UsdShade.Material.Define(self.looks, "/Looks/" + name)
        surface = UsdShade.Shader.Define(self.looks, material.GetPath().AppendChild("Surface"))
        surface.CreateIdAttr("UsdPreviewSurface")
        surface.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb))
        surface.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(roughness)
        surface.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(metallic)
        material.CreateSurfaceOutput().ConnectToSource(surface.CreateOutput("surface", Sdf.ValueTypeNames.Token))
        self.materials[name] = {"surface_only": True}
        return surface

    def material(self, name, rgb, roughness, metallic, density, friction=None, bounce=.04, spring=None):
        surface = self.coating(name, rgb, roughness, metallic)
        material = UsdShade.Material(surface.GetPrim().GetParent())
        info = {"density_kg_m3": density}
        if friction:
            phys = UsdPhysics.MaterialAPI.Apply(material.GetPrim())
            phys.CreateDensityAttr(density)
            phys.CreateStaticFrictionAttr(friction[0])
            phys.CreateDynamicFrictionAttr(friction[1])
            phys.CreateRestitutionAttr(bounce)
            info.update(static=friction[0], dynamic=friction[1], restitution=bounce)
        if spring:
            _physx(material.GetPrim(), "Material", compliantContactStiffness=spring[0],
                   compliantContactDamping=spring[1])
            info.update(stiffness_N_m=spring[0], damping_Ns_m=spring[1])
        self.materials[name] = info

    def finish(self, names, *, tile_mm, pattern="moulded", seed=None, print_layer=False):
        """Apply one grain at a physical scale, with a separate colour image for each finish."""
        tint, normal, roughness = surface_maps(pattern, self.finish_seed if seed is None else seed)
        suffix = ("_" + pattern if self.textures else "") + self.texture_tag
        if print_layer:
            suffix = "_print" + self.texture_tag
        normal_path, rough_path = "normal"+suffix+".png", "roughness"+suffix+".png"
        if normal_path in self.textures and not print_layer:
            raise ValueError(f"{self.path} already defines {normal_path}")
        self.textures[normal_path] = normal
        self.textures[rough_path] = roughness
        for name in names:
            if name in self.tile_mm:
                raise ValueError(f"Duplicate finish for {self.path}/{name}")
            self.tile_mm[name] = tile_mm
            if pattern == "wood":
                self.wood.add(name)
            path = "/Looks/" + name
            surface = UsdShade.Shader.Get(self.looks, path + "/Surface")
            uv = UsdShade.Shader.Define(self.looks, path + "/UV")
            uv.CreateIdAttr("UsdPrimvarReader_float2")
            types = Sdf.ValueTypeNames
            uv.CreateInput("varname", types.Token).Set("st")
            coords = uv.CreateOutput("result", types.Float2)
            base = surface.GetInput("roughness").Get()
            colour = surface.GetInput("diffuseColor").Get()
            colour_path = f"basecolor_{name}{self.texture_tag}.png"
            self.textures[colour_path] = colour_map(colour, tint)
            # Share a raw roughness variation map; its midpoint is each material's own finish.
            for key, filename, space, attr_type, channel, output_type, scale, bias in (
                ("diffuseColor", colour_path, "sRGB", types.Color3f, "rgb", types.Float3, 1., 0.),
                ("normal", normal_path, "raw", types.Normal3f, "rgb", types.Float3, 2., -1.),
                ("roughness", rough_path, "raw", types.Float, "r", types.Float, .36, base-.18),
            ):
                tex = UsdShade.Shader.Define(self.looks, path + "/" + key)
                tex.CreateIdAttr("UsdUVTexture")
                tex.CreateInput("file", types.Asset).Set(Sdf.AssetPath("./" + filename))
                tex.CreateInput("sourceColorSpace", types.Token).Set(space)
                wrap = "clamp" if print_layer else "repeat"
                tex.CreateInput("wrapS", types.Token).Set(wrap)
                tex.CreateInput("wrapT", types.Token).Set(wrap)
                tex.CreateInput("scale", types.Float4).Set(Gf.Vec4f(scale, scale, scale, 1))
                tex.CreateInput("bias", types.Float4).Set(Gf.Vec4f(bias, bias, bias, 0))
                tex.CreateInput("st", types.Float2).ConnectToSource(coords)
                surface.CreateInput(key, attr_type).ConnectToSource(tex.CreateOutput(channel, output_type))

    def gloss(self, names, *, roughness=.06, ior=1.5):
        """Give adjoining print and substrate the same clear laminate, independent of the camera."""
        for name in names:
            surface = UsdShade.Shader.Get(self.looks, f"/Looks/{name}/Surface")
            surface.CreateInput("clearcoat", Sdf.ValueTypeNames.Float).Set(1.)
            surface.CreateInput("clearcoatRoughness", Sdf.ValueTypeNames.Float).Set(roughness)
            surface.CreateInput("ior", Sdf.ValueTypeNames.Float).Set(ior)

    def frame(self, name, pos):
        prim = UsdGeom.Xform.Define(self.geometry, self.root + "/" + name)
        prim.AddTranslateOp().Set(Gf.Vec3d(*(np.array(pos)*.001)))

    def _bind(self, prim, material, physics, *, contact_offset_mm=.04):
        mat = UsdShade.Material.Define(self.geometry, self.root + "/Looks/" + material)
        binding = UsdShade.MaterialBindingAPI.Apply(prim)
        if not physics:
            binding.Bind(mat)
            return
        if "static" not in self.materials[material]:
            raise ValueError(f"Missing contact properties for {material}")
        binding.Bind(mat, materialPurpose="physics")
        UsdGeom.Imageable(prim).CreateVisibilityAttr("invisible")
        UsdGeom.Imageable(prim).CreatePurposeAttr("guide")
        UsdPhysics.CollisionAPI.Apply(prim)
        # Predict fast contacts early enough for the solver without changing
        # the resting distance. Model dimensions are in mm, USD uses metres.
        if not np.isfinite(contact_offset_mm) or contact_offset_mm <= 0:
            raise ValueError(f"Invalid contact offset at {prim.GetPath()}")
        _physx(prim, "Collision", contactOffset=contact_offset_mm * .001, restOffset=0.)

    def _path(self, group, category, name):
        root = self.root
        if group:
            root += "/" + group
            UsdGeom.Xform.Define(self.geometry, root)
        UsdGeom.Scope.Define(self.geometry, root + "/" + category)
        path = root + "/" + category + "/" + name
        if self.geometry.GetPrimAtPath(path):
            raise ValueError(f"Duplicate geometry path: {path}")
        return path

    def _mesh(self, path, body):
        if body.is_empty() or body.volume() <= 0:
            raise ValueError(f"Invalid solid {path}: {body.status()}")
        mesh = body.to_mesh()
        points = mesh.vert_properties[:, :3]
        faces = mesh.tri_verts
        surface = UsdGeom.Mesh.Define(self.geometry, path)
        v = Vt.Vec3fArray.FromNumpy((points * .001).astype("float32"))
        surface.CreatePointsAttr(v)
        surface.CreateExtentAttr(surface.ComputeExtent(v))
        surface.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(faces), 3, "int32")))
        surface.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.ravel().astype("int32")))
        surface.CreateSubdivisionSchemeAttr("none")
        return surface, points, faces

    def convex_collider(self, name, body, material, group="", *, contact_offset_mm=.04, cook_scale=1.):
        """Cook narrow bevels at a larger local scale without moving any contact surface."""
        if not np.isfinite(cook_scale) or cook_scale <= 0:
            raise ValueError(f"Invalid convex cook scale for {name}: {cook_scale}")
        if cook_scale != 1.:
            body = body.scale((cook_scale,)*3)
        surface, _, _ = self._mesh(self._path(group, "Collision", name), body)
        self._bind(surface.GetPrim(), material, True, contact_offset_mm=contact_offset_mm)
        UsdPhysics.MeshCollisionAPI.Apply(surface.GetPrim()).CreateApproximationAttr("convexHull")
        if cook_scale != 1.:
            # PhysX reduces the hull before applying the mesh scale. Leave the
            # rigid body, its mass properties and both contact offsets in metres.
            surface.AddScaleOp().Set((1. / cook_scale,)*3)

    def capsule_collider(self, name, center, radius, length, material, group="", *,
                         axis="X", contact_offset_mm=.04):
        """Capsule in local coordinates. Length is the distance between endcap centres in mm."""
        if axis not in ("X", "Y", "Z"):
            raise ValueError(f"Invalid capsule axis: {axis}")
        capsule = UsdGeom.Capsule.Define(self.geometry, self._path(group, "Collision", name))
        capsule.CreateAxisAttr(axis)
        capsule.CreateRadiusAttr(.001 * radius)
        capsule.CreateHeightAttr(.001 * length)
        capsule.AddTranslateOp().Set(Gf.Vec3d(*(np.array(center) * .001)))
        self._bind(capsule.GetPrim(), material, True, contact_offset_mm=contact_offset_mm)

    def _surface(self, path, body, material, uv=None):
        if not self.looks.GetPrimAtPath("/Looks/" + material):
            raise ValueError(f"Missing material for {path}/{material}")
        surface, points, faces = self._mesh(path, body)
        self._bind(surface.GetPrim(), material, False)
        solid = trimesh.Trimesh(points.astype(float) * .001, faces, process=False)
        if uv is not None:
            uv = uv(points)[faces]
        elif material in self.tile_mm:
            axis = np.argmax(np.abs(solid.face_normals), axis=1)
            axes = np.array([[1, 2], [0, 2], [0, 1]])[axis]
            if material in self.wood:
                # Grain runs along U. Cut each rail along its longest visible dimension.
                span = np.ptp(points, axis=0)
                swap = span[axes[:, 0]] < span[axes[:, 1]]
                axes[swap] = axes[swap, ::-1]
            uv = np.take_along_axis(points[faces], axes[:, None, :], axis=2) / self.tile_mm[material]
        if uv is not None:
            st = UsdGeom.PrimvarsAPI(surface).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                          UsdGeom.Tokens.faceVarying)
            st.Set(Vt.Vec2fArray.FromNumpy(uv.reshape(-1, 2).astype("float32")))
        return surface, solid

    def detail(self, name, body, material, group="", *, uv=None, angle=28):
        """Relief on an existing component. Bulk and contacts stay on the underlying stock."""
        path = self._path(group, "Finish", name)
        surface, solid = self._surface(path, body, material, uv)
        if angle:
            normals = smooth_normals(solid, path, angle)
            if normals is not None:
                surface.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals))
                surface.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)

    def part(self, name, body, material, group="", *, uv=None):
        path = self._path(group, "Visuals", name)
        _, solid = self._surface(path, body, material, uv)
        solid.density = self.materials[material]["density_kg_m3"]
        if not solid.is_volume or not np.isclose(solid.volume*1e9, body.volume(), rtol=.001):
            raise ValueError(f"Invalid mass geometry for {name}")
        self.parts[path] = (solid, material, group)

    def collider(self, name, center, size, material, group="", angles=None, *, contact_offset_mm=.04):
        path = self._path(group, "Collision", name)
        cube = UsdGeom.Cube.Define(self.geometry, path)
        cube.CreateSizeAttr(1.)
        cube.AddTranslateOp().Set(Gf.Vec3d(*(np.array(center)*.001)))
        if angles:
            cube.AddOrientOp().Set(_quat(Rotation.from_euler("xyz", angles, degrees=True).as_matrix()))
        cube.AddScaleOp().Set(Gf.Vec3f(*(np.array(size)*.001)))
        self._bind(cube.GetPrim(), material, True, contact_offset_mm=contact_offset_mm)

    def _inertia(self, root):
        mass, centers, tensors = [], [], []
        for solid, _, group in self.parts.values():
            center, inertia = solid.center_mass, solid.moment_inertia
            if group:
                # Use the same rigid transform as the visible and colliding parts.
                frame = UsdGeom.Xformable(root.GetChild(group))
                pose = np.asarray(frame.GetLocalTransformation()).T
                rotation = pose[:3, :3]
                center = rotation @ center + pose[:3, 3]
                inertia = rotation @ inertia @ rotation.T
            mass.append(solid.mass)
            centers.append(center)
            tensors.append(inertia)
        com = np.average(centers, axis=0, weights=mass)
        # Parallel axis theorem, followed by a right-handed principal frame.
        tensor = sum(tensors)
        for m, p in zip(mass, centers):
            r = p - com
            tensor += m * (np.dot(r, r)*np.eye(3) - np.outer(r, r))
        moments, axes = np.linalg.eigh(tensor)
        if np.linalg.det(axes) < 0:
            axes[:, 2] *= -1
        api = UsdPhysics.MassAPI(root)
        api.CreateMassAttr(sum(mass))
        api.CreateCenterOfMassAttr(Gf.Vec3f(*com))
        api.CreateDiagonalInertiaAttr(Gf.Vec3f(*moments))
        api.CreatePrincipalAxesAttr(_quat(axes))
        return {"mass_g": round(float(sum(mass))*1000, 5), "com_mm": (com*1000).round(5).tolist(),
                "inertia_at_com_kg_m2": tensor.round(13).tolist()}

    def export(self, notes, sources, variants=None, *, variant_set="layout"):
        """Each variant maps part groups to (x, y, z[, yaw]) in mm and degrees."""
        folder = self.path / "material"
        folder.mkdir(parents=True, exist_ok=True)
        for filename, image in self.textures.items():
            image.save(folder / filename)
        self.looks.GetRootLayer().Export(str(folder / "material.usda"))
        self.geometry.GetRootLayer().Export(str(self.path / "geometry.usdc"))
        stage = Usd.Stage.CreateNew(str(self.path / "object.usda"))
        UsdGeom.SetStageMetersPerUnit(stage, 1)
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
        root = UsdGeom.Xform.Define(stage, self.root).GetPrim()
        stage.SetDefaultPrim(root)
        root.GetReferences().AddReference("./geometry.usdc")
        UsdGeom.Scope.Define(stage, self.root + "/Looks").GetPrim().GetReferences().AddReference(
            "./material/material.usda")
        UsdPhysics.RigidBodyAPI.Apply(root)
        UsdPhysics.MassAPI.Apply(root)
        _physx(root, "RigidBody", enableCCD=True, solverPositionIterationCount=48,
               solverVelocityIterationCount=4, linearDamping=.02, angularDamping=.05)
        props = {"materials": self.materials, "bodies": {}}
        if variants:
            slots = root.GetVariantSets().AddVariantSet(variant_set)
        for name, positions in (variants or {"default": {}}).items():
            if variants:
                slots.AddVariant(name)
                slots.SetVariantSelection(name)
            with slots.GetVariantEditContext() if variants else nullcontext():
                for group, pos in positions.items():
                    if len(pos) not in (3, 4) or not root.GetChild(group):
                        raise ValueError(f"Invalid group transform in {self.root}/{name}: {group} = {pos}")
                    prim = UsdGeom.Xform.Define(stage, self.root + "/" + group)
                    prim.AddTranslateOp().Set(Gf.Vec3d(*(np.array(pos[:3])*.001)))
                    if len(pos) == 4:
                        prim.AddRotateZOp().Set(float(pos[3]))
                props["bodies"][name] = self._inertia(root)
        if variants:
            slots.SetVariantSelection(next(iter(variants)))
        props["parts"] = {path.split("/", 2)[-1]: {"material": mat, "volume_mm3": round(float(s.volume)*1e9, 4),
                          "mass_g": round(float(s.mass)*1000, 6)} for path, (s, mat, _) in self.parts.items()}
        if any(p.GetName() == "Finish" for p in self.geometry.Traverse()):
            notes = [*notes, "Finish contains visible relief and printed films. Mass and contacts "
                     "are approximated by the underlying bulk components and their collision shapes."]
        save_product(stage, self.path, notes, sources, props)
        print(self.path.name, props["bodies"])


USB_DRAWING = "https://usb.org/sites/default/files/CabConn_Legacy_3_1_Compliance_Rev_1_1.pdf#page=32"
REFERENCES = [
    USB_DRAWING,
    "https://www.polyplastics.com/Gidb/GradeInfoDownloadAction.do?_LOCALE=ENGLISH&fileNo=1&gradeId=1937&langId=1",
    "https://matweb.com/search/DataSheet.aspx?MatGUID=13425fd26ee34b818ea9d940eaa51a8a",
]


def connector_materials(model):
    model.material("Nickel", (.61, .64, .67), .26, .95, 7900, (.32, .23))
    model.material("BluePBT", (.008, .125, .74), .33, 0, 1310, (.32, .23))
    model.material("PlatedCopper", (.92, .54, .15), .28, .92, 8800)
    model.material("FR4", (.009, .055, .043), .46, 0, 1850, (.35, .26))
    model.material("IC", (.015, .016, .019), .58, .04, 2200)


def usb_mark():
    """Printed trident in XY pointing towards -X."""
    mark = box(0, 0, 0, 6.7, .4, .028)
    for sign, x in ((1, -.55), (-1, .65)):
        mark += box(0, 0, 0, 3.08, .38, .028).rotate((0, 0, -sign*45)).translate((x, sign, 0))
        mark += box(x-1.7, sign*2, 0, 1.4, .38, .028)
    mark += Manifold.cylinder(.028, .94, circular_segments=28, center=True).translate((3.3, 0, 0))
    mark += Manifold.cylinder(.028, .59, circular_segments=28, center=True).translate((-1.8, -2, 0))
    mark += box(-3.1, 2, 0, 1.16, 1.16, .028)
    return mark + CrossSection([[(-4.9, 0), (-3.1, -.97), (-3.1, .97)]]).extrude(.028).translate((0, 0, -.014))
