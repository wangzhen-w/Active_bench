"""Isaac Sim RGB and RGBD sensors with the same calibrated pinhole projection."""

import math

from isaacsim.sensors.camera import Camera


class _PinholeCamera(Camera):
    output_annotators: tuple[str, ...]

    def detach_output_annotators(self):
        """Release configured outputs before shared render products are destroyed."""
        for name in self.output_annotators:
            if name in self.get_current_frame():
                self.detach_annotator(name)

    def _maintain_square_pixel_aperture(self, mode="horizontal"):
        # Hardware modes have independently specified fx and fy.
        if self.get_lens_distortion_model() != "opencvPinhole":
            super()._maintain_square_pixel_aperture(mode)

    def get_vertical_fov(self) -> float:
        """Return the rendered vertical field of view in radians."""
        return 2 * math.atan(self.get_vertical_aperture() / (2 * self.get_focal_length()))

    def get_intrinsics_matrix(self, device=None, backend_utils_cls=None):
        # Isaac 5.1's base implementation only accepts the plain pinhole lens.
        if self.get_lens_distortion_model() != "opencvPinhole":
            return super().get_intrinsics_matrix(device=device, backend_utils_cls=backend_utils_cls)
        cx, cy, fx, fy, _ = self.get_opencv_pinhole_properties()
        nominal_width, nominal_height = self.prim.GetAttribute("omni:lensdistortion:opencvPinhole:imageSize").Get()
        width, height = self.get_resolution()
        sx, sy = width / nominal_width, height / nominal_height
        backend = self._backend_utils if backend_utils_cls is None else backend_utils_cls
        return backend.create_tensor_from_list(
            [[fx * sx, 0, cx * sx], [0, fy * sy, cy * sy], [0, 0, 1]], dtype="float32",
            device=self._device if device is None else device,
        )


class RGBCamera(_PinholeCamera):
    output_annotators = ("rgb",)


class RGBDCamera(_PinholeCamera):
    output_annotators = ("rgb", "distance_to_image_plane")

    def initialize(self, physics_sim_view=None, attach_rgb_annotator=True):
        super().initialize(physics_sim_view=physics_sim_view, attach_rgb_annotator=attach_rgb_annotator)
        if "distance_to_image_plane" not in self.get_current_frame():
            self.add_distance_to_image_plane_to_frame()
