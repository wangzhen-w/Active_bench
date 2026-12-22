"""Check the installed appearance layers independently of the benchmark's physics and controllers."""

from hashlib import sha256
from pathlib import Path
import unittest

import numpy as np
from PIL import Image
import yaml

from env.paths import ASSETS


class ScanTests(unittest.TestCase):
    def test_original_images_match_the_attribution_manifest(self):
        manifest = Path(__file__).parents[2] / "code_assets_gen/finishes/scans.yaml"
        data = yaml.safe_load(manifest.read_text())
        self.assertEqual(data["license"], "CC0-1.0")
        files = set()
        for name, entry in data["scans"].items():
            with self.subTest(scan=name):
                self.assertTrue(entry["authors"])
                self.assertEqual(entry["source"], f"https://polyhaven.com/a/{name}")
                self.assertEqual(set(entry["files"]), {"Diffuse", "Rough", "nor_gl"})
                for source in entry["files"].values():
                    path = ASSETS / "material/scans" / Path(source["url"]).name
                    self.assertEqual(sha256(path.read_bytes()).hexdigest(), source["sha256"])
                    files.add(path)
        self.assertEqual(files, set((ASSETS / "material/scans").glob("*.jpg")))


class CoatingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import pxr.Usd  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_registered_room_textures_share_a_uv_transform(self):
        from pxr import Usd, UsdShade
        from code_assets_gen.finishes.build import RECIPES

        for name, (_, tiling, metal, _) in RECIPES.items():
            with self.subTest(finish=name):
                folder = ASSETS / "material" / name
                stage = Usd.Stage.Open(str(folder / "material.usda"))
                shader = UsdShade.Material(stage.GetDefaultPrim()).ComputeSurfaceSource()[0]
                self.assertAlmostEqual(shader.GetInput("metallic").Get(), metal)
                mdl = (folder / (name + ".mdl")).read_text()
                sizes, coords = set(), set()
                for channel, image, space in (("diffuseColor", "basecolor.png", "sRGB"),
                                              ("roughness", "roughness.png", "raw"),
                                              ("normal", "normal_gl.png", "raw")):
                    texture, port, _ = shader.GetInput(channel).GetConnectedSource()
                    self.assertEqual(port, "r" if channel == "roughness" else "rgb")
                    self.assertEqual(texture.GetInput("sourceColorSpace").Get(), space)
                    self.assertEqual(Path(texture.GetInput("file").Get().resolvedPath), folder / image)
                    self.assertIn(f'"./{image}"', mdl)
                    source = texture.GetInput("st").GetConnectedSource()[0]
                    np.testing.assert_allclose(list(source.GetInput("scale").Get()), [tiling]*2)
                    coords.add(source.GetPrim().GetPath())
                    with Image.open(folder / image) as pixels:
                        sizes.add(pixels.size)
                        self.assertEqual(pixels.mode, "L" if channel == "roughness" else "RGB")
                self.assertEqual(len(coords), 1)
                self.assertEqual(len(sizes), 1)

    def check_layer(self, folder):
        """A finish layer may only add shading, UVs, normals or face selections."""
        from pxr import Sdf

        layer = Sdf.Layer.FindOrOpen(str(folder / "finishes.usdc"))
        self.assertTrue(layer)
        paths = []
        layer.Traverse("/", paths.append)
        for path in paths:
            spec = layer.GetObjectAtPath(path)
            if isinstance(spec, Sdf.PrimSpec):
                self.assertIn(spec.typeName, ("", "GeomSubset", "Material", "Shader"))
            elif isinstance(spec, Sdf.PropertySpec) and not spec.name.startswith(("inputs:", "outputs:")):
                self.assertIn(spec.name, {"info:id", "normals", "indices", "familyName", "elementType",
                                          "primvars:st", "material:binding", "subsetFamily:materialBind:familyType"})

    def check_uv(self, mesh):
        from pxr import UsdGeom

        st = UsdGeom.PrimvarsAPI(mesh).GetPrimvar("st")
        self.assertEqual(st.GetInterpolation(), UsdGeom.Tokens.faceVarying)
        uv = np.asarray(st.Get())
        self.assertEqual(uv.shape, (len(mesh.GetFaceVertexIndicesAttr().Get()), 2))
        self.assertTrue(np.isfinite(uv).all())

    def test_robot_coatings_resolve_on_visual_meshes(self):
        from pxr import Usd, UsdGeom, UsdPhysics, UsdShade
        from code_assets_gen.robot_finishes import SOURCES

        for name in SOURCES:
            folder = ASSETS / "robot" / name
            with self.subTest(robot=name):
                self.check_layer(folder)
                stage = Usd.Stage.Open(str(folder / "robot.usda"))
                painted = 0
                for prim in stage.Traverse():
                    if not prim.IsA(UsdGeom.Mesh):
                        continue
                    mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
                    if not mat:
                        continue
                    surface = mat.ComputeSurfaceSource()[0]
                    if not surface or surface.GetPrim().GetName() != "Coating":
                        continue
                    painted += 1
                    self.assertIn("/visuals/", str(prim.GetPath()))
                    self.assertFalse(prim.HasAPI(UsdPhysics.CollisionAPI))
                    mdl = mat.GetSurfaceOutput("mdl")
                    self.assertFalse(mdl and mdl.HasConnectedSource())
                    self.check_uv(UsdGeom.Mesh(prim))
                    for channel in ("roughness", "normal"):
                        texture = surface.GetInput(channel).GetConnectedSource()[0]
                        self.assertEqual(texture.GetInput("sourceColorSpace").Get(), "raw")
                        self.assertTrue(texture.GetInput("file").Get().resolvedPath)
                self.assertGreater(painted, 0)

    def test_runtime_camera_cover_preserves_the_mesh_and_partitions_every_face(self):
        from pxr import Usd, UsdGeom, UsdShade
        from code_assets_gen.camera_finishes import PANELS

        for name in (*PANELS, "gemini_345lg"):
            folder = ASSETS / "camera" / name
            with self.subTest(camera=name):
                self.check_layer(folder)
                source = Usd.Stage.Open(str(folder / f"{name}.usda"))
                runtime = Usd.Stage.Open(str(folder / f"{name}.usdc"))
                seen = set()
                for prim in runtime.Traverse():
                    if not prim.IsA(UsdGeom.Mesh):
                        continue
                    mesh = UsdGeom.Mesh(prim)
                    reference = source.GetPrimAtPath(prim.GetPath())
                    for field in ("points", "faceVertexIndices", "faceVertexCounts"):
                        self.assertEqual(prim.GetAttribute(field).Get(), reference.GetAttribute(field).Get())
                    indices = []
                    for part in UsdGeom.Subset.GetGeomSubsets(UsdGeom.Imageable(prim), "face", "materialBind"):
                        material = UsdShade.MaterialBindingAPI(part.GetPrim()).ComputeBoundMaterial()[0]
                        key = part.GetPrim().GetName()
                        self.assertEqual(material.GetPrim().GetName(), key)
                        seen.add(key)
                        indices.extend(part.GetIndicesAttr().Get())
                        if key == "Glass" and name in PANELS:
                            self.check_uv(mesh)
                            shader = material.ComputeSurfaceSource()[0]
                            tex = shader.GetInput("diffuseColor").GetConnectedSource()[0]
                            self.assertEqual(Path(tex.GetInput("file").Get().resolvedPath), folder / "windows.png")
                    self.assertEqual(sorted(indices), list(range(len(mesh.GetFaceVertexCountsAttr().Get()))))
                self.assertEqual(seen, {"Shell", "Glass", "Bezel"})
