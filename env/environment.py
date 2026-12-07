"""Assemble a benchmark environment and configure the Isaac runtime for its observations."""

from contextlib import contextmanager
from pathlib import Path

import yaml

from env.camera_manager import CameraManager
from env.mounts import clear_legacy_rig
from env.robot_manager import DEFAULT_ROBOT_CONFIG, RobotManager
from env.robot_manager.camera_assembly import assemble_camera_housings
from env.scene_manager.scene import compose_scene

CONFIG = Path(__file__).resolve().parents[1] / "env_cfg"
AUTO_EXPOSURE = "rtx:post:histogram:enabled"


def _rtx_camera_settings(cameras):
    exposure = cameras.exposure
    return {
        AUTO_EXPOSURE: exposure["auto_exposure"],
        "rtx:post:tonemap:filmIso": float(exposure["iso"]),
        "rtx:post:tonemap:fNumber": float(exposure["f_number"]),
        "rtx:post:tonemap:exposureTime": float(exposure["shutter_seconds"]),
    }


@contextmanager
def _assembly_transaction(stage):
    from pxr import Sdf

    layer = stage.GetRootLayer()
    previous = Sdf.Layer.CreateAnonymous()
    previous.TransferContent(layer)
    try:
        yield
    except Exception:
        layer.TransferContent(previous)
        raise


class Environment:
    def __init__(self, *, sim_config=CONFIG / "sim" / "default.yaml", robot_config=DEFAULT_ROBOT_CONFIG, cameras=None):
        with Path(sim_config).open() as stream:
            config = yaml.safe_load(stream)
        self.robot_manager = RobotManager(robot_config)
        self.camera_manager = CameraManager() if cameras is None else cameras
        # Also accept older simulation profiles that supplied the camera rate and raw RTX values.
        self.render_loop_hz = config.get("app_updates_per_second", config.get("render_loop_hz"))
        if type(self.render_loop_hz) is not int or self.render_loop_hz < 1:
            raise ValueError("app_updates_per_second must be a positive integer.")
        self.observation_hz = config.get("observation_hz", self.camera_manager.capture_fps)
        if type(self.observation_hz) is not int or self.observation_hz < 1:
            raise ValueError("observation_hz must be a positive integer.")
        self.render_settings = {**_rtx_camera_settings(self.camera_manager), **config.get("render_settings", {})}

    def compose(self, stage, scene=None, *, layers=(), **scene_options):
        from pxr import Usd

        with _assembly_transaction(stage):
            compose_scene(stage, scene, layers=layers, **scene_options)
            self.robot_manager.create(stage.GetDefaultPrim())
            self._mount_cameras(stage, "/World")
            with Usd.EditContext(stage, stage.GetRootLayer()):
                settings = stage.GetMetadataByDictKey("customLayerData", "renderSettings") or {}
                stage.SetMetadataByDictKey("customLayerData", "renderSettings", {**settings, **self.render_settings})
        return stage

    def mount_cameras(self, stage, root="/World"):
        """Install hardware on the loaded robot, then bind the enabled optical sensors."""
        with _assembly_transaction(stage):
            self._mount_cameras(stage, root)

    def _mount_cameras(self, stage, root):
        world = stage.GetPrimAtPath(root)
        if not world or not world.IsDefined():
            raise ValueError(f"Camera environment root {root} is missing.")
        clear_legacy_rig(world)
        self.camera_manager.create_fixed_mounts(world)
        assemble_camera_housings(world, self.camera_manager.models, brackets=self.camera_manager.brackets)
        self.camera_manager.mount(stage, root)

    def configure_runtime(self):
        """Set the app loop on startup. Reapply the post-processing values when a stage opens."""
        import carb

        carb.settings.get_settings().set_int("/app/runLoops/main/rateLimitFrequency", self.render_loop_hz)
        self.apply_render_settings()

    def apply_render_settings(self, *, auto_exposure=None):
        import carb

        settings = carb.settings.get_settings()
        for key, value in self.render_settings.items():
            if key == AUTO_EXPOSURE and auto_exposure is not None:
                value = auto_exposure
            settings.set("/" + key.replace(":", "/"), value)

    def create_sensor(self, name, root="/World"):
        return self.camera_manager.create_sensor(name, root, frequency_hz=self.observation_hz)
