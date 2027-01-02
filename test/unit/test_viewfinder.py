"""The preview follows the lens while the thumbnail records actual shutter events."""

from importlib.util import find_spec
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from env.camera.viewfinder import Viewfinder
from tasks.definitions.photograph_homework import shutter_yaw
from tasks.registry import load_task


class ShutterClearanceTests(TestCase):
    def test_wrist_camera_clears_lamp_handle_with_minimal_rotation(self):
        # Offsets span the lamp swing and independent stand and shutter positions.
        for dx in (59., 68., 79.3, 96., 120., 151.):
            for dy in (-26., -29.7, -41., -55., -73.):
                delta = np.array([dx, dy])
                yaw = np.radians(shutter_yaw(delta))
                housing = 68. * np.array([np.cos(yaw), np.sin(yaw)])
                if np.linalg.norm(delta - [68., 0.]) >= 41.:
                    self.assertAlmostEqual(yaw, 0.)
                else:
                    self.assertGreater(yaw, 0.)
                    self.assertAlmostEqual(np.linalg.norm(delta - housing), 41.)


class DisplayTests(TestCase):
    def test_initial_preview_waits_for_the_lens_without_reusing_stale_frames(self):
        screen = Viewfinder("lens", "material")
        screen.sensor = Mock()
        screen._provider = Mock()
        render = Mock()
        frame = np.full((1200, 900, 4), 255, dtype=np.uint8)
        screen.sensor.get_data.side_effect = [None, np.array([]), frame, None]
        screen.update(warmup_render=render)
        self.assertEqual(render.call_count, 2)
        self.assertTrue(screen._texture[:1200, :, :3].all())
        with self.assertRaisesRegex(RuntimeError, "Missing viewfinder frame"):
            screen.update()
        screen._provider.set_data_array.assert_called_once()

    def test_permanently_missing_preview_fails_during_warmup(self):
        screen = Viewfinder("lens", "material")
        screen.sensor = Mock()
        screen.sensor.get_data.return_value = np.array([])
        render = Mock()
        with patch("env.camera.warmup.monotonic", side_effect=[50., 50., 79., 80.]):
            with self.assertRaisesRegex(RuntimeError, "Missing viewfinder frame"):
                screen.update(warmup_render=render)
        self.assertEqual(render.call_count, 2)

    def test_live_view_preserves_one_pixel_strokes(self):
        screen = Viewfinder("lens", "material")
        screen.sensor = Mock()
        screen._provider = Mock()
        frame = np.full((1200, 900, 4), 255, dtype=np.uint8)
        frame[500:700, 451, :3] = 0
        screen.sensor.get_data.return_value = frame
        screen.update()
        np.testing.assert_array_equal(screen._texture[600, 450:453, 0], [122, 0, 122])

    def test_live_view_and_last_exposure_are_independent(self):
        screen = Viewfinder("lens", "material")
        screen.sensor = Mock()
        screen._provider = Mock()
        screen.sensor.get_data.return_value = frame = np.zeros((1200, 900, 4), dtype=np.uint8)
        frame[:] = [190, 100, 40, 255]
        frame[600:] = [60, 80, 120, 255]
        screen.update()
        self.assertFalse(screen._texture[1200:, :, :3].any())
        screen.shutter()
        screen.update()
        self.assertTrue((screen._texture[0] == 255).all())
        frame[:] = [30, 40, 50, 255]
        for _ in range(5):
            screen.update()
        published, resolution = screen._provider.set_data_array.call_args.args
        self.assertEqual(resolution, [900, 1500])
        image = published.reshape(1500, 900, 4)
        # The shader receives linear emission at the panel brightness. The
        # live view changed while the thumbnail retained both original halves.
        np.testing.assert_array_equal(image[0, 0], [2, 3, 4, 255])
        np.testing.assert_array_equal(image[1210, 20], [63, 16, 3, 255])
        np.testing.assert_array_equal(image[1490, 20], [6, 10, 23, 255])
        screen.shutter()
        screen.update()
        np.testing.assert_array_equal(screen._texture[1210, 20], [2, 3, 4, 255])

    def test_screen_windows_match_the_lens_and_texture_regions(self):
        if not find_spec("pxr"):
            self.skipTest("Run with scripts/usd_python.sh for USD checks")
        from pxr import Usd, UsdGeom, UsdShade

        stage = Usd.Stage.CreateInMemory()
        task = load_task("photograph_homework")
        task.setup(stage, seed=0)
        viewer = task.viewfinder
        lens = UsdGeom.Camera.Get(stage, viewer.lens)
        self.assertAlmostEqual(lens.GetHorizontalApertureAttr().Get() / lens.GetVerticalApertureAttr().Get(), .75)
        for part, bounds in (("LiveView", (0., .2, 1., 1.)), ("LastExposure", (0., 0., .25, .2))):
            mesh = UsdGeom.Mesh.Get(stage, "/World/Phone/Visuals/" + part)
            material, _ = UsdShade.MaterialBindingAPI(mesh).ComputeBoundMaterial()
            self.assertEqual(str(material.GetPath()), viewer.material)
            xyz = np.asarray(mesh.GetPointsAttr().Get())
            uv = np.asarray(UsdGeom.PrimvarsAPI(mesh).GetPrimvar("st").Get())
            np.testing.assert_allclose(np.r_[uv.min(axis=0), uv.max(axis=0)], bounds, atol=1e-6)
            # The physical screen and lens both have +X up, -Y right.
            self.assertAlmostEqual(np.ptp(xyz[:, 1]) / np.ptp(xyz[:, 0]), .75, places=5)
            self.assertGreater(np.corrcoef(xyz[:, 0], uv[:, 1])[0, 1], .999)
            self.assertLess(np.corrcoef(xyz[:, 1], uv[:, 0])[0, 1], -.999)
