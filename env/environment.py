"""Assemble a benchmark environment and configure the Isaac runtime for its observations."""

from contextlib import contextmanager
from pathlib import Path

import yaml

from env.camera_manager import CameraManager
from env.robot_manager import DEFAULT_ROBOT_CONFIG, RobotManager, assemble_camera_housings
from env.scene_manager import compose_scene
from env.simulation_manager import SimulationRuntime, SimulationSettings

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
        self.simulation_settings = SimulationSettings.from_config(config)
        self.robot_manager = RobotManager(robot_config)
        self.camera_manager = CameraManager() if cameras is None else cameras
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
        self.camera_manager.create_fixed_mounts(world)
        assemble_camera_housings(world, self.camera_manager.models, brackets=self.camera_manager.brackets)
        self.camera_manager.mount(stage, root)

    def configure_runtime(self):
        """Apply startup settings; the physics runtime reapplies the limiter after initialization."""
        self.simulation_settings.apply_rate_limit()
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

    def create_simulation(self, *, device="cpu"):
        """Create the physics runtime after composing/opening this environment's stage."""
        simulation = SimulationRuntime.create(self.simulation_settings, device=device)
        # Environment settings take precedence over Isaac Lab's rendering preset.
        self.apply_render_settings()
        return simulation

    def create_motion(self, world, name, *, simulation=None, step=None, **motion_options):
        """Create the shared motion interface for an assembled robot instance."""
        from env.motion_manager import RobotMotion

        if name not in self.robot_manager.instances:
            raise ValueError(f'Unknown robot instance {name!r}.')
        robot = world.GetChild(name)
        if not robot or not robot.IsActive():
            raise ValueError(f'{world.GetPath()}/{name}: compose the robot before creating motion.')
        motion = RobotMotion(robot, **motion_options)
        if simulation is not None:
            motion.initialize(simulation, step=step)
        return motion
