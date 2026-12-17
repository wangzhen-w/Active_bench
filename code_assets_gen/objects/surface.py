"""Seamless colour, tangent normal and roughness maps at a declared physical repeat length."""

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter


def _png(samples):
    return Image.fromarray(np.rint(np.clip(samples, 0., 1.) * 255).astype("uint8"))


def colour_map(colour, modulation):
    # The authored colour is linear. UsdUVTexture decodes base colour from sRGB.
    linear = np.clip(np.asarray(colour)*(1 + modulation[:, :, None]), 0, 1)
    return _png(np.where(linear <= .0031308, 12.92*linear, 1.055*linear**(1/2.4)-.055))


def surface_maps(pattern, seed):
    """Return linear reflectance variation and two raw maps from a shared height field."""
    rng = np.random.default_rng(seed)
    size = 512

    def noise(sigma):
        values = gaussian_filter(rng.normal(size=(size, size)), sigma, mode="wrap")
        return (values-values.mean()) / values.std()

    fine = noise(.82)
    if pattern == "wood":
        # Wavy annual rings, narrow darker latewood and intermittent pores along the fibre.
        y, x = np.mgrid[:size, :size] * (2*np.pi/size)
        phase = 17*y + 1.3*np.sin(2*x+y) + 2*np.sin(4*y) + .46*noise((12, 60))
        rings = .5 + .5*np.cos(phase)
        latewood = rings**7
        pores = np.maximum(0., noise((.65, 5.5))-1.5)
        height = .39*noise((1., 29.)) - .65*pores - .52*latewood + .2*fine
        tint = (.085*noise((1.4, 36.)) + .077*noise((9, 82.)) + .031*fine
                + .044 - .172*latewood - .18*pores)
    elif pattern == "cork":
        cells = noise(3.)
        voids = np.maximum(0., noise(1.8)-1.6)
        height = .82*fine + .44*cells - .45*np.exp(-(cells/.15)**2) - 1.4*voids
        tint = (.09*noise(1.2) + .065*noise(4.) + .045*noise(8.) + .11*np.sign(cells)
                + .05*fine - .4*voids)
    elif pattern in ("kraft", "felt", "filter"):
        # Interleaved fibres and longer-scale pulp variation. The relief stays shallow on paper.
        fibres = .60*noise((.6, 6.)) + .46*noise((4., .65)) + .42*fine
        height = fibres*(.7 if pattern == "kraft" else 1.45)
        tint = .075*fibres + .042*noise(6.) + (.115 if pattern == "filter" else .029)*noise(24.)
    elif pattern == "ribbon":
        y, x = np.mgrid[:size, :size] * (2*np.pi/size)
        height = .46*np.cos(72*x) + .42*np.cos(90*y) + .20*np.sin(36*x)*np.sin(45*y)
        tint = .11*height + .026*fine
    elif pattern == "glaze":
        speckle = np.clip(1.9*(noise(1.5)-2.24), 0, 1)
        height = .14*fine + .22*noise(8.) - .16*speckle
        tint = .053*noise(22.) + .022*noise(5.) + .014*fine - .52*speckle
    elif pattern == "brushed":
        # Shallow grinding marks. Deep coherent grooves turned into broken mirror
        # streaks in side views of small aluminium parts.
        grain = noise((.68, 16)) + .23*noise((5, 50))
        height = .32*grain
        tint = .021*grain + .009*fine
    elif pattern == "moulded":
        height = .72*fine + .32*noise(11.)
        tint = .017*height + .014*noise(24.)
    elif pattern == "powder":
        # Cured powder coat has a shallow orange peel overlaid by fine grain.
        height = .59*fine + .76*noise(2.4) + .21*noise(6.)
        tint = .019*height + .012*noise(22.)
    else:
        raise ValueError(f"Unknown surface pattern {pattern!r}")

    # Central differences wrap at the cell edges. V increases up the texture.
    dx = np.roll(height, 1, 1) - np.roll(height, -1, 1)
    dy = np.roll(height, -1, 0) - np.roll(height, 1, 0)
    normal = np.stack((dx, dy, np.full_like(dx, 22.)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return tint, _png(.5*normal + .5), _png(.5 + .12*height)
