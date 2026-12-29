"""Offline USD and geometry checks for the editable interiors."""

from importlib import import_module
import unittest

import numpy as np

from env.paths import ASSETS


def contact_parts(room):
    from manifold3d import Manifold, Mesh

    for (group, finish, contact), pieces in room.meshes.items():
        if contact:
            for i, (vertices, faces) in enumerate(pieces):
                mesh = Mesh(np.array(vertices, dtype=np.float32, order="C"),
                            np.array(faces, dtype=np.uint32, order="C"))
                yield group, f"{group}/{finish}/{i}", Manifold(mesh)


class RoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from pxr import Usd  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Run via bash scripts/usd_python.sh for USD checks")
        from code_assets_gen.rooms.build import SETS
        from code_assets_gen.rooms.geometry import blank, pin

        # Room vertex arrays keep their native mesh owners alive until released.
        cls.addClassCleanup(blank.cache_clear)
        cls.addClassCleanup(pin.cache_clear)
        cls.rooms = [import_module(f"code_assets_gen.rooms.{name}").build() for name in SETS.values()]
        cls.addClassCleanup(cls.rooms.clear)

    def test_structure_and_mounts(self):
        from pxr import Usd, UsdGeom, UsdLux
        from code_assets_gen.rooms.build import TABLES

        for room in self.rooms:
            with self.subTest(room=room.name):
                stage = Usd.Stage.Open(str(ASSETS / "room" / room.name / "room.usda"))
                self.assertTrue(stage.GetDefaultPrim())
                self.assertEqual(UsdGeom.GetStageMetersPerUnit(stage), 1)
                self.assertEqual(UsdGeom.GetStageUpAxis(stage), "Z")
                root = stage.GetDefaultPrim()
                self.assertCountEqual(root.GetVariantSet("table").GetVariantNames(), TABLES)
                slab = UsdGeom.Mesh(root.GetChild("Ground"))
                self.assertEqual(slab.GetExtentAttr().Get()[1][2], 0.)
                lights = root.GetChild("Lights")
                self.assertTrue(lights.GetChild("Studio").IsA(UsdLux.DomeLight))
                x, z = np.array(room.fill_mount) / 1000
                for name, xyz in (("CeilingMount", (0., 0., 2.6)),
                                  ("RoomFillEast", room.placement.point(x, 0., z)),
                                  ("RoomFillWest", room.placement.point(-x, 0., z))):
                    support = lights.GetChild(name)
                    world = UsdGeom.Xformable(support).ComputeLocalToWorldTransform(0)
                    np.testing.assert_allclose(world.ExtractTranslation(), xyz, atol=1e-7)
                    self.assertTrue(any(p.HasAPI(UsdLux.LightAPI) for p in Usd.PrimRange(support)))
                    top = UsdGeom.BBoxCache(0, ["default", "render"]).ComputeWorldBound(
                        support).ComputeAlignedRange().GetMax()[2]
                    self.assertAlmostEqual(top, xyz[2], places=6)
                for name, (x, y, z, width, height, intensity, kelvin) in room.luminaires.items():
                    light = UsdLux.RectLight(lights.GetChild(name))
                    self.assertTrue(light)
                    pos = light.ComputeLocalToWorldTransform(0).ExtractTranslation()
                    np.testing.assert_allclose(pos, room.placement.point(x/1000, y/1000, z/1000), atol=1e-7)
                    self.assertAlmostEqual(light.GetWidthAttr().Get(), width*.001, places=6)
                    self.assertAlmostEqual(light.GetHeightAttr().Get(), height*.001, places=6)
                    self.assertTrue(light.GetEnableColorTemperatureAttr().Get())
                    self.assertEqual(light.GetColorTemperatureAttr().Get(), kelvin)
                    self.assertEqual(light.GetIntensityAttr().Get(), intensity)
                    self.assertFalse(light.GetNormalizeAttr().Get())
                    unit = root.GetChild("Room").GetChild(name)
                    face = unit.GetChild("white_plastic")
                    bounds = UsdGeom.BBoxCache(0, ["default", "render"]).ComputeWorldBound(face).ComputeAlignedRange()
                    self.assertAlmostEqual(bounds.GetMin()[2] - pos[2], .001, places=6)
                panes = [p for p in stage.Traverse() if p.IsA(UsdGeom.Mesh) and p.GetName() == "thin_window_glass"]
                self.assertGreaterEqual(len(panes), 3)

    def test_installed_geometry(self):
        from pxr import Usd, UsdGeom, UsdPhysics, UsdShade

        for room in self.rooms:
            stage = Usd.Stage.Open(str(ASSETS / "room" / room.name / "interior.usdc"))
            self.assertTrue(stage.GetDefaultPrim())
            for (group, finish, contact), parts in room.meshes.items():
                path = "/Interior/Ground" if group == "Ground" else f"/Interior/Room/{group}/{finish}"
                if not contact:
                    path += "_print"
                with self.subTest(room=room.name, path=path):
                    mesh = UsdGeom.Mesh.Get(stage, path)
                    prim = mesh.GetPrim()
                    self.assertEqual(prim.HasAPI(UsdPhysics.CollisionAPI), contact)
                    if contact:
                        self.assertEqual(UsdPhysics.MeshCollisionAPI(prim).GetApproximationAttr().Get(), "none")
                        material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")[0]
                        self.assertEqual(material.GetPrim().GetName(), finish)
                        self.assertTrue(material.GetPrim().HasAPI(UsdPhysics.MaterialAPI))
                    points = np.asarray(mesh.GetPointsAttr().Get(), dtype=np.float64)
                    ids = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
                    self.assertEqual(len(ids), sum(len(f) for _, f in parts))
                    self.assertEqual(len(points), sum(len(v) for v, _ in parts))
                    self.assertTrue(np.isfinite(points).all())
                    a, b, c = points[ids].transpose(1, 0, 2)
                    normals = np.cross(b-a, c-a)
                    lengths = np.linalg.norm(normals, axis=1)
                    self.assertTrue(np.all(lengths > 0))
                    stored = np.asarray(mesh.GetNormalsAttr().Get())
                    if mesh.GetNormalsInterpolation() == UsdGeom.Tokens.faceVarying:
                        import trimesh
                        from code_assets_gen.normals import smooth_normals

                        source = np.concatenate([v for v, _ in parts])
                        expected = smooth_normals(trimesh.Trimesh(source, ids, process=False), path, 29)
                        self.assertEqual(stored.shape, (3*len(ids), 3))
                        np.testing.assert_allclose(stored, expected, atol=1e-6)
                        # Shading normals must stay unit length and on the outer side of the mesh.
                        np.testing.assert_allclose(np.linalg.norm(stored, axis=1), 1., atol=1e-6)
                        alignment = (stored.reshape(-1, 3, 3)*normals[:, None, :]).sum(axis=-1)
                        self.assertTrue(np.all(alignment > .70*lengths[:, None]), alignment.min())
                    else:
                        self.assertEqual(mesh.GetNormalsInterpolation(), UsdGeom.Tokens.uniform)
                        self.assertTrue(np.all(np.sum(normals*stored, axis=1) > .999*lengths))
                    st = np.asarray(prim.GetAttribute("primvars:st").Get()).reshape(-1, 3, 2)
                    self.assertEqual(len(st), len(ids))
                    self.assertTrue(np.isfinite(st).all())
                    self.assertTrue(np.all(np.abs(np.linalg.det(np.diff(st, axis=1))) > 0))

    def test_table_variants_fit(self):
        """Check the complete table assembly, including the frame, in each furnished room."""
        from pxr import Usd, UsdGeom
        from code_assets_gen.rooms.build import TABLES

        for room in self.rooms:
            stage = Usd.Stage.Open(str(ASSETS / "room" / room.name / "room.usda"))
            stage.SetEditTarget(stage.GetSessionLayer())
            root = stage.GetDefaultPrim()
            for name in TABLES:
                with self.subTest(room=room.name, table=name):
                    root.GetVariantSet("table").SetVariantSelection(name)
                    cache = UsdGeom.BBoxCache(0, ["default", "render"], False, True)
                    bounds = cache.ComputeWorldBound(root.GetChild("Table")).ComputeAlignedRange()
                    lo, hi = np.asarray(bounds.GetMin()), np.asarray(bounds.GetMax())
                    self.assertTrue(np.all(lo[:2] > (-1., -1.15)))
                    self.assertTrue(np.all(hi[:2] < (1., 1.15)))
                    np.testing.assert_allclose([lo[2], hi[2]], [0., .765], atol=1e-6)

    def test_arcade_is_only_loaded_on_request(self):
        from pxr import Usd
        from env.scene.composition import compose_scene
        from env.scene.layout import load_scene_preset, select_layout
        from env.seed import sample_choice

        preset = load_scene_preset()
        general = ("maker_workshop", "inspection_lab", "pantry_studio")
        # Adding the arcade must leave every ordinary room draw paired with
        # the same setting as before, including tasks which request an island.
        for seed in range(18):
            room, *_ = select_layout("random", "random", seed, {}, {"table": ["robot_island"]}, preset=preset)
            self.assertEqual(room, sample_choice(seed, "room", general))
        stage = Usd.Stage.CreateInMemory()
        for options in ({"room": "arcade_hall"}, {"limits": {"room": ["arcade_hall"]}},
                        {"mode": "random", "seed": 23, "limits": {"room": ["arcade_hall"]}}):
            with self.subTest(options=options):
                compose_scene(stage, **options)
                world = stage.GetDefaultPrim()
                self.assertEqual(world.GetCustomDataByKey("activeBench:room"), "arcade_hall")
                self.assertEqual(world.GetVariantSet("table").GetVariantSelection(), "robot_island")
                settings = world.GetCustomDataByKey("activeBench:environment")
                self.assertIn(settings["finish"], ("warm_gray_metal", "satin_metal"))
                self.assertTrue(stage.GetPrimAtPath("/World/Table/island"))
                self.assertFalse(stage.GetPrimAtPath("/World/Table/tabletop"))
        compose_scene(stage)
        self.assertFalse(stage.GetPrimAtPath("/World/Room/Bay01"))
        self.assertEqual(stage.GetDefaultPrim().GetVariantSet("table").GetVariantSelection(), "rectangular_table")

    def test_arcade_display_stock_is_supported(self):
        """Each sewn prize rests on a physical shelf, with no extra dynamic bodies in the scene."""
        from pxr import Usd, UsdGeom, UsdPhysics

        room = next(r for r in self.rooms if r.name == "arcade_hall")
        stage = Usd.Stage.Open(str(ASSETS / "room" / room.name / "room.usda"))
        home = stage.GetDefaultPrim().GetChild("Room")
        cache = UsdGeom.BBoxCache(0, ["default", "render"])
        shelves = {}
        for group, label, solid in contact_parts(room):
            if group.startswith(("Bay", "Capsule")) and "/PlushContact/" not in label:
                shelves.setdefault(group, []).append(solid)
        self.assertGreater(len(room.displays), 1)
        for path, _, colour, centre, _, _ in room.displays:
            with self.subTest(prize=path):
                group, name = path.split("/")
                prize = home.GetChild(group).GetChild(name)
                self.assertEqual(prize.GetVariantSet("coat").GetVariantSelection(), colour)
                self.assertFalse(any(p.HasAPI(UsdPhysics.RigidBodyAPI) for p in Usd.PrimRange(prize)))
                bounds = cache.ComputeWorldBound(prize).ComputeAlignedRange()
                self.assertAlmostEqual(bounds.GetMin()[2], centre[2]*.001, places=5)
                delta = np.array([0., 0., .1])
                self.assertTrue(any(s.ray_cast(centre+delta, centre-delta) for s in shelves[group]))

    def test_arcade_cases_are_glazed_and_lit_from_inside(self):
        from pxr import Gf, Usd, UsdGeom, UsdLux, UsdPhysics

        stage = Usd.Stage.Open(str(ASSETS / "room" / "arcade_hall" / "room.usda"))
        root = stage.GetDefaultPrim()
        panes = [p for p in stage.Traverse() if p.GetName() == "CaseGlass" and p.IsA(UsdGeom.Mesh)]
        self.assertGreater(len(panes), 1)
        for glass in panes:
            group = glass.GetParent()
            self.assertTrue(glass.HasAPI(UsdPhysics.CollisionAPI))
            self.assertTrue(glass.GetAttribute("primvars:doNotCastShadows").Get())
            if not group.GetName().startswith("Bay"):
                continue
            centre = np.mean(UsdGeom.Mesh(glass).GetExtentAttr().Get(), axis=0)
            world_to_case = UsdGeom.Xformable(glass).ComputeLocalToWorldTransform(0).GetInverse()
            for side in ("LeftStrip", "RightStrip"):
                strip = UsdLux.RectLight(root.GetChild("Lights").GetChild(group.GetName()+side))
                transform = strip.ComputeLocalToWorldTransform(0)*world_to_case
                beam = np.asarray(transform.TransformDir(Gf.Vec3d(0., 0., -1.)))
                target = centre-np.asarray(transform.ExtractTranslation())
                self.assertGreater(np.dot(beam, target), .8*np.linalg.norm(target))

    def test_arcade_window_lights_fit_the_glazing(self):
        """Daylight panels sit just inside the glazed storefront and high windows, facing into the shop."""
        from pxr import Gf, Usd, UsdGeom, UsdLux

        stage = Usd.Stage.Open(str(ASSETS / "room" / "arcade_hall" / "room.usda"))
        root = stage.GetDefaultPrim().GetPath()
        for number, wall in enumerate(("RearWall", "LeftWall"), 1):
            with self.subTest(wall=wall):
                glass = UsdGeom.Mesh.Get(stage, root.AppendPath(f"Room/{wall}/thin_window_glass"))
                lo, hi = np.asarray(glass.GetExtentAttr().Get())
                light = UsdLux.RectLight.Get(stage, root.AppendPath(f"Lights/Studio/Daylight/Window{number}"))
                transform = light.ComputeLocalToWorldTransform(0)*glass.ComputeLocalToWorldTransform(0).GetInverse()
                centre = np.asarray(transform.ExtractTranslation())
                inward = np.asarray(transform.TransformDir(Gf.Vec3d(0., 0., -1.)))
                # Glass is recessed into the wall, the emitter clears the window fittings.
                gap = np.dot(centre - (lo+hi)/2, inward)
                self.assertTrue(0 < gap < .2)
                self.assertLess(np.dot(centre, inward), 0.)
                for side in (-.5, .5):
                    corner = Gf.Vec3d(light.GetWidthAttr().Get()*side, light.GetHeightAttr().Get()*side, 0.)
                    projected = np.asarray(transform.Transform(corner)) - gap*inward
                    self.assertTrue(np.all((lo <= projected) & (projected <= hi)))

    def test_island_keeps_the_space_ahead_clear(self):
        from pxr import Usd, UsdGeom, UsdPhysics
        from env.environment import Environment

        env = Environment()
        stage = env.compose(Usd.Stage.CreateInMemory(), limits={"table": ["robot_island"]})
        mount = stage.GetPrimAtPath("/World/Table/island")
        self.assertTrue(mount.HasAPI(UsdPhysics.CollisionAPI))
        cache = UsdGeom.BBoxCache(0, ["default", "render", "guide"], False, True)
        bounds = cache.ComputeWorldBound(mount).ComputeAlignedRange()
        np.testing.assert_allclose(bounds.GetSize(), [.272, .740, .05], atol=1e-6)
        self.assertAlmostEqual(bounds.GetMax()[2], .765, places=6)
        for y in [-.300, 0., .300]:
            self.assertTrue(bounds.Contains((-.450, y, .764)))
        # Include guide meshes so an invisible worktop cannot close the gap.
        for part in Usd.PrimRange(mount.GetParent()):
            if part.HasAPI(UsdPhysics.CollisionAPI):
                box = cache.ComputeWorldBound(part).ComputeAlignedRange()
                self.assertLessEqual(box.GetMax()[0], -.313999, str(part.GetPath()))

    def test_circular_pedestal(self):
        """Follow the collision surfaces up through the flared plate to the work surface."""
        from pxr import Usd, UsdGeom, UsdPhysics, UsdShade

        stage = Usd.Stage.Open(str(ASSETS / "table" / "circular_table.usda"))
        root = stage.GetDefaultPrim()
        plate = root.GetChild("mounting_plate")
        self.assertTrue(plate.IsA(UsdGeom.Mesh))
        self.assertTrue(plate.HasAPI(UsdPhysics.MeshCollisionAPI))
        self.assertEqual(UsdPhysics.MeshCollisionAPI(plate).GetApproximationAttr().Get(), "none")
        cache = UsdGeom.BBoxCache(0, ["default", "render"], False, True)
        height = 0.
        for part in ("base_collision", "stem_collision", "mounting_plate", "tabletop"):
            prim = root.GetChild(part)
            self.assertTrue(prim.HasAPI(UsdPhysics.CollisionAPI))
            self.assertTrue(UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr().Get())
            bounds = cache.ComputeWorldBound(prim).ComputeAlignedRange()
            np.testing.assert_allclose(bounds.GetMidpoint()[:2], [0., 0.], atol=1e-6)
            self.assertAlmostEqual(bounds.GetMin()[2], height, delta=1e-6, msg=part)
            height = bounds.GetMax()[2]
            if part in ("stem_collision", "mounting_plate"):
                material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")[0]
                self.assertEqual(material.GetPath(), root.GetChild("Looks").GetChild("powder_coat").GetPath())
                self.assertTrue(material.GetPrim().HasAPI(UsdPhysics.MaterialAPI))
        self.assertAlmostEqual(height, .765, delta=1e-6)
        np.testing.assert_allclose(cache.ComputeWorldBound(plate).ComputeAlignedRange().GetSize(),
                                   [.449167, .449167, .03825], atol=1e-6)

    def test_supports_and_clearances(self):
        """Each collider connects to the slab. Reject clashes between different assemblies."""
        from manifold3d import Manifold

        # Allow 0.1 mm for tessellation and float export. One cubic millimetre admits weld seams.
        tolerance = .1
        envelope = Manifold.cube((2000, 2300, 2300)).translate((-1000, -1150, 1))
        for room in self.rooms:
            with self.subTest(room=room.name):
                offset = room.placement.offset_y * 1000
                work_area = envelope.translate((0, -offset, 0)).rotate((0, 0, -room.placement.yaw))
                groups, labels, shapes = zip(*contact_parts(room))
                bounds = np.asarray([shape.bounding_box() for shape in shapes])
                low, high = bounds[:, :3], bounds[:, 3:]
                connected = np.arange(len(shapes))
                for i, shape in enumerate(shapes):
                    self.assertTrue(shape.volume() > 0, labels[i])
                    if high[i, 2] >= 1 and low[i, 2] < 2301:
                        self.assertTrue((shape ^ work_area).is_empty(), labels[i])
                    overlap = np.minimum(high[i], high[:i])-np.maximum(low[i], low[:i])
                    for j in np.where((overlap >= -tolerance).all(axis=1))[0]:
                        if connected[i] != connected[j] and shape.min_gap(shapes[j], 1.) <= tolerance:
                            connected[connected == connected[i]] = connected[j]
                        if groups[i] != groups[j] and np.all(overlap[j] > .01):
                            self.assertLess((shape ^ shapes[j]).volume(), 1., (labels[i], labels[j]))
                floor = connected[groups.index("Ground")]
                self.assertEqual([labels[i] for i in np.where(connected != floor)[0]], [])

    def test_window_openings(self):
        """A ray through the centre of each pane crosses glass and no opaque wall material."""
        for room in self.rooms:
            parts = list(contact_parts(room))
            walls = {group: solid for group, label, solid in parts if "/studio_plaster/" in label}
            for group, label, shape in parts:
                if not label.startswith(group + "/thin_window_glass/"):
                    continue
                with self.subTest(room=room.name, pane=label):
                    bounds = np.asarray(shape.bounding_box()).reshape(2, 3)
                    centre = bounds.mean(axis=0)
                    direction = np.eye(3)[np.argmin(np.ptp(bounds, axis=0))] * 100
                    ray = centre-direction, centre+direction
                    self.assertTrue(shape.ray_cast(*ray))
                    self.assertFalse(walls[group].ray_cast(*ray))


if __name__ == "__main__":
    unittest.main()
