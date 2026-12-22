"""Materials for the pantry. Lengths in the docstrings are physical UV repeats."""

import numpy as np

from .maps import Maps, gradients, noise, scan, standardized


def stoneware():
    """White slip and transparent glaze over iron-bearing clay, 185 mm."""
    rng = np.random.default_rng(9562)
    body = noise(rng, 512, 1.15)
    firing = noise(rng, 512, 7.)
    fleck = np.clip(1.69*(body-2.87) + .13*firing, 0, 1)
    colour = .962 + .011*body + .012*firing - .42*fleck
    rough = .236 + .021*firing + .012*body + .21*fleck
    return Maps(colour[:, :, None]*np.array([1., .992, .973], "float32"), rough,
                gradients(.011*body + .047*firing - .18*fleck))


def crust():
    """Blistered crust with a broken dusting of flour, 310 mm."""
    rng = np.random.default_rng(259)
    mottling = noise(rng, 1024, 33.)
    pores = noise(rng, 1024, 1.18)
    fine = noise(rng, 1024, .53)
    bubbles = noise(rng, 1024, 4.5)
    pits = np.maximum(0., -pores-1.54)
    split = np.clip((np.abs(bubbles)-1.9)*2, 0, 1)
    flour = np.clip(.29*mottling + .21*bubbles + .22*fine - .29, 0., .61)
    value = .06*mottling + .047*bubbles + .036*pores - .17*pits - .124*split
    colour = np.array([.67, .395, .168], "float32") + value[:, :, None]
    colour += (.914-colour)*flour[:, :, None]
    rough = .672 + .042*pores + .14*flour
    height = .12*pores - .34*pits + .43*bubbles + .054*fine - .44*split
    return Maps(colour, rough, gradients(height))


def peel():
    """Waxy skin with oil glands and occasional small pits, 135 mm."""
    rng = np.random.default_rng(182)
    pores = noise(rng, 512, .9)
    pigment = noise(rng, 512, 21.)
    pits = np.maximum(0, pores-1.12)
    value = .912 + .017*pores + .045*pigment - .067*pits
    return Maps(np.repeat(value[:, :, None], 3, axis=2), .35+.025*pores+.04*pigment,
                gradients(.28*pigment - .22*pits + .029*pores))


def runner():
    """A 360 mm repeat of a woven lozenge pattern with two continuous guard stripes."""
    size = 1024
    rng = np.random.default_rng(3012)
    fabric = scan("rough_linen", size)
    yarn = standardized(fabric.colour[:, :, 0])
    weft = noise(rng, size, (.8, 62))
    dye = noise(rng, size, 23)
    # Quantise the design to the warp and weft. Both edges of each row meet on a repeat.
    x = np.arange(size, dtype="float32") * (180/size)
    u = np.abs(np.floor(x-90+.21*weft+.15*dye)+.5)
    v = (x[:, None]+.2*noise(rng, size, (66., .9)))
    v = np.abs(np.floor(v-90)+.5)
    red, navy, flax, ochre, sage = range(5)
    thread = np.full((size, size), red, dtype=int)
    for cut, color in ((52, navy), (54, flax), (56, red), (58, ochre), (60, navy),
                       (73, flax), (75, red), (81, ochre), (82, navy), (85, red), (87, flax)):
        thread[u > cut] = color
    for y in (0, 90):
        a = np.abs(v-y)
        d = u + .71*a
        for cut, color in ((47, flax), (44, red), (39, navy), (28, ochre),
                           (25, red), (12, flax), (7, sage)):
            thread[d < cut] = color
        hooks = (np.abs(u-34) + .91*np.abs(a-16)) < 9
        thread[hooks] = flax
    thread[(np.abs(u-66.5)+np.abs((v % 15)-7.5)) < 5.5] = ochre
    thread[(u < 52) & (np.abs(u-44)+np.abs(v-45) < 9)] = sage
    palette = np.array([[.514,.224,.17], [.187,.25,.257], [.782,.699,.568],
                        [.671,.472,.276], [.397,.453,.375]], "float32")
    colour = palette[thread] + (.067*yarn+.028*weft+.016*dye)[:, :, None]
    return Maps(colour, .855+.033*yarn, fabric.slopes+gradients(.046*weft))


def appliance():
    """Satin-white appliance paint over steel, 480 mm. Mild orange peel and handling."""
    rng = np.random.default_rng(221)
    fine = noise(rng, 1024, .7)
    swirls = noise(rng, 1024, (1., 14.))
    waviness = noise(rng, 1024, 19)
    tone = .956 + .007*fine + .002*swirls + .006*waviness
    relief = .016*fine + .27*waviness + .004*swirls
    return Maps(np.repeat(tone[:, :, None], 3, axis=2), .311+.018*fine+.025*waviness+.017*swirls,
                gradients(relief))
