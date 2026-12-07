"""Load camera profiles and bind RGB or RGBD sensors to a layout's optical frames."""

import math
from pathlib import Path
from typing import NamedTuple

import yaml

from env.mounts import CAMERA_ASSETS, camera_mount_names, edit_mounts, mount_frame

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CAMERA_CONFIG = ROOT / "env_cfg" / "camera" / "default.yaml"
DEFAULT_CAMERA_MODELS = DEFAULT_CAMERA_CONFIG.with_name("camera_parameters.yaml")
_USE_MODEL = object()


class CameraOptics(NamedTuple):
    resolution: tuple[int, int] | None
    horizontal_fov: float | None
    vertical_fov: float | None
    clipping_range: tuple[float, float] | None
    horizontal_aperture: float | None


def _rename_saved_fields(settings, aliases):
    for old, new in aliases:
        if old in settings:
            value = settings.pop(old)
            if value == "model_default":
                value = None
            if settings.setdefault(new, value) != value:
                raise ValueError(f"Conflicting {old} and {new} settings.")


def _unpack_fov(settings, name):
    if "fov" in settings:
        angles = settings.pop("fov")
        if not isinstance(angles, list) or len(angles) != 2 or None in angles:
            raise ValueError(f"{name}.fov must be [horizontal, vertical] in degrees.")
        for field, angle in zip(("horizontal_fov", "vertical_fov"), angles):
            if settings.setdefault(field, angle) != angle:
                raise ValueError(f"{name}: conflicting fov and {field}.")


def _read_profile(path):
    path = Path(path)
    with path.open() as stream:
        profile = yaml.safe_load(stream)
    if not isinstance(profile, dict):
        raise ValueError(f"Expected a camera profile mapping in {path}.")
    if "cameras" not in profile and all(channel is None or isinstance(channel, dict) and "enabled" in channel
                                        for channel in profile.values()):
        profile = {"cameras": profile}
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
    _rename_saved_fields(exposure, (("auto", "auto_exposure"), ("auto_exposure_enabled", "auto_exposure")))
    for name, channel in channels.items():
        if channel is None:
            channels[name] = {"enabled": False}
            continue
        # An explicit null clears a channel override, including one from the base profile.
        if "resolution" in channel and channel["resolution"] is None:
            channel["resolution"] = _USE_MODEL
        _rename_saved_fields(channel, (("resolution_px", "resolution"), ("horizontal_fov_deg", "horizontal_fov")))
        if "fov" in channel and channel["fov"] is None:
            del channel["fov"]
            channel.setdefault("horizontal_fov", _USE_MODEL)
            channel.setdefault("vertical_fov", _USE_MODEL)
        _unpack_fov(channel, name)
    return profile


def _load_profile(path):
    defaults = _read_profile(DEFAULT_CAMERA_CONFIG)
    if Path(path).resolve() == DEFAULT_CAMERA_CONFIG:
        return defaults, "model_templates" not in defaults
    profile = _read_profile(path)
    for name, channel in profile.get("cameras", {}).items():
        base = defaults["cameras"].get(name, {})
        if "type" in channel and channel["type"] != base.get("type"):
            base = {key: value for key, value in base.items() if key not in CameraOptics._fields}
        profile["cameras"][name] = {**base, **channel}
    merged = {**defaults, **profile, "exposure": {**defaults["exposure"], **profile.get("exposure", {})}}
    return merged, "model_templates" not in profile


def _parse_optics(name, settings):
    size = settings.get("resolution")
    if size is not None and not (
        isinstance(size, list) and len(size) == 2 and all(type(v) is int and v > 0 for v in size)
    ):
        raise ValueError(f"{name}.resolution must be [width, height] in positive integer pixels.")
    for field in ("horizontal_fov", "vertical_fov"):
        fov = settings.get(field)
        if fov is not None and (type(fov) not in (int, float) or not 0 < fov < 180):
            raise ValueError(f"{name}.{field} must be strictly between 0 and 180 degrees.")
    clip = settings.get("clipping_range")
    if clip is not None and not (
        isinstance(clip, list) and len(clip) == 2
        and all(type(v) in (int, float) and math.isfinite(v) for v in clip)
        and 0 < clip[0] < clip[1]
    ):
        raise ValueError(f"{name}.clipping_range must be [near, far] in meters with 0 < near < far.")
    aperture = settings.get("horizontal_aperture")
    if aperture is not None and (type(aperture) not in (int, float) or not math.isfinite(aperture) or aperture <= 0):
        raise ValueError(f"{name}.horizontal_aperture must be a positive USD filmback width.")
    return CameraOptics(tuple(size) if size is not None else None, settings.get("horizontal_fov"),
                        settings.get("vertical_fov"), tuple(clip) if clip is not None else None, aperture)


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
    templates = {}
    for name, model in models.items():
        if not _is_model_name(name) or not isinstance(model, dict):
            raise ValueError(f"{path}: expected camera model {name!r} to name a mapping of optics.")
        settings = model.copy()
        if set(settings) - {"clipping_range", "horizontal_aperture"} == {"resolution", "fov"}:
            _unpack_fov(settings, f"{path}: {name}")
        elif set(settings) != {"resolution", "horizontal_fov", "clipping_range"}:
            raise ValueError(f"{path}: {name} requires resolution and fov, or the legacy fields "
                             "resolution, horizontal_fov and clipping_range.")
        if None in settings.values():
            raise ValueError(f"{path}: missing optics for {name!r}.")
        # Older two-field model files used these renderer limits.
        settings.setdefault("clipping_range", [0.005, 10.0])
        _parse_optics(f"{path}: {name}", settings)
        templates[name] = settings
    return templates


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
        profile, allow_legacy_assets = _load_profile(config)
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
        template_path = profile.get("model_templates", DEFAULT_CAMERA_MODELS)
        if not template_path.exists() and template_path.resolve() in (
            DEFAULT_CAMERA_MODELS.with_name("template.yaml"),
            DEFAULT_CAMERA_MODELS.with_name("models.yaml"),
        ):
            template_path = DEFAULT_CAMERA_MODELS
        templates = _read_templates(template_path)
        self.cameras = {}
        self.models = {}
        self.outputs = {}
        self.fixed_poses = {}
        self.brackets = set()
        self._optics = {}
        self._layout_defaults = {}
        for name, channel in profile["cameras"].items():
            channel = {key: value for key, value in channel.items() if value is not _USE_MODEL}
            if not isinstance(channel.get("enabled", True), bool):
                raise ValueError(f"{name}: enabled must be true or false.")
            model = channel.get("type")
            if not channel.get("enabled", True) or ("type" in channel and model is None):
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
            asset = None
            if model not in templates:
                # Older user profiles could name an external custom sensor without a YAML model.
                if allow_legacy_assets:
                    paths = (CAMERA_ASSETS / model / "optics.usda", CAMERA_ASSETS / f"{model}.usda")
                    asset = next((path.resolve() for path in paths if path.is_file()), None)
                if asset is None:
                    raise ValueError(f"{name}: unknown camera model {model!r}. Add it to {template_path}.")
            settings = templates.get(model, {})
            # Saved profiles used model_default to retain values authored by a layout.
            inherit = {key for key in CameraOptics._fields if key in channel and channel[key] is None}
            if "horizontal_fov" in inherit and "vertical_fov" not in channel:
                inherit.add("vertical_fov")
            self._layout_defaults[name] = inherit
            overrides = {key: channel[key] for key in CameraOptics._fields
                         if key in channel and (channel[key] is not None or asset is not None)}
            optics = _parse_optics(name, {**settings, **overrides})
            # Legacy horizontal-only lens overrides used square pixels.
            if "vertical_fov" not in overrides and optics.horizontal_fov != settings.get("horizontal_fov"):
                optics = optics._replace(vertical_fov=None)
            self.cameras[name] = asset
            self.models[name] = model
            self.outputs[name] = outputs
            self._optics[name] = optics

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
        from pxr import Sdf, UsdGeom

        world = stage.GetPrimAtPath(root)
        if not world or not world.IsDefined():
            raise ValueError(f"Camera environment root {root} is missing.")
        with edit_mounts(world, "cameraOptics") as edited:
            for name in camera_mount_names(world):
                frame = mount_frame(world, name)
                if not frame:
                    continue
                if name not in self.cameras:
                    # Flattened exports may already contain a sensor at this mount.
                    previous = frame.GetChild(name)
                    if previous and previous.IsA(UsdGeom.Camera):
                        previous.SetActive(False)
                    continue
                camera = UsdGeom.Camera.Define(stage, frame.GetPath().AppendChild(name))
                prim = camera.GetPrim()
                asset = self.cameras[name]
                prim.GetReferences().SetReferences([Sdf.Reference(str(asset))] if asset else [])
                # Pair brackets supply the complete sensor pose, including the lens centre.
                # Older flattened scenes may still contain a separate RGB offset.
                offset = (None if frame.HasAttribute("activeBench:robotModel") else
                          frame.GetAttribute(f"activeBench:rgbOffset:{self.models[name]}").Get())
                shift = prim.GetAttribute("xformOp:translate:rgbCenter")
                if shift:
                    shift.Set(offset if offset is not None else (0, 0, 0))
                elif offset is not None:
                    camera.AddTranslateOp(opSuffix="rgbCenter").Set(offset)
                self.apply_image_settings(camera)
                edited.append(prim)

    def get_camera(self, stage, name, root="/World"):
        from pxr import Usd, UsdGeom

        if name not in self.cameras:
            raise ValueError(f"Camera {name!r} is disabled or absent from the camera profile.")
        world = stage.GetPrimAtPath(root)
        if not world or not world.IsDefined():
            raise ValueError(f"Camera environment root {root} is missing.")
        frame = mount_frame(world, name)
        if frame:
            camera = UsdGeom.Camera(frame.GetChild(name))
            if camera and camera.GetPrim().IsActive() and camera.GetPrim().IsDefined():
                return camera
        elif not world.HasRelationship(f"activeBench:cameraMount:{name}"):
            # Previously exported stages contain named Camera prims without mount relationships.
            matches = [p for p in Usd.PrimRange(world) if p.IsA(UsdGeom.Camera) and p.GetName() == name]
            if len(matches) == 1:
                return UsdGeom.Camera(matches[0])
            if len(matches) > 1:
                raise ValueError(f"Several cameras are named {name!r}. Specify its mount in the layout.")
        raise ValueError(f"{name} is unavailable. Supply an optical frame for activeBench:cameraMount:{name} "
                         f"under {root} and mount the cameras.")

    def resolution(self, camera):
        from pxr import Usd

        prim = camera.GetPrim()
        size = prim.GetAttribute("activeBench:resolution").Get()
        if size is None:
            name = prim.GetName()
            size = self._optics[name].resolution
            if size is None and self.cameras[name] is not None:
                # Older flattened exports can inherit resolution from their original USD model.
                model = Usd.Stage.Open(str(self.cameras[name]))
                size = model.GetDefaultPrim().GetAttribute("activeBench:resolution").Get()
        if not size or len(size) != 2 or min(size) <= 0:
            raise ValueError(f"Invalid RGB resolution for {prim.GetPath()}: {size}.")
        return tuple(size)

    def apply_image_settings(self, camera):
        """Apply the selected model and any channel overrides to the caller's USD edit layer."""
        from pxr import Gf, Sdf, UsdGeom

        prim = camera.GetPrim()
        name = prim.GetName()
        size, horizontal_fov, vertical_fov, clip, aperture = self._optics[name]
        inherit = self._layout_defaults[name]
        base_size = prim.GetAttribute("activeBench:resolution").Get()
        if "resolution" in inherit and base_size:
            size = None
        if "horizontal_fov" in inherit and camera.GetFocalLengthAttr().HasAuthoredValueOpinion():
            horizontal_fov = None
        if "vertical_fov" in inherit and camera.GetVerticalApertureAttr().HasAuthoredValueOpinion():
            vertical_fov = None
        if "clipping_range" in inherit and camera.GetClippingRangeAttr().HasAuthoredValueOpinion():
            clip = None
        if self.cameras[name] is None:
            camera.GetProjectionAttr().Set(UsdGeom.Tokens.perspective)
        if aperture is not None:
            camera.GetHorizontalApertureAttr().Set(aperture)
        if clip is not None:
            meters_per_unit = UsdGeom.GetStageMetersPerUnit(prim.GetStage())
            camera.GetClippingRangeAttr().Set(Gf.Vec2f(clip[0] / meters_per_unit, clip[1] / meters_per_unit))
        if size is None and horizontal_fov is None and vertical_fov is None:
            return
        width, height = size or self.resolution(camera)
        horizontal_aperture = aperture or camera.GetHorizontalApertureAttr().Get()
        focal = camera.GetFocalLengthAttr().Get()
        vertical_aperture = camera.GetVerticalApertureAttr().Get()
        if horizontal_fov is not None:
            if self.cameras[name] is not None and camera.GetProjectionAttr().Get() != UsdGeom.Tokens.perspective:
                raise ValueError(f"{prim.GetPath()}: horizontal_fov requires a perspective camera.")
            focal = horizontal_aperture / (2 * math.tan(math.radians(horizontal_fov) / 2))
            camera.GetFocalLengthAttr().Set(focal)
        if size is not None:
            prim.CreateAttribute("activeBench:resolution", Sdf.ValueTypeNames.Int2).Set(Gf.Vec2i(width, height))
        if vertical_fov is not None:
            vertical_aperture = 2 * focal * math.tan(math.radians(vertical_fov) / 2)
            camera.GetVerticalApertureAttr().Set(vertical_aperture)
        elif horizontal_fov is not None or not base_size or width * base_size[1] != height * base_size[0]:
            vertical_aperture = horizontal_aperture * height / width
            camera.GetVerticalApertureAttr().Set(vertical_aperture)
        if vertical_fov is not None or prim.GetAttribute("omni:lensdistortion:model").Get() == "opencvPinhole":
            # RTX's default perspective lens fits one axis. The OpenCV lens accepts independent fx and fy.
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
