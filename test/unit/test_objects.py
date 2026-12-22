"""Mass properties, dimensions and material bindings shared by task assets."""

from itertools import combinations
import unittest

import numpy as np
from scipy.spatial.transform import Rotation
import yaml

from env.object_language import descriptions
from env.paths import ASSETS


class ObjectTests(unittest.TestCase):
    def setUp(self):
        try:
            import pxr.Usd  # noqa: F401 - probe the optional USD bindings
        except ImportError:
            self.skipTest("Run via bash scripts/usd_python.sh for USD checks")

    def test_thin_printed_cards_have_a_continuous_contact_face(self):
        from pxr import Usd, UsdGeom

        # The cooked convex hull of a 0.7 mm thick label can lose a corner.
        # Cover the printed surface and keep its height flush with the ink.
        for asset, name, x, length in (("house_board", "Card", 50, 92),
                                        ("mixer_console/Frame", "CueCard", 0, 100)):
            with self.subTest(asset=asset):
                stage = Usd.Stage.Open(str(ASSETS / "object" / asset / "object.usda"))
                root = stage.GetDefaultPrim()
                shape = root.GetChild("Collision").GetChild(name)
                self.assertTrue(shape.IsA(UsdGeom.Cube))
                box = UsdGeom.Cube(shape)
                transform = np.asarray(box.GetLocalTransformation()).T
                centre = transform[:3, 3] * 1000.
                extent = np.diag(transform[:3, :3]) * box.GetSizeAttr().Get() * 1000.
                np.testing.assert_allclose(centre, (x, 0., 74.65), atol=1.e-5)
                np.testing.assert_allclose(extent, (46., length, .7), atol=1.e-5)
                self.assertAlmostEqual(centre[2] + extent[2]/2, 75., places=5)

    def test_duplicate_parts_cannot_overwrite_geometry_or_mass(self):
        from code_assets_gen.objects.model import Model, box

        model = Model("sample", "Sample")
        model.material("Acrylic", (.9, .8, .7), .3, 0, 1190)
        model.part("Back", box(0, 0, 0, 8, 4, 2), "Acrylic")
        with self.assertRaisesRegex(ValueError, "Duplicate geometry path: /Sample/Visuals/Back"):
            model.part("Back", box(0, 0, 0, 1, 1, 1), "Acrylic")

    def test_convex_cook_scale_preserves_local_pose_and_contact_offsets(self):
        from pxr import UsdGeom

        from code_assets_gen.objects.model import Model, box
        from test.physics.check_collision_hulls import face_shift_mm

        model = Model("sample", "Sample")
        model.material("ABS", (.2, .2, .3), .45, 0, 1040, (.5, .3))
        body = box(-9, 17, 23, 16, 8, 2)
        for scale in (1., 100., 128.):
            name = f"Pad{int(scale)}"
            model.convex_collider(name, body, "ABS", cook_scale=scale)
            shape = model.geometry.GetPrimAtPath(f"/Sample/Collision/{name}")
            mesh = UsdGeom.Mesh(shape)
            points = np.asarray(mesh.GetPointsAttr().Get(), dtype=float)
            pose = np.asarray(mesh.GetLocalTransformation())
            np.testing.assert_allclose(np.ptp(points, axis=0), np.array([.016, .008, .002])*scale,
                                       rtol=2.e-6)
            actual = points @ pose[:3, :3] + pose[3, :3]
            np.testing.assert_allclose(actual.min(axis=0), [-.017, .013, .022], atol=1.e-8)
            np.testing.assert_allclose(actual.max(axis=0), [-.001, .021, .024], atol=1.e-8)
            self.assertAlmostEqual(shape.GetAttribute("physxCollision:contactOffset").Get(), .00004)
            self.assertEqual(shape.GetAttribute("physxCollision:restOffset").Get(), 0.)
            # Retreat just the high face by 0.1 mm, measured in the body frame.
            plane = np.array([[0., 0., 1., -.0239*scale]])
            self.assertAlmostEqual(face_shift_mm(points, plane, pose[:3, :3]), .1, places=5)
        for invalid in (0., -1., np.inf, np.nan):
            with self.assertRaisesRegex(ValueError, "Invalid convex cook scale"):
                model.convex_collider("BadScale", body, "ABS", cook_scale=invalid)

    def test_contact_prediction_uses_millimetres_without_moving_resting_surfaces(self):
        from code_assets_gen.objects.model import Model, box

        model = Model("sample", "Sample")
        model.material("ABS", (.2, .2, .3), .45, 0, 1040, (.5, .3))
        model.collider("Base", (0, 0, 1), (8, 8, 2), "ABS")
        model.convex_collider("Pad", box(0, 0, 3, 8, 8, 2), "ABS", contact_offset_mm=.5)
        model.capsule_collider("Cord", (0, 0, 6), 2, 10, "ABS", contact_offset_mm=2.5)
        with self.assertRaisesRegex(ValueError, "Invalid capsule axis"):
            model.capsule_collider("Invalid", (0, 0, 6), 2, 10, "ABS", axis="XY")
        for name, mm in (("Base", .04), ("Pad", .5), ("Cord", 2.5)):
            shape = model.geometry.GetPrimAtPath(f"/Sample/Collision/{name}")
            self.assertAlmostEqual(shape.GetAttribute("physxCollision:contactOffset").Get(), mm / 1000)
            self.assertEqual(shape.GetAttribute("physxCollision:restOffset").Get(), 0.)
        for i, invalid in enumerate((0., -.04, np.inf, np.nan)):
            with self.assertRaisesRegex(ValueError, "Invalid contact offset"):
                model.collider(f"Bad{i}", (0, 0, 0), (2, 2, 2), "ABS", contact_offset_mm=invalid)

    def test_clevis_stops_catch_the_shoes_and_clear_the_handle(self):
        from pxr import Usd, UsdGeom, UsdPhysics

        stage = Usd.Stage.Open(str(ASSETS / "object/clevis_fixture/object.usda"))
        root = stage.GetDefaultPrim()
        frame = root.GetChild("Frame")
        slide = UsdPhysics.PrismaticJoint(root.GetChild("Slide"))
        self.assertEqual(slide.GetAxisAttr().Get(), "X")
        travel = (slide.GetLowerLimitAttr().Get(), slide.GetUpperLimitAttr().Get())
        bores = root.GetVariantSet("Bore")
        self.assertEqual(set(bores.GetVariantNames()), {"0", "9", "18"})

        def bounds(body, part):
            prim = root.GetChild(body).GetChild(group).GetChild(part)
            self.assertTrue(prim, (body, group, part))
            box = cache.ComputeRelativeBound(prim, frame).ComputeAlignedRange()
            return 1000 * np.array([box.GetMin(), box.GetMax()])

        # Each guide runs parallel to X. The YZ section must clear the
        # handle throughout the stroke, including between the sampled poses.
        for bore in bores.GetVariantNames():
            bores.SetVariantSelection(bore)
            cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), UsdGeom.Imageable.GetOrderedPurposeTokens())
            for group in ("Visuals", "Collision"):
                for end, limit in enumerate(travel):
                    with self.subTest(bore=bore, group=group, end=end):
                        stop = bounds("Frame", f"Stop{end}")
                        for name in ("Grip", "Arm", "Pad0", "Pad1"):
                            self.assertGreater(bounds("Lug", name)[0, 2] - stop[1, 2], 1.5)
                        for name in ("Shoe0", "Shoe1"):
                            shoe = bounds("Lug", name)
                            self.assertAlmostEqual(shoe[end, 0] + 1000 * limit, stop[1-end, 0], places=4)
                            self.assertTrue(np.all(shoe[0, 1:] > stop[0, 1:]))
                            self.assertTrue(np.all(shoe[1, 1:] < stop[1, 1:]))

    def test_clevis_light_pipe_matches_both_ends_of_the_steel_bore(self):
        from pxr import Usd, UsdGeom

        stage = Usd.Stage.Open(str(ASSETS / "object/clevis_fixture/object.usda"))

        def rim(name):
            mesh = UsdGeom.Mesh.Get(stage, "/Clevis/Pin/Visuals/" + name)
            points = np.asarray(mesh.GetPointsAttr().Get()) * 1000
            radius = np.linalg.norm(points[:, [0, 2]], axis=1)
            return np.unique(points[np.isclose(radius, 4.3)], axis=0)

        sleeve, core = rim("Pin"), rim("LightPipe")
        self.assertEqual(len(sleeve), 160)
        np.testing.assert_allclose(core, sleeve, atol=.0001)

    def test_clevis_contact_boxes_match_the_tilted_rubber_pads(self):
        from pxr import Usd

        stage = Usd.Stage.Open(str(ASSETS / "object/clevis_fixture/object.usda"))
        root = stage.GetDefaultPrim()
        bores = root.GetVariantSet("Bore")
        for bore in bores.GetVariantNames():
            bores.SetVariantSelection(bore)
            for body in ("Lug", "Pin"):
                for name in ("Pad0", "Pad1"):
                    with self.subTest(bore=bore, body=body, pad=name):
                        corners, points = self.check_flat_contact(root.GetChild(body), name, name)
                        distances = np.linalg.norm(corners[:, None] - points[None], axis=2)
                        self.assertLess(distances.min(axis=1).max(), .001)
                        self.assertAlmostEqual(np.ptp(corners[:, 0]), 1.4, places=4)

    def test_dimensions(self):
        from pxr import Usd, UsdGeom

        for name, dimensions in (
            # Including the front button. The I/O modules sit flush with the rear.
            ("mini_pc", [140.88, 120, 140.055]),
            ("usb_drive", [60, 19, 9.646]),
            ("domino_board", [118, 272, 60]),
            ("monitor_riser/standard", [246, 420, 90]),
            ("domino_rack", [70, 236, 65.03]),
            ("domino_tile", [80, 40, 16]),
        ):
            stage = Usd.Stage.Open(str(ASSETS / "object" / name / "object.usda"))
            cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
            size = cache.ComputeLocalBound(stage.GetDefaultPrim()).ComputeAlignedBox().GetSize()
            np.testing.assert_allclose(np.array(size)*1000, dimensions, atol=.01)

    def check_flat_contact(self, root, part, shape):
        from itertools import product
        from pxr import UsdGeom
        from scipy.spatial import ConvexHull

        visible = UsdGeom.Mesh(root.GetChild("Visuals").GetChild(part))
        points = np.asarray(visible.GetPointsAttr().Get()) * 1000
        cap = UsdGeom.Cube(root.GetChild("Collision").GetChild(shape))
        self.assertTrue(cap, f"Missing flat contact on {root.GetName()}/{shape}")
        transform = np.asarray(cap.GetLocalTransformation()).T
        corners = np.array(list(product((-1., 1.), repeat=3)))
        vertices = corners * (cap.GetSizeAttr().Get() / 2)
        vertices = (vertices @ transform[:3, :3].T + transform[:3, 3]) * 1000
        surfaces = ConvexHull(points).equations
        self.assertLess((vertices @ surfaces[:, :3].T + surfaces[:, 3]).max(), .001)
        return vertices, points

    def test_tea_handle_keeps_both_full_contact_flats(self):
        from pxr import Usd, UsdGeom, UsdPhysics
        from scipy.spatial import ConvexHull

        stage = Usd.Stage.Open(str(ASSETS / "object/tea_chest/object.usda"))
        drawer = stage.GetDefaultPrim().GetChild("Drawer")
        visible = UsdGeom.Mesh(drawer.GetChild("Visuals").GetChild("Pull"))
        shape = UsdGeom.Mesh(drawer.GetChild("Collision").GetChild("Pull"))
        self.assertTrue(shape and shape.GetPrim().HasAPI(UsdPhysics.CollisionAPI))
        model = np.asarray(visible.GetPointsAttr().Get()) * 1000
        grip = np.asarray(shape.GetPointsAttr().Get()) * 1000
        # A dense rounded hull can lose the four supporting corners when cooked.
        self.assertLessEqual(len(grip), 32)
        planes = ConvexHull(model).equations
        self.assertLess((grip @ planes[:, :3].T + planes[:, 3]).max(), .001)
        for sign in (-1, 1):
            face = model[np.isclose(sign * model[:, 0], 38.)]
            pad = grip[np.isclose(sign * grip[:, 0], 38.)]
            self.assertEqual(len(pad), 4)
            distance = np.linalg.norm(face[:, None] - pad[None], axis=2)
            self.assertLess(distance.min(1).max(), .001)
            self.assertLess(distance.min(0).max(), .001)

    def test_fader_push_faces_end_at_the_visible_flats(self):
        from pxr import Usd, UsdGeom, UsdPhysics, UsdShade

        stage = Usd.Stage.Open(str(ASSETS / "object/mixer_console/object.usda"))
        for name, colour in (("Mic", "Ivory"), ("Music", "Tangerine")):
            slider = stage.GetDefaultPrim().GetChild(name)
            collision = slider.GetChild("Collision")
            for sign, key, band in ((1, "PushPlus", "Grip3"), (-1, "PushMinus", "Grip0")):
                with self.subTest(channel=name, side=key):
                    corners, grip = self.check_flat_contact(slider, "Grip", key)
                    pad = collision.GetChild(key)
                    self.assertTrue(pad.HasAPI(UsdPhysics.CollisionAPI))
                    material = UsdShade.MaterialBindingAPI(pad).ComputeBoundMaterial("physics")[0]
                    self.assertEqual(material.GetPrim().GetName(), colour)
                    flat = grip[np.isclose(sign * grip[:, 0], 8.)]
                    np.testing.assert_allclose(corners[:, 1:].min(0), flat[:, 1:].min(0), atol=.001)
                    np.testing.assert_allclose(corners[:, 1:].max(0), flat[:, 1:].max(0), atol=.001)
                    self.assertAlmostEqual((sign * corners[:, 0]).max(), 8., delta=.001)
                    edge = UsdGeom.Mesh(collision.GetChild(band))
                    inside = np.asarray(edge.GetPointsAttr().Get())[:, 0] * 1000
                    self.assertAlmostEqual((sign * corners[:, 0]).min(), (sign * inside).max(), delta=.001)

    def test_clipboard_fingers_meet_both_rubber_pads(self):
        from pxr import Usd, UsdShade

        stage = Usd.Stage.Open(str(ASSETS / "object/homework_clipboard/object.usda"))
        root = stage.GetDefaultPrim()
        for name, side in (("Grip0", -1), ("Grip1", 1)):
            vertices, points = self.check_flat_contact(root, name, name)
            self.assertAlmostEqual((vertices[:, 1] * side).max(), 26., delta=.001)
            self.assertAlmostEqual((points[:, 1] * side).max(), 26., delta=.001)
            np.testing.assert_allclose(np.ptp(vertices, axis=0), [15.6, 2., 19.3], atol=.001)
            shape = root.GetChild("Collision").GetChild(name)
            material = UsdShade.MaterialBindingAPI(shape).ComputeBoundMaterial("physics")[0]
            self.assertEqual(material.GetPrim().GetName(), "Rubber")

    def test_clipboard_back_is_one_level_contact_surface(self):
        from pxr import Usd, UsdGeom, UsdShade

        stage = Usd.Stage.Open(str(ASSETS / "object/homework_clipboard/object.usda"))
        root = stage.GetDefaultPrim()
        collision = root.GetChild("Collision")
        tiles = {p.GetName() for p in collision.GetChildren() if p.GetName().startswith("Back")}
        self.assertEqual(tiles, {f"Back{i}" for i in range(4)})
        shell = UsdGeom.Mesh(collision.GetChild("Board"))
        top = 1000 * np.asarray(shell.GetPointsAttr().Get())[:, 2].min()
        xs = np.linspace(-120.9, 110.9, 3)
        ys = [-79.9, 0., 79.9]
        for i in range(4):
            name = f"Back{i}"
            row, column = divmod(i, 2)
            vertices, visible = self.check_flat_contact(root, "Board", name)
            lower = [xs[column], ys[row], visible[:, 2].min()]
            upper = [xs[column+1], ys[row+1], top]
            np.testing.assert_allclose(vertices.min(0), lower, atol=.0001)
            np.testing.assert_allclose(vertices.max(0), upper, atol=.0001)
            material = UsdShade.MaterialBindingAPI(collision.GetChild(name)).ComputeBoundMaterial("physics")[0]
            self.assertEqual(material.GetPrim().GetName(), "Navy")

    def test_load_bearing_faces_end_at_the_visible_surface(self):
        from pxr import Usd, UsdGeom

        for name, part, shell, foot in (
            ("rework_marker", "Body", "Grip", "Foot"),
            ("retrieval_hook", "Handle", "Handle", "Heel"),
            ("retrieval_hook", "Toe", "Toe", "Sole"),
            ("stereo_remote", "Housing", "Housing", "Back"),
            ("spare_battery", "Bottom", "Pack", "Foot"),
            ("tea_tin", "Can", "Can", "Foot"),
        ):
            with self.subTest(asset=name, contact=foot):
                stage = Usd.Stage.Open(str(ASSETS / "object" / name / "object.usda"))
                root = stage.GetDefaultPrim()
                vertices, points = self.check_flat_contact(root, part, foot)
                body = UsdGeom.Mesh(root.GetChild("Collision").GetChild(shell))
                lower = np.asarray(body.GetPointsAttr().Get())[:, 2].min() * 1000
                self.assertAlmostEqual(vertices[:, 2].min(), points[:, 2].min(), delta=.001)
                self.assertAlmostEqual(vertices[:, 2].max(), lower, delta=.001)

    def test_mass_and_materials_on_exported_geometry(self):
        from pxr import Usd, UsdGeom, UsdPhysics
        from code_assets_gen.objects.model import DESCRIPTIONS

        products = {ASSETS / "object" / key for key in descriptions()}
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
                        self.check_materials(stage, key, data["materials"])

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
            self.check_material_volumes(root, data["parts"], variant)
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

    def check_material_volumes(self, root, parts, variant):
        """Do not count material twice where two components share a joint or an inlay."""
        from manifold3d import Error, Manifold, Mesh64
        from pxr import UsdGeom

        cache = UsdGeom.XformCache()
        vertices, bounds, solids = {}, {}, {}
        for path in parts:
            prim = root.GetPrimAtPath(path)
            transform = np.asarray(cache.ComputeRelativeTransform(prim, root)[0]).T
            points = np.asarray(UsdGeom.Mesh(prim).GetPointsAttr().Get(), dtype=float)
            mm = (points @ transform[:3, :3].T + transform[:3, 3]) * 1000
            vertices[path] = mm
            bounds[path] = mm.min(axis=0), mm.max(axis=0)

        def solid(path):
            if path not in solids:
                mesh = UsdGeom.Mesh(root.GetPrimAtPath(path))
                faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get(), dtype=np.uint64)
                solids[path] = Manifold(Mesh64(vertices[path], faces.reshape(-1, 3)))
                self.assertEqual(solids[path].status(), Error.NoError, path)
            return solids[path]

        for a, b in combinations(parts, 2):
            low_a, high_a = bounds[a]
            low_b, high_b = bounds[b]
            overlap = np.minimum(high_a, high_b) - np.maximum(low_a, low_b)
            # Coplanar faces can differ by a fraction of a micron in float32 USD.
            if overlap.min() <= .0001:
                continue
            common = solid(a) ^ solid(b)
            self.assertEqual(common.status(), Error.NoError, (variant, a, b))
            # Allow up to 0.1 mm³ of rounding residue (under 1 mg even for brass).
            self.assertLess(abs(common.volume()), .1, (variant, a, b))

    def check_materials(self, stage, asset, materials):
        from pxr import UsdGeom, UsdPhysics, UsdShade

        name = asset.split("/")[-1]
        bearing_faces = {
            "house_board": {"Floor"}, "house_roof": {"Underside"},
            "rework_marker": {"Foot"}, "domino_board": {"Field"},
            "homework_clipboard": {f"Back{i}" for i in range(4)}, "stereo_remote": {"Back"},
            "spare_battery": {"Foot"}, "tea_tin": {"Foot"},
            "retrieval_hook": {"Heel", "Sole"},
            **{f"house_wall/{colour}": {"Foot", "Top"} for colour in ("blue", "gold", "jade", "lilac")},
        }
        textures, colliders, visible = set(), 0, 0
        for prim in stage.Traverse():
            if prim.GetParent().GetName() == "Finish":
                self.assertTrue(prim.IsA(UsdGeom.Mesh))
                for schema in (UsdPhysics.CollisionAPI, UsdPhysics.RigidBodyAPI, UsdPhysics.MassAPI):
                    self.assertFalse(prim.HasAPI(schema), str(prim.GetPath()))
                self.assertFalse(prim.HasRelationship("material:binding:physics"))
                self.assertNotEqual(UsdGeom.Imageable(prim).GetPurposeAttr().Get(), "guide")
            if prim.IsA(UsdGeom.Mesh) and not prim.HasAPI(UsdPhysics.CollisionAPI):
                visible += 1
                mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
                if materials[mat.GetPrim().GetName()].get("surface_only"):
                    self.assertEqual(prim.GetParent().GetName(), "Finish")
                    self.assertFalse(mat.GetPrim().HasAPI(UsdPhysics.MaterialAPI))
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
                emission = surface.GetInput("emissiveColor")
                if surface.GetInput("normal") or (emission and emission.HasConnectedSource()):
                    coords = UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
                    self.assertTrue(coords.HasValue())
                    self.assertTrue(np.isfinite(np.asarray(coords.Get())).all())
                    self.assertEqual(coords.GetInterpolation(), UsdGeom.Tokens.faceVarying)
                    self.assertEqual(len(coords.Get()), len(UsdGeom.Mesh(prim).GetFaceVertexIndicesAttr().Get()))
            if prim.GetAttribute("inputs:file"):
                texture = prim.GetAttribute("inputs:file").Get()
                self.assertTrue(texture.resolvedPath)
                textures.add(texture.path)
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
                # A falling cord link can cross about 2 mm in one physics tick.
                # Earlier contact prediction must leave the actual resting surface unchanged.
                offset = .00004
                if asset == "twin_supply/Link" and str(prim.GetPath()) == "/Link/Collision/Link":
                    self.assertTrue(prim.IsA(UsdGeom.Capsule))
                    offset = .0025
                elif asset == "twin_supply/Console" and str(prim.GetPath()) == "/Console/Collision/PowerShelf":
                    self.assertTrue(prim.IsA(UsdGeom.Cube))
                    offset = .0025
                elif asset == "framed_botanical" and str(prim.GetPath()) in {
                    "/FramedBotanical/Collision/Pad0", "/FramedBotanical/Collision/Pad1",
                }:
                    self.assertTrue(prim.IsA(UsdGeom.Mesh))
                    offset = .0005
                elif (asset, str(prim.GetPath())) in {
                    ("tea_saucer", "/Saucer/Collision/Deck"),
                    ("retrieval_hook", "/RetrievalHook/Collision/Toe"),
                    ("stereo_remote", "/StereoRemote/Collision/Housing"),
                }:
                    self.assertTrue(prim.IsA(UsdGeom.Mesh))
                    offset = .00016
                elif (asset, str(prim.GetPath())) in {
                    ("monitor_lead/Plug", "/Plug/Collision/Root"),
                    ("baking_spatula", "/Spatula/Collision/Lip"),
                    ("paper_scrap_tray", "/Tray/Collision/Floor"),
                }:
                    self.assertTrue(prim.IsA(UsdGeom.Cube))
                    offset = .00024
                elif prim.GetName() in bearing_faces.get(asset, ()):
                    self.assertEqual(prim.GetParent().GetPath(), stage.GetDefaultPrim().GetPath().AppendChild("Collision"))
                    self.assertTrue(prim.IsA(UsdGeom.Cube))
                    offset = .00016
                self.assertAlmostEqual(prim.GetAttribute("physxCollision:contactOffset").Get(), offset)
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
