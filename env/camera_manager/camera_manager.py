"""Load camera profiles and bind RGB or RGBD sensors to a layout's optical frames."""

import math
from pathlib import Path
from typing import NamedTuple

import yaml

from env.robot_manager.camera_assembly import camera_mount_names, edit_mounts, mount_frame

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CAMERA_CONFIG = ROOT / "env_cfg" / "camera" / "default.yaml"
OPTICS_FIELDS = {"resolution", "fov", "clipping_range", "horizontal_aperture"}


class CameraOptics(NamedTuple):
    resolution: tuple[int, int]
    horizontal_fov: float
    vertical_fov: float
    clipping_range: tuple[float, float]
    horizontal_aperture: float | None


def _read_profile(path):
    path = Path(path)
    with path.open() as stream:
        profile = yaml.safe_load(stream)
    if not isinstance(profile, dict):
        raise ValueError(f"Expected a camera profile mapping in {path}.")
    if unknown := profile.keys() - {"model_templates", "capture_fps", "exposure", "cameras"}:
        raise ValueError(f"{path}: unknown camera profile fields {sorted(unknown)}.")
    if "model_templates" in profile:
        filename = profile["model_templates"]
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError(f"{path}: model_templates must name a YAML file.")
        profile["model_templates"] = path.parent / filename
    channels = profile.get("cameras", {})
    if not isinstance(channels, dict) or not all(channel is None or isinstance(channel, dict) for channel in channels.values()):
        raise ValueError("cameras must map each camera name to its settings.")
    exposure = profile.get("exposure", {})
    if not isinstance(exposure, dict):
        raise ValueError("exposure must contain the shared RGB exposure settings.")
    if unknown := exposure.keys() - {"auto_exposure", "iso", "f_number", "shutter_seconds"}:
        raise ValueError(f"{path}: unknown exposure fields {sorted(unknown)}.")
    for name, channel in channels.items():
        if channel is None:
            channels[name] = {"enabled": False}
            continue
        if unknown := channel.keys() - (OPTICS_FIELDS | {"enabled", "type", "outputs", "pose", "bracket"}):
            raise ValueError(f"{path}: {name} has unknown camera fields {sorted(unknown)}.")
    return profile


def _load_profile(path):
    defaults = _read_profile(DEFAULT_CAMERA_CONFIG)
    if Path(path).resolve() == DEFAULT_CAMERA_CONFIG:
        return defaults
    profile = _read_profile(path)
    for name, channel in profile.get("cameras", {}).items():
        base = defaults["cameras"].get(name, {})
        if "type" in channel and channel["type"] != base.get("type"):
            base = {key: value for key, value in base.items() if key not in OPTICS_FIELDS}
        profile["cameras"][name] = {**base, **channel}
    merged = {**defaults, **profile, "exposure": {**defaults["exposure"], **profile.get("exposure", {})}}
    return merged


def _parse_optics(name, settings):
    size = settings["resolution"]
    if not (
        isinstance(size, list) and len(size) == 2 and all(type(v) is int and v > 0 for v in size)
    ):
        raise ValueError(f"{name}.resolution must be [width, height] in positive integer pixels.")
    fov = settings["fov"]
    if not (isinstance(fov, list) and len(fov) == 2
            and all(type(v) in (int, float) and 0 < v < 180 for v in fov)):
        raise ValueError(f"{name}.fov must be [horizontal, vertical], each strictly between 0 and 180 degrees.")
    clip = settings["clipping_range"]
    if not (
        isinstance(clip, list) and len(clip) == 2
        and all(type(v) in (int, float) and math.isfinite(v) for v in clip)
        and 0 < clip[0] < clip[1]
    ):
        raise ValueError(f"{name}.clipping_range must be [near, far] in meters with 0 < near < far.")
    aperture = settings.get("horizontal_aperture")
    if aperture is not None and (type(aperture) not in (int, float) or not math.isfinite(aperture) or aperture <= 0):
        raise ValueError(f"{name}.horizontal_aperture must be a positive USD filmback width.")
    return CameraOptics(tuple(size), *fov, tuple(clip), aperture)


def _parse_outputs(name, outputs):
    if (not isinstance(outputs, list) or not all(isinstance(value, str) for value in outputs)
            or len(outputs) != len(set(outputs)) or set(outputs) not in ({"rgb"}, {"rgb", "depth"})):
        raise ValueError(f"{name}.outputs must be [rgb] or [rgb, depth].")
    return tuple(value for value in ("rgb", "depth") if value in outputs)


def _parse_pose(name, pose):
    if pose is None:
        return None
    if not isinstance(pose, dict) or "position" not in pose or set(pose) - {"position", "rotation"}:
        raise ValueError(f"{name}.pose must contain position and optional rotation.")
    values = []
    for field, value in (("position", pose["position"]), ("rotation", pose.get("rotation", [0, 0, 0]))):
        if (not isinstance(value, list) or len(value) != 3
                or not all(type(v) in (int, float) and math.isfinite(v) for v in value)):
            raise ValueError(f"{name}.pose.{field} must contain three finite numbers.")
        values.append(tuple(value))
    return tuple(values)


def _is_model_name(value):
    return isinstance(value, str) and value not in ("", ".", "..") and Path(value).name == value


def _read_templates(path):
    with path.open() as stream:
        models = yaml.safe_load(stream)
    if not isinstance(models, dict):
        raise ValueError(f"{path}: expected a mapping of camera model names to optics.")
    for name, model in models.items():
        if not _is_model_name(name) or not isinstance(model, dict):
            raise ValueError(f"{path}: expected camera model {name!r} to name a mapping of optics.")
        if not {"resolution", "fov", "clipping_range"} <= model.keys() or model.keys() - OPTICS_FIELDS:
            raise ValueError(f"{path}: {name} requires resolution, fov and clipping_range; "
                             "horizontal_aperture is optional.")
        _parse_optics(f"{path}: {name}", model)
    return models


def _set_rtx_pinhole(prim, width, height, fx, fy):
    """Write the Isaac 5.1 OpenCV lens schema, including on offline OpenUSD stages."""
    from pxr import Gf, Sdf

    prim.AddAppliedSchema("OmniLensDistortionOpenCvPinholeAPI")
    prefix = "omni:lensdistortion:"
    prim.CreateAttribute(prefix + "model", Sdf.ValueTypeNames.Token, custom=False).Set("opencvPinhole")
    prefix += "opencvPinhole:"
    prim.CreateAttribute(prefix + "imageSize", Sdf.ValueTypeNames.Int2, custom=False).Set(Gf.Vec2i(width, height))
    values = {"fx": fx, "fy": fy, "cx": width / 2, "cy": height / 2}
    for key, value in values.items():
        prim.CreateAttribute(prefix + key, Sdf.ValueTypeNames.Float, custom=False).Set(value)
    # A flattened input scene may already have distortion coefficients from another lens.
    for key in ("k1", "k2", "k3", "k4", "k5", "k6", "p1", "p2", "s1", "s2", "s3", "s4"):
        attr = prim.GetAttribute(prefix + key)
        if attr and attr.HasAuthoredValueOpinion():
            attr.Set(0.0)


class CameraManager:
    def __init__(self, config=DEFAULT_CAMERA_CONFIG):
        profile = _load_profile(config)
        self.capture_fps = profile["capture_fps"]
        if type(self.capture_fps) is not int or self.capture_fps < 1:
            raise ValueError("capture_fps must be a positive integer.")
        self.exposure = profile["exposure"]
        if not isinstance(self.exposure["auto_exposure"], bool):
            raise ValueError("exposure.auto_exposure must be true or false.")
        for field in ("iso", "f_number", "shutter_seconds"):
            value = self.exposure[field]
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"exposure.{field} must be a positive finite number.")
        template_path = profile["model_templates"]
        templates = _read_templates(template_path)
        self.models = {}
        self.outputs = {}
        self.fixed_poses = {}
        self.brackets = set()
        self._optics = {}
        for name, channel in profile["cameras"].items():
            if not isinstance(channel.get("enabled", True), bool):
                raise ValueError(f"{name}: enabled must be true or false.")
            model = channel.get("type")
            if not channel.get("enabled", True):
                continue
            if not _is_model_name(model):
                raise ValueError(f"{name}: expected a camera model name, got {model!r}.")
            outputs = _parse_outputs(name, channel.get("outputs", ["rgb"]))
            pose = _parse_pose(name, channel.get("pose"))
            if pose is not None:
                self.fixed_poses[name] = pose
            bracket = channel.get("bracket", True)
            if not isinstance(bracket, bool):
                raise ValueError(f"{name}: bracket must be true or false.")
            if bracket:
                self.brackets.add(name)
            if model not in templates:
                raise ValueError(f"{name}: unknown camera model {model!r}. Add it to {template_path}.")
            # Null selects the model's value, overriding any inherited channel setting.
            overrides = {key: value for key, value in channel.items() if key in OPTICS_FIELDS and value is not None}
            self.models[name] = model
            self.outputs[name] = outputs
            self._optics[name] = _parse_optics(name, {**templates[model], **overrides})

    def create_fixed_mounts(self, world):
        """Create configured fixed frames where no robot or layout mount is supplied."""
        from pxr import Sdf, UsdGeom

        stage = world.GetStage()
        with edit_mounts(world, "fixedCameraMounts") as edited:
            for name, (position, rotation) in self.fixed_poses.items():
                if not Sdf.Path.IsValidIdentifier(name):
                    raise ValueError(f"Invalid fixed camera name {name!r}.")
                existing = mount_frame(world, name)
                if existing and not existing.GetAttribute("activeBench:fixedCameraFrame").Get():
                    continue
                path = (existing.GetPath() if existing else
                        world.GetPath().AppendPath("CameraMounts/" + name))
                frame = UsdGeom.Xform.Define(stage, path)
                prim = frame.GetPrim()
                translate = UsdGeom.XformOp(prim.GetAttribute("xformOp:translate:placement"))
                rotate = UsdGeom.XformOp(prim.GetAttribute("xformOp:rotateXYZ:placement"))
                if not translate:
                    translate = frame.AddTranslateOp(opSuffix="placement")
                if not rotate:
                    rotate = frame.AddRotateXYZOp(opSuffix="placement")
                translate.Set(position)
                rotate.Set(rotation)
                frame.SetXformOpOrder([translate, rotate])
                prim.CreateAttribute("activeBench:fixedCameraFrame", Sdf.ValueTypeNames.Bool).Set(True)
                world.CreateRelationship(f"activeBench:cameraMount:{name}").SetTargets([path])
                edited.append(prim)

    def mount(self, stage, root="/World"):
        """Create enabled sensors at optical frames supplied by the assembled layout."""
        from pxr import UsdGeom

        world = stage.GetPrimAtPath(root)
        if not world or not world.IsDefined():
            raise ValueError(f"Camera environment root {root} is missing.")
        with edit_mounts(world, "cameraOptics") as edited:
            for name in camera_mount_names(world):
                frame = mount_frame(world, name)
                if not frame:
                    continue
                if name not in self.models:
                    # Flattened exports may already contain a sensor at this mount.
                    previous = frame.GetChild(name)
                    if previous and previous.IsA(UsdGeom.Camera):
                        previous.SetActive(False)
                    continue
                camera = UsdGeom.Camera.Define(stage, frame.GetPath().AppendChild(name))
                prim = camera.GetPrim()
                self.apply_image_settings(camera)
                edited.append(prim)

    def get_camera(self, stage, name, root="/World"):
        from pxr import UsdGeom

        if name not in self.models:
            raise ValueError(f"Camera {name!r} is disabled or absent from the camera profile.")
        world = stage.GetPrimAtPath(root)
        if not world or not world.IsDefined():
            raise ValueError(f"Camera environment root {root} is missing.")
        frame = mount_frame(world, name)
        if frame:
            camera = UsdGeom.Camera(frame.GetChild(name))
            if camera and camera.GetPrim().IsActive() and camera.GetPrim().IsDefined():
                return camera
        raise ValueError(f"{name} is unavailable. Supply an optical frame for activeBench:cameraMount:{name} "
                         f"under {root} and mount the cameras.")

    def resolution(self, camera):
        prim = camera.GetPrim()
        size = prim.GetAttribute("activeBench:resolution").Get()
        if not size or len(size) != 2 or min(size) <= 0:
            raise ValueError(f"Invalid RGB resolution for {prim.GetPath()}: {size}.")
        return tuple(size)

    def apply_image_settings(self, camera):
        """Apply the selected model and any channel overrides to the caller's USD edit layer."""
        from pxr import Gf, Sdf, UsdGeom

        prim = camera.GetPrim()
        name = prim.GetName()
        size, horizontal_fov, vertical_fov, clip, aperture = self._optics[name]
        width, height = size
        horizontal_aperture = aperture or camera.GetHorizontalApertureAttr().Get()
        focal = horizontal_aperture / (2 * math.tan(math.radians(horizontal_fov) / 2))
        vertical_aperture = 2 * focal * math.tan(math.radians(vertical_fov) / 2)
        meters_per_unit = UsdGeom.GetStageMetersPerUnit(prim.GetStage())
        camera.GetProjectionAttr().Set(UsdGeom.Tokens.perspective)
        camera.GetHorizontalApertureAttr().Set(horizontal_aperture)
        camera.GetVerticalApertureAttr().Set(vertical_aperture)
        camera.GetFocalLengthAttr().Set(focal)
        camera.GetClippingRangeAttr().Set(Gf.Vec2f(clip[0] / meters_per_unit, clip[1] / meters_per_unit))
        prim.CreateAttribute("activeBench:resolution", Sdf.ValueTypeNames.Int2).Set(Gf.Vec2i(width, height))
        # The OpenCV lens accepts the independent horizontal and vertical FOVs.
        _set_rtx_pinhole(prim, width, height, width * focal / horizontal_aperture,
                         height * focal / vertical_aperture)

    def create_sensor(self, name, root="/World", *, frequency_hz=None):
        """Create the configured sensor; call initialize() before reading its RGB/depth data."""
        import omni.usd
        from pxr import Usd

        stage = omni.usd.get_context().get_stage()
        camera = self.get_camera(stage, name, root)
        if "depth" in self.outputs[name]:
            from .rgbd_camera import RGBDCamera as Sensor
        else:
            from .rgb_camera import RGBCamera as Sensor
        pose = camera.GetLocalTransformation()
        rotation = pose.ExtractRotationQuat().GetNormalized()
        # Keep Isaac's pose and image settings in the live session.
        with Usd.EditContext(stage, stage.GetSessionLayer()):
            self.apply_image_settings(camera)
            sensor = Sensor(str(camera.GetPath()), name=name, resolution=self.resolution(camera),
                            frequency=self.capture_fps if frequency_hz is None else frequency_hz)
            sensor.set_local_pose(translation=tuple(pose.ExtractTranslation()),
                                  orientation=(rotation.GetReal(), *rotation.GetImaginary()), camera_axes="usd")
            return sensor

    @staticmethod
    def close_sensors(sensors):
        """Release RGB and depth capture resources after stopping the simulation."""
        sensors = tuple(sensors)
        # Sensors share a SyntheticData graph. Detach every output before destroying any product.
        for sensor in sensors:
            sensor.detach_output_annotators()
        for sensor in sensors:
            sensor.destroy()
