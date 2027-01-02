"""Hydrostatics, independent punctures and wax bound to the moving wall."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

import numpy as np
from scipy.spatial.transform import Rotation

from env.seed import sample_uniform
from tasks.core.immersion import Bath, SurfaceWaves, wet_fraction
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

    def test_waves_respond_to_motion_and_decay_at_constant_displacement(self):
        # A stationary patch does not continually radiate waves or affect
        # the uniform water level computed from submerged volume.
        waves = SurfaceWaves()
        sites = np.array([[.122, 0.], [.12, .018]])
        displaced = np.full(len(sites), 1.e-5)
        waves.advance(sites, np.zeros(2), .02)
        self.assertFalse(np.any(waves.h))
        waves.advance(sites, displaced, .02)
        amplitude = np.max(np.abs(waves.h))
        self.assertGreater(amplitude, 1.e-5)
        self.assertLess(amplitude, .005)
        for _ in range(100):
            waves.advance(sites, displaced, .02)
        self.assertLess(np.max(np.abs(waves.h)), .01*amplitude)
        self.assertAlmostEqual(float(waves.h.sum()), 0., places=10)
        np.testing.assert_array_equal(waves.h[~waves.wet], 0.)
        waves.advance(sites, np.zeros(2), .02)
        self.assertLess(float(waves.h.min()), -.8*amplitude)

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

    def test_refraction_tolerance_is_local_to_the_tube_scene(self):
        task = load_task("mark_tube_leak", check_assets=False)
        stage = Mock()
        stage.GetMetadataByDictKey.return_value = None
        carb = Mock()
        settings = carb.settings.get_settings.return_value
        tolerance = "/rtx/translucency/worldEps"
        with patch.dict("sys.modules", {"carb": carb}):
            settings.get.return_value = 1.
            with self.assertRaisesRegex(RuntimeError, "stop"):
                with task.simulation_options(stage):
                    settings.set.assert_called_once_with(tolerance, .00012)
                    raise RuntimeError("stop")
            settings.set.assert_called_with(tolerance, 1.)
            settings.reset_mock()
            settings.get.return_value = None
            with task.simulation_options(stage):
                settings.set.assert_called_once_with(tolerance, .00012)
            settings.destroy_item.assert_called_once_with(tolerance)
            settings.reset_mock()
            stage.GetMetadataByDictKey.return_value = {"rtx:translucency:worldEps": .0005}
            with task.simulation_options(stage):
                settings.set.assert_not_called()
            settings.destroy_item.assert_not_called()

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
    def test_two_dabs_close_to_the_leak_can_still_be_too_far_apart(self):
        import torch
        from pxr import Usd
        from test.physics.fixtures import Body, pose

        stage = Usd.Stage.CreateInMemory()
        task = load_task("mark_tube_leak")
        task.setup(stage, seed=0)
        task.hole = np.array([0., np.pi/2])
        n = len(task.bath.paths)
        frames = Rotation.from_euler("z", np.arange(n)*(2*np.pi/n)).as_matrix()
        centres = frames[:, :, 0]*task.bath.radius + [0., 0., .08]
        task.bath.bind = Mock()
        task.bath.poses = Mock(return_value=(centres, frames))
        sim = Mock()
        sim.settings.dt = .004
        sim.scene.rigid_objects = {"/World/Basin": Body(pose()), "/World/Chalk": Body(pose())}
        task.reset(sim)

        def touch(offset, force, lift=0.):
            site = task.point(task.hole + [offset, 0.])
            task.chalk.set(pose(*(site*1000 + [0., 0., lift])))
            counts = torch.zeros((1, n), dtype=torch.int32)
            counts[0, 0] = int(force != 0.)
            task.contact.get_contact_data.return_value = (
                torch.tensor([[force]]), torch.tensor(site[None]), None, None, counts, torch.zeros_like(counts))
            return task.evaluate()

        # Each dab is about 13 mm from the puncture. Both are within
        # tolerance individually, but the total span exceeds 20 mm.
        self.assertFalse(touch(0., .001).metrics["marked"])
        self.assertTrue(touch(-.11, -.2).metrics["marked"])
        for _ in range(90):
            self.assertFalse(touch(-.11, 0., lift=5.).success)
        self.assertTrue(touch(.11, .2).metrics["marked"])
        for _ in range(90):
            result = touch(.11, 0., lift=40.)
        self.assertGreater(result.metrics["clear_seconds"], task.config.success.stable_s)
        self.assertLess(result.metrics["error_mm"], task.config.success.mark_mm)
        self.assertGreater(result.metrics["spread_mm"], task.config.success.spread_mm)
        self.assertFalse(result.success)

    def test_tube_starts_dry_and_clears_the_lip_before_entering_water(self):
        from pxr import Usd, UsdGeom, UsdShade

        task = load_task("mark_tube_leak")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=20)
        bath = task.bath
        line = task.skin.ripples
        cache = UsdGeom.XformCache()
        poses = np.stack([np.asarray(cache.GetLocalToWorldTransform(stage.GetPrimAtPath(path))).T
                          for path in bath.paths])
        centres, frames = poses[:, :3, 3], poses[:, :3, :3]
        bottom = centres[:, 2] - bath.section
        np.testing.assert_allclose(bottom, bath.origin[2], atol=.0002)
        self.assertGreater(np.linalg.norm(centres[:, :2].mean(axis=0)-bath.origin[:2]),
                           .173+bath.radius+bath.section)
        self.assertTrue(line.mask.all())
        self.assertFalse(task.stream.air)
        skin = task.skin.skin
        material, _ = UsdShade.MaterialBindingAPI(skin.GetPrim()).ComputeBoundMaterial()
        surface, _, _ = material.ComputeSurfaceSource()
        self.assertFalse(surface.GetInput("opacity"))
        self.assertEqual(skin.GetNormalsInterpolation(), "vertex")
        self.assertEqual(len(skin.GetPointsAttr().Get()), len(skin.GetNormalsAttr().Get()))
        # Probe the physical waterline without prescribing the expert's path.
        offsets = centres-centres.mean(axis=0)
        for height, touches in ((.148, False), (.091, False), (.078, True), (.037, False)):
            task.skin.update(offsets+bath.origin+[0., 0., height], frames, [])
            self.assertEqual(bool(np.any(~line.mask)), touches)
            self.assertEqual(bool(np.any(line.meniscus)), touches)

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
        basin = stage.GetPrimAtPath("/World/Basin/Visuals")
        self.assertTrue(basin.GetChild("Water").GetAttribute("primvars:doNotCastShadows").Get())
        self.assertFalse(basin.GetChild("Bowl").GetAttribute("primvars:doNotCastShadows").Get())

    def test_tube_and_stream_move_at_both_video_exposures(self):
        task = load_task("mark_tube_leak")
        task._sim = Mock()
        task._sim.settings.render_interval = 10
        task._sim.settings.dt = .004
        task.bath, task.skin, task.stream = Mock(), Mock(), Mock()
        task.positions, task.frames, task.marks = [], [], []
        for step in range(10):
            task._sim.physics_steps = step
            task.before_step()
            frames = (step + 1) // 5
            self.assertEqual(task.skin.update.call_count, frames)
            self.assertEqual(task.stream.update.call_count, frames)
            self.assertEqual(task.skin.ripples.update.call_count, frames)
        self.assertEqual(task.bath.step.call_count, 10)

    def test_water_follows_the_rubber_instead_of_refracting_dry_wax(self):
        from pxr import Usd

        task = load_task("mark_tube_leak")
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=20)
        wave = task.skin.ripples
        xy = wave.points[wave.faces, :2].mean(axis=1)
        radial = np.linalg.norm(xy, axis=1)
        crown = abs(radial-task.bath.radius) < .008
        self.assertTrue(wave.mask.all())
        self.assertFalse(np.any(wave.meniscus))
        angles = np.linspace(0., 2*np.pi, 120, endpoint=False)
        level = task.bath.level
        line = np.stack([task.bath.radius*np.cos(angles), task.bath.radius*np.sin(angles),
                         np.full(len(angles), level+.011)], axis=1)
        wave.expose(line, task.bath.section, level)
        self.assertFalse(wave.mask[crown].any())
        self.assertLess(float(wave.meniscus.min()), -.0003)
        self.assertTrue(wave.mask[radial < .092].all())
        self.assertTrue(wave.mask[radial > .151].all())
        n = wave.mask.sum()
        self.assertEqual(len(wave.mesh.GetFaceVertexIndicesAttr().Get()), 3*n)
        # Water closes over a submerged segment, while the opposite arc still
        # protrudes through the free surface.
        line[:, 2] = level-.014*(1.+np.cos(angles))
        wave.expose(line, task.bath.section, level)
        self.assertTrue(wave.mask[crown & (xy[:, 0] > .10)].all())
        self.assertFalse(wave.mask[crown & (xy[:, 0] < -.10)].any())
        self.assertEqual(len(wave.mesh.GetFaceVertexCountsAttr().Get()), wave.mask.sum())
        np.testing.assert_array_equal(wave.mesh.GetFaceVertexIndicesAttr().Get(), wave.faces[wave.mask].ravel())
        self.assertEqual(wave.mesh.GetNormalsInterpolation(), "vertex")
        normals = np.array(wave.mesh.GetNormalsAttr().Get())
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1., atol=1.e-6)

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
        initial = np.array(wave.mesh.GetPointsAttr().Get())
        normal = np.array(wave.mesh.GetNormalsAttr().Get())
        edge = np.linalg.norm(initial[:, :2], axis=1) > .159
        self.assertGreater(initial[edge, 2].mean(), level+.0003)
        origin = np.array([.122, 0., level-.02])
        task.stream.air = [(origin, .025, .0024, 1)]
        wave.update(task.stream.update(level))
        np.testing.assert_array_equal(wave.mesh.GetPointsAttr().Get(), initial)
        task.stream.air = [(origin, .165, .0024, 1)]
        wave.update(task.stream.update(level))
        points = np.array(wave.mesh.GetPointsAttr().Get())
        d = np.linalg.norm(points[:, :2]-origin[:2], axis=1)
        moved = points[:, 2] != initial[:, 2]
        self.assertGreater(moved.sum(), 10)
        self.assertLess(d[moved].max(), .03)
        self.assertTrue(np.all(wave.points[moved, 2] > .0649))
        # A ripple changes the slope of exposed triangles. Authoring the
        # static volume's normals here would hide that change in the render.
        triangles = points[wave.faces[wave.mask]]
        slopes = np.ptp(triangles[:, :, 2], axis=1)
        self.assertGreater(np.count_nonzero(slopes > 1.e-5), 0)
        self.assertGreater(np.max(np.abs(np.asarray(wave.mesh.GetNormalsAttr().Get())-normal)), .01)
        task.stream.air = []
        wave.update(task.stream.update(level))
        np.testing.assert_array_equal(wave.mesh.GetPointsAttr().Get(), initial)
        np.testing.assert_array_equal(wave.mesh.GetNormalsAttr().Get(), normal)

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
