"""Assemble a benchmark environment and configure the Isaac runtime for its observations."""

from contextlib import contextmanager

from env.camera.camera import VirtualCameras
from env.robot.config import DEFAULT_ROBOT_CONFIG
from env.robot.robot import RobotAssembly
from env.scene.composition import compose_scene
from env.simulation.runtime import SimulationRuntime, apply_rate_limit, apply_render_preset
from env.simulation.config import DEFAULT_SIM_CONFIG, load_config as load_simulation_config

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
    def __init__(self, *, sim_config=DEFAULT_SIM_CONFIG, robot_config=DEFAULT_ROBOT_CONFIG, cameras=None):
        self.simulation_settings = load_simulation_config(sim_config)
        self.robots = RobotAssembly(robot_config)
        self.cameras = VirtualCameras() if cameras is None else cameras
        observation_hz = self.simulation_settings.observation_hz
        self.observation_hz = self.cameras.capture_fps if observation_hz is None else observation_hz
        self.render_settings = {**_rtx_camera_settings(self.cameras), **self.simulation_settings.render_settings}
        mode = self.simulation_settings.antialiasing
        if mode == "Off":
            # Isaac Sim otherwise restricts the selection to DLSS and DLAA.
            self.render_settings["rtx-transient:post:aa:limitedOps"] = False
            self.render_settings["rtx-transient:dldenoiser:enabled"] = False
        self.render_settings["rtx:post:aa:op"] = {"Off": 0, "DLSS": 3, "DLAA": 4}[mode]

    def compose(self, stage, scene=None, *, layers=(), **scene_options):
        from pxr import Usd

        with _assembly_transaction(stage):
            compose_scene(stage, scene, layers=layers, **scene_options)
            self.robots.create(stage.GetDefaultPrim())
            self.cameras.mount(stage)
            with Usd.EditContext(stage, stage.GetRootLayer()):
                settings = stage.GetMetadataByDictKey("customLayerData", "renderSettings") or {}
                stage.SetMetadataByDictKey("customLayerData", "renderSettings", {**settings, **self.render_settings})
        return stage

    def mount_cameras(self, stage, root="/World"):
        """Reconfigure virtual cameras on an assembled stage, leaving hardware intact."""
        with _assembly_transaction(stage):
            self.cameras.mount(stage, root)

    def configure_runtime(self):
        """Apply startup settings; the physics runtime reapplies the limiter after initialization."""
        apply_rate_limit(self.simulation_settings)
        apply_render_preset(self.simulation_settings)
        self.apply_render_settings()

    def apply_render_settings(self, *, auto_exposure=None):
        import carb

        settings = carb.settings.get_settings()
        for key, value in self.render_settings.items():
            if key == AUTO_EXPOSURE and auto_exposure is not None:
                value = auto_exposure
            settings.set("/" + key.replace(":", "/"), value)

    def create_sensor(self, name, root="/World"):
        return self.cameras.create_sensor(name, root, frequency_hz=self.observation_hz)

    def create_simulation(self, *, device="cpu"):
        """Create the physics runtime after composing/opening this environment's stage."""
        simulation = SimulationRuntime.create(self.simulation_settings, device=device)
        # Environment settings take precedence over Isaac Lab's rendering preset.
        self.apply_render_settings()
        return simulation

    def create_motion(self, world, name, *, simulation=None, step=None, **motion_options):
        """Create the shared motion interface for an assembled robot instance."""
        from env.motion.motion import RobotMotion

        if name not in self.robots.instances:
            raise ValueError(f'Unknown robot instance {name!r}.')
        robot = world.GetChild(name)
        if not robot or not robot.IsActive():
            raise ValueError(f'{world.GetPath()}/{name}: compose the robot before creating motion.')
        motion = RobotMotion(robot, **motion_options)
        if simulation is not None:
            motion.initialize(simulation, step=step)
        return motion
