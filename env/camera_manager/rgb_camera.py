"""Native Isaac RGB sensor for the benchmark's pinhole cameras."""

import math

from isaacsim.sensors.camera import Camera


class RGBCamera(Camera):
    output_annotators = ("rgb",)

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
