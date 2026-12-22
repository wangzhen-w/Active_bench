"""Offline checks for the scuffed coupon, its matching well and marker release."""

from collections import Counter
from importlib.util import find_spec
from itertools import product
import unittest

import numpy as np
from PIL import Image

from tasks.core.base_task import local_frame, select_variant
from tasks.definitions.mark_surface_defect import layout
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

TASK = "mark_surface_defect"
USD = unittest.skipUnless(find_spec("pxr"), "Run via bash scripts/usd_python.sh")


class LayoutTests(unittest.TestCase):
    def test_every_sample_occurs_with_each_marker_start(self):
        config = load_task(TASK).config
        counts = Counter(map(layout, seeds_for(TASK)))
        self.assertEqual(set(counts), set(product(range(3), (-1, 1))))
        self.assertLessEqual(max(counts.values()) - min(counts.values()), 1)
        self.assertEqual(config.cue.kind, "glare")
        self.assertFalse(config.cue.paths)


@USD
class InspectionTests(unittest.TestCase):
    def test_scuff_preserves_mass_and_all_collision_geometry(self):
        from pxr import Usd, UsdGeom, UsdPhysics, UsdShade

        episode = Episode(TASK)
        tray = episode.task.objects["Tray"]
        self.assertEqual(set(tray.GetVariantSet("Scuff").GetVariantNames()), {"0", "1", "2"})
        baseline = None
        for i in range(3):
            select_variant(tray, "Scuff", i)
            body = UsdPhysics.MassAPI(tray)
            mass = (body.GetMassAttr().Get(), body.GetCenterOfMassAttr().Get(),
                    body.GetDiagonalInertiaAttr().Get(), body.GetPrincipalAxesAttr().Get())
            self.assertGreater(mass[0], 0.)
            cache = UsdGeom.XformCache()
            colliders = {}
            for prim in Usd.PrimRange(tray):
                if prim.HasAPI(UsdPhysics.CollisionAPI):
                    material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")[0]
                    colliders[prim.GetPath()] = (cache.GetLocalToWorldTransform(prim), material.GetPath(),
                                                 {a.GetName(): a.Get() for a in prim.GetAuthoredAttributes()})
            self.assertTrue({"Tile0", "Tile1", "Tile2"} <= {path.name for path in colliders})
            if baseline is None:
                baseline = mass, colliders
            self.assertEqual((mass, colliders), baseline)

    def test_only_normal_and_roughness_textures_differ(self):
        from pxr import Usd, UsdShade

        episode = Episode(TASK)
        tray = episode.task.objects["Tray"]
        meshes, graphs, maps = [], {}, {}
        for coupon in Usd.PrimRange(tray):
            if coupon.GetName() != "Coupon":
                continue
            # Include UVs so equal base colour images cannot reveal a different texture offset.
            meshes.append({attr.GetName(): attr.Get() for attr in coupon.GetAuthoredAttributes()})
            material = UsdShade.MaterialBindingAPI(coupon).ComputeBoundMaterial()[0]
            name = material.GetPrim().GetName()
            if name in graphs:
                continue
            # Compare the connected shader graphs relative to each material's own scope.
            root = material.GetPath()
            graphs[name] = {}
            for node in Usd.PrimRange(material.GetPrim()):
                for attr in node.GetAuthoredAttributes():
                    if attr.GetName() == "inputs:file":
                        continue
                    key = attr.GetPath().MakeRelativePath(root)
                    links = [path.MakeRelativePath(root) for path in attr.GetConnections()]
                    graphs[name][key] = attr.Get(), links
            surface = material.ComputeSurfaceSource()[0]
            for channel in ("diffuseColor", "normal", "roughness"):
                texture, output, _ = surface.GetInput(channel).GetConnectedSource()
                self.assertEqual(output, "r" if channel == "roughness" else "rgb")
                with Image.open(texture.GetInput("file").Get().resolvedPath) as image:
                    maps[name, channel] = np.asarray(image)

        self.assertEqual(len(meshes), 3)
        self.assertIn("primvars:st", meshes[0])
        self.assertEqual(meshes[0], meshes[1])
        self.assertEqual(meshes[0], meshes[2])
        self.assertEqual(graphs["Polish"], graphs["Wear"])
        np.testing.assert_array_equal(maps["Polish", "diffuseColor"], maps["Wear", "diffuseColor"])
        self.assertTrue(np.all(maps["Wear", "roughness"] >= maps["Polish", "roughness"]))
        rough = maps["Wear", "roughness"] > maps["Polish", "roughness"]
        bent = np.any(maps["Wear", "normal"] != maps["Polish", "normal"], axis=-1)
        self.assertTrue(np.any(rough & bent))
        self.assertLess(np.mean(rough | bent), .2)  # Abrasion stays local to the tracks.

    def test_all_layouts_match_the_visible_wear_and_supported_release(self):
        from pxr import Usd, UsdGeom, UsdShade

        for seed in seeds_for(TASK):
            with self.subTest(seed=seed):
                episode = Episode(TASK, seed)
                task = episode.task
                tray = task.objects["Tray"]
                sample, side = layout(seed)
                self.assertEqual(task.instruction, task.config.instruction)
                self.assertEqual(tray.GetVariantSet("Scuff").GetVariantSelection(), str(sample))
                self.assertAlmostEqual(episode.start["Marker"][1, 3]*1000, 196*side, delta=20.)
                wells = [episode.start["Tray"] @ local_frame(tray, f"Well{i}") for i in range(3)]
                cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
                coupons = []
                for prim in Usd.PrimRange(tray):
                    if prim.GetName() == "Coupon":
                        centre = cache.ComputeWorldBound(prim).ComputeAlignedRange().GetMidpoint()
                        finish = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
                        coupons.append((np.asarray(centre), finish.GetPrim().GetName()))
                self.assertEqual(len(coupons), 3)
                coupons.sort(key=lambda pair: -pair[0][1])
                for i, (centre, material) in enumerate(coupons):
                    np.testing.assert_allclose((centre - wells[i][:3, 3])*1000, (81, 0, 17.75), atol=.001)
                    self.assertEqual(material, "Wear" if i == sample else "Polish")
                episode.hold("Marker")
                episode.bodies["Marker"].set(wells[sample])
                episode.loads["Marker", "Tray"] = .379
                episode.fingers["Marker"] = 1
                self.assertFalse(episode.tick().metrics["supported"])
                episode.fingers.clear()
                self.assertTrue(episode.tick().metrics["supported"])
                episode.loads.clear()  # A sleeping marker may stop reporting forces.
                dwell = round(task.config.success.stable_s / episode.sim.settings.dt)
                self.assertFalse(episode.tick(dwell-1).success)
                self.assertTrue(episode.tick().success)

    def test_wrong_wells_and_invalid_marker_poses_cannot_score(self):
        episode = Episode(TASK)
        tray = episode.task.objects["Tray"]
        sample, _ = layout(0)
        well = local_frame(tray, f"Well{sample}")
        for delta in (pose(), pose(yaw=90), pose(yaw=180), pose(x=5.9, y=-5.9)):
            self.assertTrue(episode.task.placement(well @ delta)[0])
        bad = [local_frame(tray, f"Well{i}") for i in range(3) if i != sample]
        bad.extend(well @ delta for delta in (
            pose(x=6.2), pose(y=4, yaw=20), pose(z=1.3), pose(tilt=5),
            pose(tilt=180), pose(z=32, tilt=180), pose(z=17, tilt=90)))
        episode.hold("Marker")
        episode.loads["Marker", "Tray"] = .379
        for relative in bad:
            with self.subTest(relative=relative):
                episode.bodies["Marker"].set(episode.start["Tray"] @ relative)
                result = episode.wait()
                self.assertFalse(result.metrics["seated"])
                self.assertFalse(result.success)

    def test_bumping_the_lamp_ends_the_episode(self):
        episode = Episode(TASK)
        episode.bodies["Lamp"].set(episode.start["Lamp"] @ pose(x=8))
        self.assertEqual(episode.tick().failure, "other_item_moved")

    def test_lift_support_and_an_undisturbed_tray_are_required(self):
        episode = Episode(TASK)
        tray = episode.task.objects["Tray"]
        goal = episode.start["Tray"] @ local_frame(tray, f"Well{layout(0)[0]}")
        episode.hold("Marker", height=15)
        episode.bodies["Marker"].set(goal)
        episode.loads["Marker", "Tray"] = .379
        self.assertFalse(episode.wait().success)
        episode.hold("Marker")
        episode.bodies["Marker"].set(goal)
        for force in (0., -.379, .04):
            episode.loads["Marker", "Tray"] = force
            self.assertFalse(episode.wait().success)
        episode.bodies["Tray"].set(episode.start["Tray"] @ pose(x=8))
        self.assertEqual(episode.tick().failure, "station_moved")
        episode.bodies["Tray"].set(episode.start["Tray"])
        episode.loads["Marker", "Tray"] = .379
        self.assertEqual(episode.wait().failure, "station_moved")
