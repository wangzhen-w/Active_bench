"""Source reflectance, surface slopes and deterministic wear for the asset builders."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
import yaml

from env.paths import ASSETS


SCANS = yaml.safe_load(Path(__file__).with_name("scans.yaml").read_text(encoding="utf-8"))["scans"]


def standardized(field):
    return (field - field.mean()) / field.std()


def noise(rng, size, sigma):
    samples = rng.standard_normal((size, size), dtype=np.float32)
    return standardized(gaussian_filter(samples, sigma, mode="wrap"))


def gradients(height):
    """Normal slopes in the OpenGL tangent frame. Height is expressed in texels."""
    du = np.roll(height, 1, 1) - np.roll(height, -1, 1)
    dv = np.roll(height, -1, 0) - np.roll(height, 1, 0)
    return .5 * np.stack((du, dv), axis=2)


def scratches(rng, size, clusters, span, width=1):
    """Runs of broken parallel scores from sliding tools across a finish. Distances in texels."""
    mask = np.zeros((size, size), "uint8")
    for _ in range(clusters):
        centre = rng.uniform(0, size, 2)
        length = span * rng.uniform(.15, 1.)
        angle = rng.uniform(0, np.pi)
        direction = np.array([np.cos(angle), np.sin(angle)])
        cross = np.array([-direction[1], direction[0]])
        for _ in range(rng.integers(1, 6)):
            start = centre + cross * rng.normal(0, 3 * width)
            start += length * rng.uniform(-.25, .25) * direction
            end = start + length * rng.uniform(.26, 1.) * direction + cross * rng.normal(0, 2.)
            strength = int(rng.integers(44, 256))
            # Wrap at a tile edge so the same field can cover long rails and room walls.
            low = np.floor((np.minimum(start, end) - width) / size).astype(int)
            high = np.floor((np.maximum(start, end) + width) / size).astype(int)
            for u in range(low[0], high[0]+1):
                for v in range(low[1], high[1]+1):
                    offset = np.array([u, v]) * size
                    a, b = np.rint([start-offset, end-offset]).astype(int)
                    cv2.line(mask, a, b, strength, width, cv2.LINE_AA)
    return mask.astype("float32") / 255


@dataclass
class Maps:
    """Colour in sRGB, perceptual roughness, and XY/Z ratios of the tangent-space normal."""

    colour: np.ndarray
    roughness: np.ndarray
    slopes: np.ndarray

    def normal(self):
        xyz = np.dstack((self.slopes, np.ones_like(self.roughness)))
        return xyz / np.linalg.norm(xyz, axis=2, keepdims=True)

    def save(self, folder):
        data = {"basecolor": self.colour, "roughness": self.roughness,
                "normal_gl": .5 + .5*self.normal()}
        for name, values in data.items():
            if values.shape[:2] != self.roughness.shape or not np.isfinite(values).all():
                raise ValueError(f"Inconsistent {name} in {folder}")
            pixels = np.rint(np.clip(values, 0., 1.) * 255).astype("uint8")
            Image.fromarray(pixels).save(folder / (name + ".png"), compress_level=3)


def scan(name, size, *, quarter_turn=False):
    """Read one registered CC0 set. Rotate both texel positions and normal directions."""
    def channel(key):
        file = SCANS[name]["files"][key]
        path = ASSETS / "material" / "scans" / Path(file["url"]).name
        if sha256(path.read_bytes()).hexdigest() != file["sha256"]:
            raise ValueError(f"Expected original Poly Haven {name} map at {path}")
        with Image.open(path) as image:
            mode = "L" if key == "Rough" else "RGB"
            values = np.asarray(image.convert(mode).resize((size, size), Image.Resampling.LANCZOS),
                                dtype="float32") / 255.
        return np.rot90(values) if quarter_turn else values

    xyz = 2 * channel("nor_gl") - 1
    slopes = xyz[:, :, :2] / np.maximum(xyz[:, :, 2:3], .25)
    if quarter_turn:
        slopes = np.stack((-slopes[:, :, 1], slopes[:, :, 0]), axis=2)
    return Maps(channel("Diffuse"), channel("Rough"), slopes)
