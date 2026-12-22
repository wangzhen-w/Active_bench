"""Editable static furniture. Dimensions in millimetres, USD output in metres."""

import os
from pathlib import Path

from manifold3d import Manifold
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt
import trimesh

from code_assets_gen.normals import smooth_normals
from env.paths import ASSETS


def cylinder(x, y, z, radius, height, segments=64):
    return Manifold.cylinder(height, radius, circular_segments=segments, center=True).translate((x, y, z))


def _layer(root):
    stage = Usd.Stage.CreateInMemory()
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/" + root).GetPrim())
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    return stage


class StaticModel:
    """Keep light parameters and texture references editable, geometry in a sibling USD layer."""

    def __init__(self, folder, name, root, materials, description):
        self.path = Path(folder) / (name + ".usda")
        self.sources = materials
        self.description = description
        self.geom = _layer(root)
        self.materials = {}
        self.root = "/" + root
        UsdGeom.Scope.Define(self.geom, self.root + "/Looks")
        for slot, source in materials.items():
            path = self.root + "/Looks/" + slot
            self.materials[slot] = UsdShade.Material.Define(self.geom, path)

    def part(self, name, solid, material, *, collision=None, tile_mm=1000., grain_y=False):
        """Map the three principal planes at a common repeat length, including side grain."""
        path = self.root + "/" + name
        if self.geom.GetPrimAtPath(path) or solid.is_empty() or solid.volume() <= 0:
            raise ValueError(f"Duplicate or invalid geometry at {path}")
        data = solid.to_mesh()
        points = data.vert_properties[:, :3]
        faces = data.tri_verts
        mesh = UsdGeom.Mesh.Define(self.geom, path)
        v = Vt.Vec3fArray.FromNumpy((points * .001).astype("float32"))
        mesh.CreatePointsAttr(v)
        mesh.CreateExtentAttr(mesh.ComputeExtent(v))
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(faces), 3, "int32")))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.ravel().astype("int32")))
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        xyz = points[faces]
        normals = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
        smooth = smooth_normals(trimesh.Trimesh(points, faces, process=False), path, 29)
        if smooth is not None:
            mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(smooth))
            mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)
        major = np.argmax(abs(normals), axis=1)
        axes = np.array([[1, 2], [0, 2], [0, 1]])[major]
        if grain_y:
            # Follow the edge-glued strips over both long edges. Keep the X coordinate
            # across the two end faces so the glue lines continue through the thickness.
            axes[major == 0] = (2, 1)
        uv = np.take_along_axis(xyz, axes[:, None, :], axis=2)
        if grain_y:
            for axis in (0, 1):
                side = major == axis
                sign = np.sign(normals[side, axis, None])
                uv[side, :, axis] = xyz[side, :, axis] + sign*(points[:, 2].max()-xyz[side, :, 2])
        uv = uv / tile_mm + .5
        st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                    UsdGeom.Tokens.faceVarying)
        st.Set(Vt.Vec2fArray.FromNumpy(uv.reshape(-1, 2).astype("float32")))
        prim = mesh.GetPrim()
        binding = UsdShade.MaterialBindingAPI.Apply(prim)
        binding.Bind(self.materials[material])
        if collision is not None:
            binding.Bind(self.materials[material], materialPurpose="physics")
            UsdPhysics.CollisionAPI.Apply(prim)
            UsdPhysics.MeshCollisionAPI.Apply(prim).CreateApproximationAttr(collision)

    def box_collider(self, name, center, size, material):
        shape = UsdGeom.Cube.Define(self.geom, self.root + "/" + name)
        shape.CreateSizeAttr(1.)
        shape.AddTranslateOp().Set(Gf.Vec3d(*(np.array(center) * .001)))
        shape.AddScaleOp().Set(Gf.Vec3f(*(np.array(size) * .001)))
        shape.CreateVisibilityAttr("invisible")
        shape.CreatePurposeAttr("guide")
        UsdPhysics.CollisionAPI.Apply(shape.GetPrim())
        UsdShade.MaterialBindingAPI.Apply(shape.GetPrim()).Bind(self.materials[material], materialPurpose="physics")

    def save(self):
        geo = self.path.parent / "models" / self.path.with_suffix(".usdc").name
        geo.parent.mkdir(exist_ok=True, parents=True)
        self.geom.GetRootLayer().Export(str(geo))
        stage = Usd.Stage.CreateNew(str(self.path))
        stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, self.root).GetPrim())
        UsdGeom.SetStageMetersPerUnit(stage, 1)
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        stage.GetRootLayer().documentation = self.description
        stage.GetDefaultPrim().GetReferences().AddReference("./models/" + geo.name)
        for slot, source in self.sources.items():
            relpath = os.path.relpath(ASSETS / "material" / source / "material.usda", self.path.parent)
            look = UsdShade.Material.Get(stage, self.root + "/Looks/" + slot)
            look.GetPrim().GetReferences().AddReference(relpath)
        stage.GetRootLayer().Save()
        print(f"Built {self.path.name}")
        return stage
