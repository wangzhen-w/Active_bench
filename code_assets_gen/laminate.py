"""Rebuild the two worktop laminates. Each 1.55 m UV tile spans a rectangular work surface."""

import numpy as np

from code_assets_gen.finishes.export import export
from code_assets_gen.finishes.maps import Maps, gradients, noise, scratches


def laminate(name, pigment, seed):
    """Paper flakes under a lightly embossed finish with faint handling marks in the top coat."""
    rng = np.random.default_rng(seed)
    size = 2048
    fine = noise(rng, size, .56)
    fibres = noise(rng, size, 1.48)
    drifts = noise(rng, size, 14.)
    chips = np.maximum(0., fibres-1.9)*.14 - np.maximum(0., -fibres-1.67)*.19
    tint = 1. + .016*fine + .015*fibres + .009*drifts + chips
    base = tint[:, :, None] * np.array(pigment, "float32") / 255.
    cuts = scratches(rng, size, 136, 118)
    height = .034*noise(rng, size, .68) + .011*fibres - .078*cuts
    rough = .493 + .042*fine + .018*drifts + .07*chips + .114*cuts
    maps = Maps(base, rough.clip(.28, .76), gradients(height))
    export(name, maps, "Decorative laminate with a sealed flecked paper layer. See code_assets_gen/laminate.py.")


if __name__ == "__main__":
    laminate("linen_laminate", (194, 189, 177), 180)
    laminate("basalt_laminate", (101, 106, 107), 912)
