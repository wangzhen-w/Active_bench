"""Mass properties, dimensions and material bindings shared by task assets."""

import unittest

import numpy as np
from scipy.spatial.transform import Rotation
import yaml

from env.paths import ASSETS
from tasks.registry import list_tasks, load_task


class ObjectTests(unittest.TestCase):
    def setUp(self):
        try:
            import pxr.Usd  # noqa: F401 - probe the optional USD bindings
        except ImportError:
            self.skipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_duplicate_parts_cannot_overwrite_geometry_or_mass(self):
        from code_assets_gen.objects.model import Model, box

        model = Model("sample", "Sample")
        model.material("Acrylic", (.9, .8, .7), .3, 0, 1190)
        model.part("Back", box(0, 0, 0, 8, 4, 2), "Acrylic")
        with self.assertRaisesRegex(ValueError, "Duplicate geometry path: /Sample/Visuals/Back"):
            model.part("Back", box(0, 0, 0, 1, 1, 1), "Acrylic")

    def test_dimensions(self):
        from pxr import Usd, UsdGeom

        for name, dimensions in (
            # Including the front button. The I/O modules sit flush with the rear.
            ("mini_pc", [140.88, 120, 140.055]),
            ("usb_drive", [60, 19, 9.646]),
            ("domino_board", [118, 272, 60]),
            ("monitor_riser", [246, 420, 90]),
            ("domino_rack", [70, 176, 65.03]),
            ("domino_tile", [80, 40, 16]),
        ):
            stage = Usd.Stage.Open(str(ASSETS / "object" / name / "object.usda"))
            cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
            size = cache.ComputeLocalBound(stage.GetDefaultPrim()).ComputeAlignedBox().GetSize()
            np.testing.assert_allclose(np.array(size)*1000, dimensions, atol=.01)

    def test_mass_and_materials_on_exported_geometry(self):
        from pxr import Usd, UsdGeom, UsdPhysics
        from code_assets_gen.objects.model import DESCRIPTIONS

        products = {obj.entry.parent for name in list_tasks() for obj in load_task(name).config.objects.values()}
        self.assertTrue(products)
        for product in sorted(products):
            for entry in sorted(product.rglob("object.usda")):
                key = entry.parent.relative_to(ASSETS / "object").as_posix()
                with self.subTest(asset=key):
                    data = yaml.safe_load(entry.with_name("properties.yaml").read_text())
                    stage = Usd.Stage.Open(str(entry))
                    root = stage.GetDefaultPrim()
                    self.assertTrue(root and data["description"].strip())
                    self.assertEqual(DESCRIPTIONS[key], data["description"])
                    self.assertEqual(root.GetDocumentation(), data["description"])
                    self.assertTrue(stage.GetRootLayer().documentation)
                    self.assertTrue({"references", "assumptions"}.isdisjoint(data))
                    self.assertEqual(UsdGeom.GetStageMetersPerUnit(stage), 1)
                    self.assertEqual(UsdPhysics.GetStageKilogramsPerUnit(stage), 1)
                    self.assertEqual(UsdGeom.GetStageUpAxis(stage), UsdGeom.Tokens.z)
                    if "links" in data:
                        links = [p.GetName() for p in root.GetChildren() if p.HasAPI(UsdPhysics.RigidBodyAPI)]
                        self.assertCountEqual(links, data["links"])
                    else:
                        self.assertTrue(root.HasAPI(UsdPhysics.RigidBodyAPI))
                        self.check_mass(root, data)
                        self.check_materials(stage, entry.parent.name, data["materials"])

    def check_mass(self, root, data):
        from pxr import UsdPhysics

        total = 0.
        for part in data["parts"].values():
            density = data["materials"][part["material"]]["density_kg_m3"]
            mass = part["volume_mm3"]*density*1e-6
            self.assertGreater(mass, 0)
            self.assertAlmostEqual(mass, part["mass_g"], delta=1e-6)
            total += mass
        for variant, props in data["bodies"].items():
            if variant != "default":
                sets = [root.GetVariantSet(s) for s in root.GetVariantSets().GetNames()]
                variants, = [v for v in sets if set(v.GetVariantNames()) == set(data["bodies"])]
                self.assertTrue(variants.SetVariantSelection(variant))
            api = UsdPhysics.MassAPI(root)
            # USD stores kilograms in a float32. At appliance scale half an ULP
            # alone exceeds the gram tolerance used for rounded part metadata.
            rounding_g = float(np.spacing(np.float32(total / 1000))) * 500
            self.assertAlmostEqual(api.GetMassAttr().Get()*1000, total, delta=.0002 + rounding_g)
            self.assertAlmostEqual(props["mass_g"], total, delta=.0001)
            np.testing.assert_allclose(np.array(api.GetCenterOfMassAttr().Get())*1000, props["com_mm"], atol=1e-5)
            quat = api.GetPrincipalAxesAttr().Get()
            axes = Rotation.from_quat([*quat.GetImaginary(), quat.GetReal()]).as_matrix()
            moments = np.asarray(api.GetDiagonalInertiaAttr().Get())
            self.assertTrue((moments > 0).all())
            self.assertLessEqual(2*moments.max(), moments.sum())
            tensor = axes @ np.diag(moments) @ axes.T
            # Metadata rounds to 13 decimal places and USD stores the axes as float32.
            np.testing.assert_allclose(tensor, props["inertia_at_com_kg_m2"], atol=5.1e-14+moments.max()*2e-7)

    def check_materials(self, stage, name, materials):
        from pxr import UsdGeom, UsdPhysics, UsdShade

        textures, colliders, visible = set(), 0, 0
        for prim in stage.Traverse():
            if prim.IsA(UsdGeom.Mesh) and not prim.HasAPI(UsdPhysics.CollisionAPI):
                visible += 1
                mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
                surface = mat.ComputeSurfaceSource()[0]
                self.assertEqual(surface.GetIdAttr().Get(), "UsdPreviewSurface")
                if surface.GetInput("normal"):
                    for key in ("diffuseColor", "normal", "roughness"):
                        node, channel, _ = surface.GetInput(key).GetConnectedSource()
                        self.assertEqual(UsdShade.Shader(node.GetPrim()).GetIdAttr().Get(), "UsdUVTexture")
                        self.assertTrue(node.GetInput("st").HasConnectedSource())
                        self.assertEqual(channel, "r" if key == "roughness" else "rgb")
                        space = "sRGB" if key == "diffuseColor" else "raw"
                        self.assertEqual(node.GetInput("sourceColorSpace").Get(), space)
                    self.assertTrue(UsdGeom.PrimvarsAPI(prim).GetPrimvar("st").HasValue())
            if prim.GetAttribute("inputs:file"):
                asset = prim.GetAttribute("inputs:file").Get()
                self.assertTrue(asset.resolvedPath)
                textures.add(asset.path)
            if prim.HasAPI(UsdPhysics.CollisionAPI):
                colliders += 1
                mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")[0]
                phys = UsdPhysics.MaterialAPI(mat.GetPrim())
                expected = materials[mat.GetPrim().GetName()]
                self.assertAlmostEqual(phys.GetStaticFrictionAttr().Get(), expected["static"])
                self.assertAlmostEqual(phys.GetDynamicFrictionAttr().Get(), expected["dynamic"])
                self.assertAlmostEqual(phys.GetRestitutionAttr().Get(), expected["restitution"])
                self.assertAlmostEqual(phys.GetDensityAttr().Get(), expected["density_kg_m3"], delta=.001)
                self.assertGreater(phys.GetDensityAttr().Get(), 0)
                self.assertGreater(phys.GetDynamicFrictionAttr().Get(), 0)
                self.assertGreaterEqual(phys.GetStaticFrictionAttr().Get(), phys.GetDynamicFrictionAttr().Get())
                self.assertAlmostEqual(prim.GetAttribute("physxCollision:contactOffset").Get(), .00004)
                self.assertEqual(prim.GetAttribute("physxCollision:restOffset").Get(), 0.)
        self.assertGreater(visible, 0)
        self.assertGreater(colliders, 0)
        tag = "_" + name if name[-1].isdigit() else ""
        self.assertTrue({f"./normal{tag}.png", f"./roughness{tag}.png"} <= textures)
        if tag:
            self.assertTrue(all(path.endswith(f"{tag}.png") for path in textures))
        self.assertTrue(any(path.startswith("./basecolor_") for path in textures))
        if name in {"mini_pc", "usb_drive", "domino_board", "domino_tile"}:
            if name == "domino_tile":
                self.assertEqual(colliders, 1)
            else:
                self.assertGreater(colliders, 10)
