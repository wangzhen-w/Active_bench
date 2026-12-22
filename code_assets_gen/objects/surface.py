"""Finishes on cut stock. Scans and their attribution live with the room materials."""

from functools import lru_cache
import numpy as np
from PIL import Image

from code_assets_gen.finishes.maps import gradients, noise, scan, scratches, standardized


def _png(samples):
    return Image.fromarray(np.rint(np.clip(samples, 0., 1.) * 255).astype("uint8"))


def colour_map(colour, modulation):
    # The authored colour is linear. UsdUVTexture decodes base colour from sRGB.
    linear = np.clip(np.asarray(colour)*(1 + modulation[:, :, None]), 0, 1)
    return _png(np.where(linear <= .0031308, 12.92*linear, 1.055*linear**(1/2.4)-.055))


@lru_cache(maxsize=4)
def _stock(name, along_y=False):
    return scan(name, 512, quarter_turn=along_y)


@lru_cache(maxsize=8)
def surface_maps(pattern, seed):
    """Return linear reflectance variation and two raw maps from a shared height field."""
    rng = np.random.default_rng(seed)
    size = 512

    def field(sigma):
        return noise(rng, size, sigma)

    fine = field(.82)
    slope = 0.
    rough = 0.
    if pattern == "wood":
        # A face cut parallel to X, with registered fibre, pore and roughness detail.
        # Roll the whole sheet together so contiguous members meet at the join.
        timber = _stock("white_oak_veneer", True)
        offset = rng.integers(size, size=2)
        def sheet(array):
            return np.roll(array, offset, (0, 1))

        fibre = sheet(standardized(timber.colour.mean(2)))
        slope = 1.25 * sheet(timber.slopes)
        rough = .10 * sheet(standardized(timber.roughness))
        marks = scratches(rng, size, 25, 63)
        height = .21*field((.77, 10.)) - .45*marks
        tint = .145*fibre + .037*field((8., 42.)) + .028*fine - .19*marks
    elif pattern == "cork":
        cells = field(3.)
        voids = np.maximum(0., field(1.8)-1.6)
        height = .82*fine + .44*cells - .45*np.exp(-(cells/.15)**2) - 1.4*voids
        tint = (.09*field(1.2) + .065*field(4.) + .045*field(8.) + .11*np.sign(cells)
                + .05*fine - .4*voids)
    elif pattern == "linen":
        textile = _stock("rough_linen")
        height = .49*fine + .59*field(1.8)
        slope = 1.96 * textile.slopes
        rough = .65*(textile.roughness-textile.roughness.mean())
        tint = .14*standardized(textile.colour.mean(2)) + .057*height + .048*field(21.)
    elif pattern == "paper":
        pulp = .37*field((.85, 3.)) + .28*field((2., 1.)) + .28*fine
        height = .74*pulp
        tint = .044*pulp + .017*field(11.)
    elif pattern == "linocut":
        # Uneven ink pickup on textured paper. The same fibres cross colour boundaries.
        pulp = .49*field((.78, 1.72)) + .57*fine
        roller = field((2., 19.)) + field(18.) + .85*field(39.)
        flecks = np.clip(1.3*(pulp-1.2), 0., 1.)
        height = .69*pulp - .54*flecks
        tint = .087*pulp + .058*roller + .46*flecks
        rough = .045*roller + .13*flecks
    elif pattern in ("kraft", "felt", "filter"):
        # Interleaved fibres and longer-scale pulp variation. The relief stays shallow on paper.
        fibres = .60*field((.6, 6.)) + .46*field((4., .65)) + .42*fine
        height = fibres*(.7 if pattern == "kraft" else 1.45)
        tint = .082*fibres + .046*field(6.) + (.115 if pattern == "filter" else .036)*field(24.)
        if pattern == "kraft":
            flecks = np.clip(field((.7, 2.1)) - 2.1, 0., 1.)
            tint -= .24*flecks
            height -= .35*flecks
    elif pattern == "ribbon":
        y, x = np.mgrid[:size, :size] * (2*np.pi/size)
        height = .46*np.cos(72*x) + .42*np.cos(90*y) + .20*np.sin(36*x)*np.sin(45*y)
        tint = .11*height + .026*fine
    elif pattern == "acoustic":
        # Alternating floats and gaps of knitted speaker cloth over a dark baffle.
        y, x = np.mgrid[:size, :size] * (2*np.pi/size)
        warp = np.sin(14*x + .16*np.sin(32*y) + .037*fine)
        weft = np.cos(16*y + .08*np.sin(28*x) + .035*fine)
        height = .6*(warp**2 + weft**2) + warp*weft + .38*fine
        tint = .51*(height - height.mean()) + .076*field(6.)
    elif pattern == "glaze":
        speckle = np.clip(1.9*(field(1.5)-2.24), 0, 1)
        height = .14*fine + .22*field(8.) - .16*speckle
        tint = .053*field(22.) + .022*field(5.) + .014*fine - .52*speckle
    elif pattern == "brushed":
        # Directional polishing over the wider mottling of rolled stock.
        steel = _stock("metal_plate_02")
        grain = field((.68, 23)) + .23*field((5, 50))
        scores = scratches(rng, size, 24, 102)
        height = .31*grain - .52*scores
        slope = .36*steel.slopes
        rough = .65*(steel.roughness-steel.roughness.mean()) + .31*scores
        tint = .051*grain + .009*fine + .032*standardized(steel.colour.mean(2)) - .22*scores
    elif pattern == "screen":
        # Low-amplitude wipe marks in a dark anti-glare coating. No pattern on the lit pixels.
        haze = field((17., 45.)) + .48*field((6., 24.))
        height = .036*fine
        tint = .047*haze + .026*fine
        rough = .057*haze + .037*field(2.)
    elif pattern == "acrylic":
        # Pigment flowing through a cast sheet under a finely polished face.
        flow = field((19., 32.)) + .22*field((5., 10.))
        veins = np.exp(-(.95*flow)**2)
        marks = scratches(rng, size, 18, 76)
        height = .069*fine - .19*marks
        tint = .049*flow + .057*(veins-veins.mean()) + .016*field(3.) - .055*marks
        rough = .042*field(8.) + .13*marks
    elif pattern == "moulded":
        height = .62*fine + .28*field(11.)
        tint = .027*height + .013*field(24.)
        rough = .075 * field(6.)
    elif pattern == "powder":
        # Cured powder coat has a shallow orange peel overlaid by fine grain.
        height = .49*fine + .69*field(2.4) + .21*field(6.)
        tint = .034*height + .021*field(22.)
        rough = .071 * field(8.)
    else:
        raise ValueError(f"Unknown surface pattern {pattern!r}")

    # Central differences wrap at the cell edges. V increases up the texture.
    normal = np.dstack((gradients(height)/11. + slope, np.ones_like(height)))
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return np.clip(tint, -.83, .82), _png(.5*normal + .5), _png(.5 + .12*height + rough)
