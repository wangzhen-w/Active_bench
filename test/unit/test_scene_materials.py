"""Check the surfaces selected by room and table collisions in the fully composed USD."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import yaml

from env.paths import ASSETS
from env.scene.composition import compose_scene, load_room
from env.scene.layout import choices
from test.layouts.scenes import wide_preset


class ContactMaterials(unittest.TestCase):
    def setUp(self):
        try:
            import pxr.Usd  # noqa: F401 - probe the optional USD bindings
        except ImportError:
            self.skipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_sample_labels_match_the_library(self):
        from code_assets_gen.scene_materials import SURFACES

        groups = yaml.safe_load((Path(__file__).parents[1] / "gallery" / "material_labels.yaml").read_text())
        labels = [name for entries in groups.values() for name in entries]
        self.assertCountEqual(labels, list(SURFACES))

    def test_gallery_samples_have_stable_independent_bindings(self):
        from pxr import Usd, UsdGeom, UsdShade
        from code_assets_gen.scene_materials import SURFACES
        from test.gallery.render_material_samples import install_sample, material_record, sample_model

        with TemporaryDirectory() as folder:
            stage = Usd.Stage.CreateInMemory()
            fixture = sample_model(Path(folder))
            bound = set()
            for name, surface in SURFACES.items():
                with self.subTest(material=name):
                    board, record = install_sample(stage, name, fixture)
                    self.assertEqual(board.ComputeVisibility(), UsdGeom.Tokens.inherited)
                    self.assertEqual(record["density"], surface.density)
                    coupon = board.GetPrim().GetChild("Coupon")
                    unshadowed = coupon.GetAttribute("primvars:doNotCastShadows")
                    self.assertEqual(bool(unshadowed and unshadowed.Get()), name in ("clear_glass", "thin_window_glass"))
                    materials = []
                    for shape in ("Sphere", "Coupon"):
                        mesh = board.GetPrim().GetChild(shape)
                        materials.append(UsdShade.MaterialBindingAPI(mesh).ComputeBoundMaterial()[0])
                    self.assertEqual(materials[0].GetPath(), materials[1].GetPath())
                    self.assertNotIn(materials[0].GetPath(), bound)
                    bound.add(materials[0].GetPath())
                    shader = materials[0].ComputeSurfaceSource()[0]
                    layers = {spec.layer.realPath for spec in shader.GetPrim().GetPrimStack()}
                    source = str(ASSETS / "material" / name / "material.usda")
                    self.assertEqual(layers, {source})
                    isolated = Usd.Stage.Open(source)
                    self.assertEqual(record, material_record(isolated.GetDefaultPrim()))

    def test_regular_surface_detail(self):
        import numpy as np
        from PIL import Image
        from pxr import Usd, UsdShade

        from code_assets_gen.surface_details import FINISHES

        for name, spec in FINISHES.items():
            with self.subTest(material=name):
                folder = ASSETS / "material" / name
                stage = Usd.Stage.Open(str(folder / "material.usda"))
                shader = UsdShade.Material(stage.GetDefaultPrim()).ComputeSurfaceSource()[0]
                for channel in ("normal", "roughness"):
                    tex = UsdShade.Shader(shader.GetInput(channel).GetConnectedSource()[0].GetPrim())
                    self.assertEqual(tex.GetInput("sourceColorSpace").Get(), "raw")
                    scale = tex.GetInput("st").GetConnectedSource()[0].GetInput("scale").Get()
                    np.testing.assert_allclose(scale, [1000 / spec.repeat_mm] * 2, rtol=1e-6)
                self.assertFalse(shader.GetInput("diffuseColor").HasConnectedSource())
                with Image.open(folder / "normal_gl.png") as image:
                    n = np.array(image, dtype=np.float32) / 127.5 - 1.
                self.assertTrue(np.all(n[:, :, 2] > 0.))
                self.assertGreater(float(n[:, :, :2].std()), .003)
                np.testing.assert_allclose(np.linalg.norm(n, axis=-1), 1., atol=.007)
                with Image.open(folder / "roughness.png") as image:
                    rough = np.array(image, dtype=np.float32) / 255.
                self.assertAlmostEqual(float(rough.mean()), shader.GetInput("roughness").Get(), delta=.002)
                self.assertAlmostEqual(float(rough.std()), spec.variation, delta=.001)

    def test_library(self):
        from pxr import Sdf, Usd, UsdPhysics, UsdShade

        from code_assets_gen.scene_materials import SURFACES

        files = {p.parent.name: p for p in (ASSETS / "material").glob("*/material.usda")}
        self.assertEqual(set(files), set(SURFACES))
        for name, path in files.items():
            with self.subTest(material=name):
                stage = Usd.Stage.Open(str(path))
                root = stage.GetDefaultPrim()
                self.assertTrue(root.IsA(UsdShade.Material))
                surface = UsdShade.Material(root)
                self.assertTrue(surface.ComputeSurfaceSource()[0])
                self.assertTrue(surface.ComputeSurfaceSource("mdl")[0])
                for prim in stage.Traverse():
                    for attr in prim.GetAuthoredAttributes():
                        if attr.GetTypeName() == Sdf.ValueTypeNames.Asset:
                            source = attr.Get()
                            self.assertTrue(source and source.resolvedPath, str(attr.GetPath()))
                api = UsdPhysics.MaterialAPI(root)
                target = SURFACES[name]
                self.assertTrue(api)
                self.assertTrue(target.static >= target.dynamic > 0 and 0 <= target.restitution <= 1)
                self.assertEqual(api.GetDensityAttr().Get(), target.density)
                self.assertAlmostEqual(api.GetStaticFrictionAttr().Get(), target.static)
                self.assertAlmostEqual(api.GetDynamicFrictionAttr().Get(), target.dynamic)
                self.assertAlmostEqual(api.GetRestitutionAttr().Get(), target.restitution)

    def verify_contacts(self, stage):
        from pxr import UsdPhysics, UsdShade

        for prim in stage.Traverse():
            if not prim.HasAPI(UsdPhysics.CollisionAPI):
                continue
            binding = UsdShade.MaterialBindingAPI(prim)
            material = binding.ComputeBoundMaterial("physics")[0]
            with self.subTest(shape=str(prim.GetPath())):
                self.assertTrue(material, "No contact material")
                self.assertTrue(material.GetPrim().HasAPI(UsdPhysics.MaterialAPI), str(material.GetPath()))
                visual = binding.ComputeBoundMaterial()[0]
                if visual:
                    self.assertEqual(visual.GetPath(), material.GetPath())

    def test_all_rooms_and_table_shapes(self):
        from pxr import Usd

        assets = choices()
        for room in assets["room"]:
            stage = load_room(Usd.Stage.CreateInMemory(), room)
            for table in assets["table"]:
                with self.subTest(room=room, table=table):
                    stage.GetDefaultPrim().GetVariantSet("table").SetVariantSelection(table)
                    self.verify_contacts(stage)

    def test_changed_finishes_and_invisible_proxies_follow_the_selection(self):
        from pxr import Usd, UsdPhysics, UsdShade

        from code_assets_gen.scene_materials import SURFACES
        from test.gallery.render_material_samples import material_record

        with TemporaryDirectory() as folder:
            preset = wide_preset(folder)
            for table in preset.assets["table"]:
                with self.subTest(table=table):
                    stage = compose_scene(Usd.Stage.CreateInMemory(), scene_config=preset, table=table,
                                          mode="random", seed=0, room="maker_workshop",
                                          finish="black_rubber", floor="slate", wall="warm_plaster")
                    self.verify_contacts(stage)
                    surfaces = ["/World/Table/island"] if table == "robot_island" else ["/World/Table/tabletop"]
                    if table == "annular_table":
                        surfaces.append("/World/Table/island")
                    checks = [(path, "black_rubber") for path in surfaces] + [("/World/Ground", "slate")]
                    for path, name in checks:
                        prim = stage.GetPrimAtPath(path)
                        material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")[0]
                        original = Usd.Stage.Open(str(ASSETS / "material" / name / "material.usda"))
                        self.assertEqual(material_record(material.GetPrim()), material_record(original.GetDefaultPrim()))
                        self.assertAlmostEqual(UsdPhysics.MaterialAPI(material.GetPrim()).GetDynamicFrictionAttr().Get(),
                                               SURFACES[name].dynamic)
