"""Place virtual cameras on robot mounts or at fixed scene poses."""

import math
from dataclasses import asdict

from env.camera_mounts import camera_mount_names, edit_mounts, mount_frame

from .config import DEFAULT_CAMERA_CONFIG, load_config


def _housing_front_center(housings, frame):
    """Return the housing's front center in the mount's optical frame."""
    from pxr import Gf, Usd, UsdGeom

    purposes = [UsdGeom.Tokens.default_, UsdGeom.Tokens.render]
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), purposes)
    bounds = Gf.Range3d()
    # Align each mesh to the optical frame before combining the bounds.
    for prim in Usd.PrimRange(housings):
        mesh = UsdGeom.Mesh(prim)
        if not mesh or mesh.ComputePurpose() not in purposes:
            continue
        if mesh.ComputeVisibility() == UsdGeom.Tokens.invisible:
            continue
        bounds.UnionWith(cache.ComputeRelativeBound(prim, frame).ComputeAlignedRange())
    if bounds.IsEmpty():
        raise ValueError(f"No visible camera housing at {housings.GetPath()}.")
    center = bounds.GetMidpoint()
    center[2] = bounds.GetMin()[2]  # USD cameras look along local -Z.
    return center


def _set_rtx_pinhole(prim, width, height, fx, fy):
    """Use native perspective for square pixels, OpenCV for independent focal lengths."""
    from pxr import Gf, Sdf

    schema = "OmniLensDistortionOpenCvPinholeAPI"
    prefix = "omni:lensdistortion:"
    # FOVs are rounded to four decimals in the profiles. Even with zero distortion
    # the OpenCV projection can leave a narrow seam through the optical centre.
    if math.isclose(fx, fy, abs_tol=0.001):
        model = prim.GetAttribute(prefix + "model")
        if model and model.HasAuthoredValueOpinion():
            prim.RemoveAppliedSchema(schema)
            # A weaker layer may still specify a lens when remounting an exported camera.
            model.Block()
        return

    prim.AddAppliedSchema(schema)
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


class VirtualCameras:
    """Read the active imaging channels and bind them to USD camera prims."""

    def __init__(self, config=DEFAULT_CAMERA_CONFIG):
        profile = load_config(config)
        if profile.optical_origin not in ("front_center", "rgb_optical_center"):
            raise ValueError("optical_origin must be 'front_center' or 'rgb_optical_center'.")
        self.optical_origin = profile.optical_origin
        self.capture_fps = profile.capture_fps
        self.exposure = asdict(profile.exposure)
        self.models = {}
        self.outputs = {}
        self.fixed_poses = {}
        self._optics = {}
        for name, channel in profile.cameras.items():
            if channel is None or not channel.enabled:
                continue
            if len(channel.resolution) != 2:
                raise ValueError(f"{name}: resolution must be [width, height] in pixels.")
            if channel.outputs not in (("rgb",), ("rgb", "depth"), ("depth", "rgb")):
                raise ValueError(f"{name}: outputs must be [rgb] or [rgb, depth].")
            self.models[name] = channel.type
            self.outputs[name] = ("rgb", "depth") if "depth" in channel.outputs else ("rgb",)
            self._optics[name] = channel
            if channel.pose is not None:
                self.fixed_poses[name] = (channel.pose.position, channel.pose.rotation)

    def _create_fixed_mounts(self, world):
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
        """Bind virtual cameras to the assembled layout or their configured fixed poses."""
        from pxr import Gf, UsdGeom

        world = stage.GetPrimAtPath(root)
        if not world or not world.IsDefined():
            raise ValueError(f"Camera environment root {root} is missing.")
        self._create_fixed_mounts(world)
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
                housings = frame.GetChild("CameraHousings")
                if housings:
                    offset = Gf.Vec3d(0)
                    if self.optical_origin == "front_center":
                        offset = _housing_front_center(housings, frame)
                    translate = UsdGeom.XformOp(prim.GetAttribute("xformOp:translate"))
                    if not translate:
                        translate = camera.AddTranslateOp()
                    translate.Set(offset)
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
        optics = self._optics[name]
        width, height = optics.resolution
        horizontal_fov, vertical_fov = optics.fov
        clip = optics.clipping_range
        horizontal_aperture = optics.horizontal_aperture or camera.GetHorizontalApertureAttr().Get()
        focal = horizontal_aperture / (2 * math.tan(math.radians(horizontal_fov) / 2))
        vertical_aperture = 2 * focal * math.tan(math.radians(vertical_fov) / 2)
        meters_per_unit = UsdGeom.GetStageMetersPerUnit(prim.GetStage())
        camera.GetProjectionAttr().Set(UsdGeom.Tokens.perspective)
        camera.GetHorizontalApertureAttr().Set(horizontal_aperture)
        camera.GetVerticalApertureAttr().Set(vertical_aperture)
        camera.GetFocalLengthAttr().Set(focal)
        camera.GetClippingRangeAttr().Set(Gf.Vec2f(clip[0] / meters_per_unit, clip[1] / meters_per_unit))
        prim.CreateAttribute("activeBench:resolution", Sdf.ValueTypeNames.Int2).Set(Gf.Vec2i(width, height))
        _set_rtx_pinhole(prim, width, height, width * focal / horizontal_aperture,
                         height * focal / vertical_aperture)

    def create_sensor(self, name, root="/World", *, frequency_hz=None):
        """Create the configured sensor; call initialize() before reading its RGB/depth data."""
        import omni.usd
        from pxr import Usd

        from .sensor import RGBCamera, RGBDCamera

        stage = omni.usd.get_context().get_stage()
        camera = self.get_camera(stage, name, root)
        Sensor = RGBDCamera if "depth" in self.outputs[name] else RGBCamera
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
