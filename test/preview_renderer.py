"""Render static USD room previews with RTX path tracing."""

import json
import math
import os
import sys
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory


class PreviewRenderer:
    def __init__(self, gpu, width=800, height=500):
        self.size = (width, height)
        self.runtime = TemporaryDirectory(prefix="active-bench-")
        self.env_changes = {}
        self.app = None
        try:
            self._configure_linux_runtime()
            from isaacsim import SimulationApp

            self.app = SimulationApp({
                "headless": True, "renderer": "PathTracing", "active_gpu": gpu,
                "multi_gpu": False, "limit_cpu_threads": 8,
                "width": width, "height": height, "samples_per_pixel_per_frame": 32,
                # Load full-resolution maps even when the first observation is a close-up.
                "extra_args": ["--/rtx-transient/resourcemanager/enableTextureStreaming=false",
                               "--/rtx-transient/resourcemanager/texturestreaming/async=false"],
            })
            import carb
            import omni.replicator.core as rep

            settings = carb.settings.get_settings()
            settings.set_string_array("/persistent/app/hydra/material/renderContexts", ["mdl", "mtlx", ""])
            settings.set_bool("/rtx/post/histogram/enabled", False)
            rep.orchestrator.set_capture_on_play(False)
        except BaseException:
            self.close()
            raise

    def _configure_linux_runtime(self):
        # Some headless containers expose the NVIDIA library and an empty ICD manifest.
        # Supply a process-local manifest in precisely that case.
        tmp = Path(self.runtime.name)
        manifest = Path("/etc/vulkan/icd.d/nvidia_icd.json")
        driver = Path("/usr/lib/x86_64-linux-gnu/libGLX_nvidia.so.0")
        if (not os.environ.get("VK_ICD_FILENAMES") and not os.environ.get("VK_DRIVER_FILES")
                and manifest.is_file() and manifest.stat().st_size == 0 and driver.is_file()):
            path = tmp / "nvidia_icd.json"
            path.write_text(json.dumps({"file_format_version": "1.0.0", "ICD": {
                "library_path": str(driver), "api_version": "1.3.0"}}))
            self.env_changes["VK_ICD_FILENAMES"] = str(path)
        if not os.environ.get("XDG_RUNTIME_DIR"):
            self.env_changes["XDG_RUNTIME_DIR"] = str(tmp)
        os.environ.update(self.env_changes)

    def render(self, scene_path, view, settings):
        import omni.usd
        from pxr import Usd

        ctx = omni.usd.get_context()
        if not ctx.open_stage(str(scene_path)):
            raise RuntimeError(f"Could not open {scene_path} for the preview.")
        self.app.update()
        while ctx.get_stage_loading_status()[2]:
            self.app.update()
        stage = ctx.get_stage()
        with Usd.EditContext(stage, stage.GetSessionLayer()):
            camera = create_preview_camera(stage, view, settings)
            return capture_rgb(str(camera.GetPath()), self.size)

    def close(self):
        for key in self.env_changes:
            os.environ.pop(key, None)
        self.runtime.cleanup()
        if self.app is not None:
            # Standalone Kit can exit inside close(). Report Python failures first.
            if sys.exc_info()[1] is not None:
                import omni.kit.app

                traceback.print_exc()
                omni.kit.app.get_app().post_quit(1)
            self.app.close()


def _view_transform(position, target):
    from pxr import Gf

    for point in (position, target):
        if len(point) != 3 or not all(math.isfinite(value) for value in point):
            raise ValueError("Camera coordinates must contain three finite values.")
    eye = Gf.Vec3d(*position)
    target = Gf.Vec3d(*target)
    direction = target - eye
    if direction.GetLength() < 1e-8:
        raise ValueError("Camera position coincides with its look-at target.")
    up = Gf.Vec3d.ZAxis()
    if abs(Gf.Dot(direction.GetNormalized(), up)) > 0.9999:
        up = Gf.Vec3d.YAxis()
    return Gf.Matrix4d().SetLookAt(eye, target, up).GetInverse()


def create_preview_camera(stage, name, config):
    from pxr import Gf, UsdGeom

    transform = _view_transform(config["position"], config["look_at"])
    camera = UsdGeom.Camera.Define(stage, f"/Preview/{name}")
    camera.CreateFocalLengthAttr(config["focal_length"])
    camera.CreateHorizontalApertureAttr(config["horizontal_aperture"])
    camera.CreateVerticalApertureAttr(config["vertical_aperture"])
    camera.CreateClippingRangeAttr(Gf.Vec2f(*config["clipping_range"]))
    camera.MakeMatrixXform().Set(transform)
    return camera


def capture_rgb(camera_path, size):
    import numpy as np
    import omni.replicator.core as rep
    from PIL import Image

    product = rep.create.render_product(camera_path, size)
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    try:
        rgb.attach(product)
        for _ in range(3):
            rep.orchestrator.step(rt_subframes=8, pause_timeline=True, delta_time=0.0)
        data = np.array(rgb.get_data(), copy=True)
        if data.ndim != 3 or data.shape[:2] != size[::-1] or data.shape[2] < 3:
            raise RuntimeError(f"Invalid camera frame dimensions {data.shape}")
        return Image.fromarray(data[:, :, :3])
    finally:
        rgb.detach(product)
        product.destroy()
