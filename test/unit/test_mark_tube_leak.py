"""Hydrostatics, independent punctures and wax bound to the moving wall."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless
from unittest.mock import Mock

import numpy as np
from scipy.spatial.transform import Rotation

from env.seed import sample_uniform
from tasks.core.immersion import Bath, wet_fraction
from tasks.core.tube_surface import AirLeak, surface
from tasks.definitions.mark_tube_leak import distance_mm, puncture
from tasks.registry import load_task
from test.layouts.bank import seeds_for


class Immersion(TestCase):
    def test_displacement_integrates_one_closed_torus(self):
        bath = Bath(.122, .018, list(range(20)))
        volume = 2*np.pi**2*bath.radius*bath.section**2
        self.assertAlmostEqual(bath.volume*len(bath.paths)*len(bath.samples), volume)
        np.testing.assert_allclose(wet_fraction([-2., -1., 0., 1., 2.]), [0., 0., .5, 1., 1.])
        heights = np.linspace(-1., 1., 80)
        np.testing.assert_allclose(wet_fraction(heights)+wet_fraction(-heights), 1.)
        self.assertTrue(np.all(np.diff(wet_fraction(heights)) > 0.))

    def test_changing_the_valve_does_not_encode_the_answer(self):
        # All four sectors of the tread can leak at all four orientations.
        pairs = {(int(puncture(i)[0]*2/np.pi), int(sample_uniform(i, "valve", -180., 180.)//90))
                 for i in range(256)}
        self.assertEqual(len(pairs), 16)
        task = load_task("mark_tube_leak", check_assets=False)
        seeds = seeds_for("mark_tube_leak")
        self.assertTrue(all(task.instruction_for(i) == task.config.instruction for i in seeds))
        for i in seeds:
            self.assertGreater(np.sin(puncture(i)[1]), .94)

    def test_surface_and_distance_are_continuous_at_both_seams(self):
        radius, section = .122, .018
        frames = Rotation.from_euler("z", np.arange(20)*18, degrees=True).as_matrix()
        points = frames[:, :, 0]*radius
        u = np.linspace(-.15, 2.*np.pi+.15, 401)
        v = np.pi/2 + .32*np.cos(u)
        skin, normals = surface(points, frames, radius, section, u, v)
        repeat, _ = surface(points, frames, radius, section, u+2.*np.pi, v-2.*np.pi)
        np.testing.assert_allclose(repeat, skin, atol=1.e-12)
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.)
        np.testing.assert_allclose(np.linalg.norm(skin[:, :2], axis=1), radius+section*np.cos(v), atol=.00002)
        np.testing.assert_allclose(skin[:, 2], section*np.sin(v))
        delta = distance_mm([.01, .1], [2*np.pi-.01, 2*np.pi-.1], radius, section)
        self.assertAlmostEqual(delta, np.hypot(2.44, 3.6))


@skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
class VisualEvidence(TestCase):
    def test_water_is_a_refracting_volume_with_a_portable_preview(self):
        from pxr import Usd, UsdShade

        task = load_task("mark_tube_leak")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        water = UsdShade.Material.Get(stage, "/World/Basin/Looks/Water")
        preview, _, _ = water.ComputeSurfaceSource()
        glass, _, _ = water.ComputeSurfaceSource("mdl")
        self.assertAlmostEqual(preview.GetInput("ior").Get(), 1.333, places=6)
        self.assertAlmostEqual(glass.GetInput("glass_ior").Get(), 1.333, places=6)
        self.assertFalse(glass.GetInput("thin_walled").Get())

    def test_detached_bubbles_rise_then_clear_when_the_hole_emerges(self):
        from pxr import Usd

        stage = Usd.Stage.CreateInMemory()
        leak = AirLeak(stage)
        site = np.array([.01, .12, .008])
        level = .073

        def advance(wet, steps):
            for _ in range(steps):
                leak.advance(.004, wet, site, level)
                leak.update(level)
                self.assertLessEqual(leak.visible, len(leak.cloud))

        advance(False, 100)
        self.assertEqual(leak.emitted, 0)
        advance(True, 32)
        self.assertGreater(leak.visible, 0)
        first = leak.cloud[0][1].Get()
        site[0] += .01
        advance(True, 10)
        after = leak.cloud[0][1].Get()
        self.assertGreater(after[2], first[2])
        self.assertLess(abs(after[0]-first[0]), .002)
        advance(True, 300)
        self.assertGreater(leak.visible, 2)
        before = leak.emitted
        advance(False, 160)
        self.assertEqual(leak.emitted, before)
        self.assertEqual(leak.visible, 0)
        self.assertFalse(leak.air)
        self.assertTrue(all(b.ComputeVisibility() == "invisible" for b, _, _ in leak.cloud))

    def test_ripples_begin_at_the_surface_and_decay_without_changing_the_bowl(self):
        from pxr import Usd

        task = load_task("mark_tube_leak")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        wave = task.skin.ripples
        level = task.bath.level
        origin = np.array([.122, 0., level-.02])
        task.stream.air = [(origin, .025, .0024, 1)]
        wave.update(task.stream.update(level))
        np.testing.assert_array_equal(wave.mesh.GetPointsAttr().Get(), wave.points)
        task.stream.air = [(origin, .165, .0024, 1)]
        wave.update(task.stream.update(level))
        points = np.array(wave.mesh.GetPointsAttr().Get())
        d = np.linalg.norm(points[:, :2]-origin[:2], axis=1)
        moved = points[:, 2] != wave.points[:, 2]
        self.assertGreater(moved.sum(), 10)
        self.assertLess(d[moved].max(), .03)
        self.assertTrue(np.all(wave.points[moved, 2] > .0649))
        np.testing.assert_allclose(np.linalg.norm(wave.mesh.GetNormalsAttr().Get(), axis=1), 1., atol=1e-5)
        task.stream.air = []
        wave.update(task.stream.update(level))
        np.testing.assert_array_equal(wave.mesh.GetPointsAttr().Get(), wave.points)
        np.testing.assert_array_equal(wave.mesh.GetNormalsAttr().Get(), wave.normals)

    def test_demo_looks_past_the_hand_before_tracking_a_bubble(self):
        from pxr import Usd

        task = load_task("mark_tube_leak")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        pilot = Mock()
        pilot.pose.return_value = np.eye(4)
        eye = np.eye(4)
        eye[:3, 3] = [122., 0., 380.]
        pilot.chains = {"C": Mock()}
        pilot.chains["C"].fk.return_value = eye
        hand = np.diag([1., -1., -1., 1.])
        hand[:3, 3] = [122., 0., 56.]
        pilot.tcp.return_value = hand
        self.assertFalse(task._visible_stream(pilot, "L"))
        task.stream.air = [(np.array([.122, 0., .055]), .04, .002, 1)]
        self.assertFalse(task._visible_stream(pilot, "L"))
        hand[1, 3] = 64.
        self.assertTrue(task._visible_stream(pilot, "L"))

    def test_wax_follows_the_material_through_a_rigid_motion(self):
        from pxr import Usd, UsdGeom

        task = load_task("mark_tube_leak")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=0)
        cache = UsdGeom.XformCache()
        pose = np.array([np.array(cache.GetLocalToWorldTransform(stage.GetPrimAtPath(k))).T
                         for k in task.bath.paths])
        points, frames = pose[:, :3, 3], pose[:, :3, :3]
        ink = task.skin.wax
        self.assertEqual(ink.ComputeVisibility(), "invisible")
        marks = [task.hole]
        task.skin.update(points, frames, marks)
        self.assertEqual(ink.ComputeVisibility(), "inherited")
        first = np.array(ink.GetPointsAttr().Get())
        marks.append(task.hole + [.06, 0.])
        turn = Rotation.from_euler("zyx", [32, -15, 12], degrees=True).as_matrix()
        shift = [.034, -.013, .005]
        task.skin.update(points@turn.T+shift, turn@frames, marks)
        new = np.array(ink.GetPointsAttr().Get())
        self.assertEqual(len(new), 2*len(first))
        np.testing.assert_allclose(new[:len(first)], first@turn.T+shift, atol=1.e-7)
        counts = ink.GetFaceVertexCountsAttr().Get()
        indices = ink.GetFaceVertexIndicesAttr().Get()
        self.assertEqual(sum(counts), len(indices))
        self.assertEqual(max(indices), len(new)-1)
