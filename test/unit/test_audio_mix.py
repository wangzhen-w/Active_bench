"""Counterbalanced cue cards, mechanical calibration and two-fader release checks."""

from collections import Counter
from importlib.util import find_spec
from itertools import combinations, product
import unittest

import numpy as np

from tasks.definitions.set_audio_mix import CHANNELS, LEVELS, layout, placement
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import Episode, pose

USD = unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")


class CueTests(unittest.TestCase):
    def test_every_pair_occurs_at_four_different_mixer_positions(self):
        cfg = load_task("set_audio_mix").config
        self.assertEqual(cfg.cue.kind, "glare")
        self.assertFalse(cfg.cue.paths)
        self.assertEqual(Counter(map(layout, seeds_for("set_audio_mix"))),
                         Counter({pair: 4 for pair in product(LEVELS, repeat=2)}))
        points = {placement(seed) for seed in seeds_for("set_audio_mix")}
        self.assertEqual(len(points), len(seeds_for("set_audio_mix")))
        self.assertGreater(np.ptp(list(points), axis=0).min(), 14.)
        self.assertGreater(np.ptp(list(points), axis=0).max(), 55.)
        self.assertNotIn(5, LEVELS)
        self.assertEqual(layout(0), (2, 8))
        for value in (0., .5, 1.):
            with self.assertRaises(ValueError):
                type(cfg.success).model_validate(cfg.success.model_dump() | {"level_tolerance": value})

    @USD
    def test_print_is_flush_and_the_two_glyphs_vary_independently(self):
        from pxr import UsdGeom, UsdShade

        contours = {}
        for seed in seeds_for("set_audio_mix"):
            e = Episode("set_audio_mix", seed)
            frame = e.task.device.GetChild("Frame")
            dx, dy = placement(seed)
            np.testing.assert_allclose(e.start["Mixer/Frame"][:2, 3]*1000, [-120 + dx, dy], atol=.01)
            a, b = layout(seed)
            self.assertEqual(frame.GetVariantSet("Mix").GetVariantSelection(), f"{a}_{b}")
            visuals = frame.GetChild("Visuals")
            substrate = UsdGeom.Mesh(visuals.GetChild("MixSurface"))
            letters = UsdGeom.Mesh(visuals.GetChild("MixPrint"))
            for layer in (substrate, letters):
                material = UsdShade.MaterialBindingAPI(layer).ComputeBoundMaterial()[0]
                shader = material.ComputeSurfaceSource()[0]
                self.assertEqual(shader.GetInput("clearcoat").Get(), 1.)
                self.assertLess(shader.GetInput("clearcoatRoughness").Get(), .1)
                z = np.asarray(layer.GetPointsAttr().Get())[:, 2]
                np.testing.assert_allclose([z.min(), z.max()], [.0747, .075], atol=1e-7)
            # Only examine the physical contours, excluding the fixed words and divider.
            points = np.asarray(letters.GetPointsAttr().Get())
            for level, y in ((a, .024), (b, -.024)):
                digit = points[(abs(points[:, 0]) < .012) & (abs(points[:, 1]-y) < .018)]
                np.testing.assert_allclose([digit[:, 0].min(), digit[:, 0].max()], [-.011, .011], atol=1e-7)
                xy = np.unique(digit[:, :2]-[0, y], axis=0)
                # Mirrored offsets are added to vertices before USD float32 storage.
                np.testing.assert_allclose(xy, contours.setdefault(level, xy), atol=2e-8)
            metrics = e.tick().metrics
            self.assertEqual(e.task.instruction, e.task.config.instruction)
            for channel in ("mic", "music"):
                self.assertAlmostEqual(metrics[channel+"_level"], 5.)
                self.assertFalse(metrics[channel+"_touched"])
        for a, b in combinations(contours.values(), 2):
            self.assertFalse(a.shape == b.shape and np.allclose(a, b))

    @USD
    def test_the_reflection_covers_both_readings_until_the_camera_moves(self):
        from pxr import Usd, UsdGeom, UsdLux

        from env.scene.composition import compose_scene
        from test.demos.kinematics import offline_chains, table
        from test.demos.views import load_views

        cfg = load_task("set_audio_mix").config
        head = offline_chains()["C"]
        home = head.fk(head.home)[:3, 3]
        inspected = head.fk(load_views("set_audio_mix")["mixer targets"]["q"][-1])[:3, 3]
        # Two 22 mm high digits, either side of the MIC / MUSIC divider.
        centre = np.array(cfg.objects["Mixer"].position)*1000
        centre[2] += 75 - 765
        positions = [centre + [*placement(seed), 0.] for seed in seeds_for("set_audio_mix")]

        for fixture in cfg.cue.lamps:
            stage = Usd.Stage.CreateInMemory()
            compose_scene(stage, mode="clean", limits={"lamps": [fixture]})
            lights = stage.GetPrimAtPath("/World/Lights/CeilingMount/Fixture/Lights")
            self.assertTrue(lights.GetChild("Key"))
            for lamp in lights.GetChildren():
                rect = UsdLux.RectLight(lamp)
                frame = table(np.asarray(UsdGeom.Xformable(lamp).ComputeLocalToWorldTransform(0)).T)
                half = 500*np.array([rect.GetWidthAttr().Get(), rect.GetHeightAttr().Get()])

                def reflected(eye, extent):
                    # Reflect the viewing rays in the plane of the laminate.
                    # Find their intersection with the actual ceiling panel.
                    points = np.array([p+[x, y, 0.] for p in positions for x in (-extent, extent)
                                       for y in (-33, -15, 15, 33)])
                    rays = (points-eye)*[1., 1., -1.]
                    t = ((frame[:3, 3]-points) @ frame[:3, 2]) / (rays @ frame[:3, 2])
                    hit = (points+t[:, None]*rays-frame[:3, 3]) @ frame[:3, :2]
                    return (t > 0) & np.all(abs(hit) < half, axis=1)

                with self.subTest(fixture=fixture, panel=lamp.GetName()):
                    if lamp.GetName() == "Key":
                        # The narrower inspection bar covers the centre of
                        # each glyph. The clean scene covers at least 20 mm.
                        self.assertTrue(reflected(home, 10 if fixture == "bench_key" else 4).all())
                    self.assertFalse(reflected(inspected, 11).any())

    @USD
    def test_guides_span_exactly_the_printed_interval_and_do_not_spring_back(self):
        from pxr import UsdPhysics

        e = Episode("set_audio_mix")
        self.assertAlmostEqual(e.task._pitch, .006)
        for channel in CHANNELS:
            joint = UsdPhysics.PrismaticJoint(e.task.device.GetChild(channel+"Guide"))
            drive = UsdPhysics.DriveAPI.Get(joint.GetPrim(), "linear")
            self.assertEqual(joint.GetAxisAttr().Get(), "X")
            self.assertEqual(drive.GetStiffnessAttr().Get(), 0.)
            self.assertEqual(drive.GetDampingAttr().Get(), 25.)
            self.assertEqual(drive.GetMaxForceAttr().Get(), .5)
            pivot = joint.GetLocalPos0Attr().Get()[0]
            self.assertAlmostEqual(pivot+joint.GetLowerLimitAttr().Get(), e.task._zero)
            self.assertAlmostEqual(pivot+joint.GetUpperLimitAttr().Get(), e.task._zero+10*e.task._pitch)


@USD
class MixTests(unittest.TestCase):
    def set_levels(self, episode, mic, music):
        for channel, level in zip(CHANNELS, (mic, music)):
            path = "Mixer/" + channel
            episode.bodies[path].set(episode.start[path] @ pose(6*(level-5)))

    def test_no_credit_for_untouched_or_swapped_controls(self):
        e = Episode("set_audio_mix")
        self.set_levels(e, 2, 8)
        self.assertFalse(e.wait().success)
        e.fingers["Mixer/Music"] = 1
        self.assertTrue(e.tick().metrics["music_touched"])
        e.fingers.clear()
        self.assertFalse(e.wait().metrics["operated"])
        e.fingers["Mixer/Mic"] = 1
        self.assertTrue(e.tick().metrics["operated"])
        e.fingers.clear()
        for pair in ((8, 2), (2, 5), (5, 8), (2.31, 8), (2, 7.69)):
            self.set_levels(e, *pair)
            self.assertFalse(e.wait().success, pair)
        self.set_levels(e, 2.29, 7.71)
        self.assertTrue(e.wait().success)

    def test_both_released_stable_and_mixer_in_place(self):
        e = Episode("set_audio_mix", seed=5)
        self.set_levels(e, *e.task.targets)
        e.fingers = {"Mixer/Mic": 1, "Mixer/Music": 1}
        self.assertFalse(e.wait().success)
        e.fingers = {"Mixer/Frame": 1}
        self.assertFalse(e.wait().success)
        e.fingers.clear()
        self.assertFalse(e.tick(110).success)
        velocity = e.bodies["Mixer/Music"].data.root_lin_vel_w
        velocity[0, 0] = .003
        self.assertEqual(e.tick().metrics["stable_seconds"], 0.)
        velocity.zero_()
        self.assertFalse(e.tick(110).success)
        self.assertTrue(e.tick(20).success)
        e.bodies["Mixer/Frame"].set(e.start["Mixer/Frame"] @ pose(yaw=4))
        self.assertEqual(e.tick().failure, "instrument_moved")
        e.bodies["Mixer/Frame"].set(e.start["Mixer/Frame"])
        self.assertFalse(e.wait().success)
        self.assertEqual(e.tick().failure, "instrument_moved")
