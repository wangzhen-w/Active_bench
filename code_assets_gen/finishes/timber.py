"""Service benches. Grain runs along V, across the long edge in the robot's view."""

import numpy as np

from .maps import Maps, gradients, noise, scan, scratches, standardized


def service_oak():
    """A 1550 mm patch of edge-glued boards, sanded and used for assembly work."""
    size = 2048
    rng = np.random.default_rng(4876)
    boards = scan("wood_table_large", size, quarter_turn=True)
    fibres = scan("oak_veneer_01", size)
    rubbed = scan("wood_table_worn", size, quarter_turn=True)
    # Separate the walnut-coloured stain of the source table from its joinery and dents.
    stock = boards.colour - boards.colour.mean((0, 1))
    grain = fibres.colour - fibres.colour.mean((0, 1))
    stain = standardized(rubbed.colour[:, :, 0])
    passes = scratches(rng, size, 480, 215)
    pits = np.maximum(0, -noise(rng, size, 2.1)-2.53)
    cuts = passes * np.clip(.86 + .32*noise(rng, size, 1.), 0, 1) + .50*pits
    worn = .15 * standardized(boards.roughness) + .17*stain - .8*cuts
    colour = np.array([.581, .459, .344], "float32") + .67*stock + .54*grain
    colour += (.027*stain - .20*cuts)[:, :, None]
    rough = .514 + .60*(boards.roughness-.55) + .14*(fibres.roughness-.53) - .10*worn
    slopes = (.88*boards.slopes + .56*fibres.slopes + .34*rubbed.slopes +
              gradients(-.34*cuts))
    return Maps(colour, rough.clip(.29, .76), slopes)


def fine_wood(name):
    """Finer oiled furniture stock. Each lamella follows a different length of the veneer."""
    size = 2048
    ash = name == "ash"
    rng = np.random.default_rng(169 if ash else 721)
    veneer = scan("ash_veneer" if ash else "natural_walnut_veneer", size, quarter_turn=True)
    mean = np.array([.708, .611, .486] if ash else [.398, .286, .217], "float32")
    block = veneer.colour - veneer.colour.mean((0, 1))
    colour = mean + (1.18 if ash else .36) * block
    if not ash:
        fine = scan("black_walnut_veneer_01", size, quarter_turn=True)
        colour += .75*(fine.colour-fine.colour.mean((0, 1)))
        veneer.slopes = .59*veneer.slopes + .62*fine.slopes
    slopes = veneer.slopes.copy()
    rough = (.48 if ash else .435) + .76*(veneer.roughness-veneer.roughness.mean())
    joints = np.zeros_like(rough)
    edges = np.round(np.linspace(0, size, 14 if ash else 11)).astype(int)
    for left, right in zip(edges, edges[1:]):
        offset = rng.integers(0, size)
        for values in (colour, slopes, rough):
            values[:, left:right] = np.roll(values[:, left:right], offset, axis=0)
        colour[:, left:right] *= rng.uniform(.95, 1.05)
        joints[:, left] = .83 + .14*rng.random(size)
    cuts = .6*scratches(rng, size, 170, 164) + joints
    colour -= .081*cuts[:, :, None]
    rough += .06*cuts + .021*noise(rng, size, 7.)
    return Maps(colour, rough.clip(.25, .72), .87*slopes + gradients(-.13*cuts))


def parquet():
    oak = scan("rectangular_parquet", 2048)
    colour = np.array([.626, .49, .355], "float32") + (oak.colour-oak.colour.mean((0, 1)))
    rough = .42 + .036*standardized(oak.roughness)
    return Maps(colour, rough.clip(.26, .65), 1.05*oak.slopes)


def flooring():
    """Oak strips with flush, staggered butt joints at the ends of the boards."""
    size = 2048
    rng = np.random.default_rng(181)
    oak = scan("oak_wood_planks", size)
    colour = np.array([.697, .574, .426], "float32") + .85*(oak.colour-oak.colour.mean((0, 1)))
    seam = np.zeros_like(oak.roughness)
    edges = np.round(np.linspace(0, size, 16)).astype(int)
    for a, b in zip(edges, edges[1:]):
        split = rng.integers(0, size)
        seam[a:b, split] = 1
        seam[a] = 1
        colour[a:b, :split] *= rng.uniform(.93, 1.06)
    rough = .44 + .71*(oak.roughness-.44) + .084*seam
    colour -= .176*seam[:, :, None]
    return Maps(colour, rough, 1.1*oak.slopes + gradients(-.27*seam))


def lacquered_oak(amber):
    """Sixteen 112 mm boards, staggered end joints, satin finish over open oak grain."""
    size = 2048
    rng = np.random.default_rng(720 if amber else 790)
    stock = scan("oak_wood_planks", size)
    # Cut between the board edges in the original scan. Take each board's
    # colour, gloss and relief from the same physical part of the timber.
    edges = (11, 173, 324, 475, 630, 796, 954, 1127, 1293, 1435, 1572, 1727, 1917)
    grain = stock.colour-stock.colour.mean((0, 1))
    gloss = standardized(stock.roughness)
    base = np.array((.525, .385, .300) if amber else (.632, .499, .369), "float32")
    sheen = .127 if amber else .255
    colour = np.empty_like(grain)
    rough = np.empty_like(gloss)
    slopes = np.empty_like(stock.slopes)
    joint = np.zeros_like(gloss)
    for plank, source in enumerate(np.r_[rng.permutation(12), rng.permutation(12)[:4]]):
        row = slice(128*plank, 128*(plank+1))
        start = (edges[source]+edges[source+1]-128)//2
        src = slice(start, start+128)
        first = rng.integers(0, size)
        across = ((np.arange(size)-first) % size) < rng.integers(815, 1275)
        for mask in (across, ~across):
            shift = rng.integers(0, size)
            tone = rng.uniform(.884, 1.079) if amber else rng.uniform(.939, 1.054)
            contrast = .88 if amber else .66
            colour[row, mask] = base*tone + contrast*np.roll(grain[src], shift, axis=1)[:, mask]
            rough[row, mask] = sheen + .016*np.roll(gloss[src], shift, axis=1)[:, mask]
            slopes[row, mask] = .16*np.roll(stock.slopes[src], shift, axis=1)[:, mask]
        joint[row, across != np.roll(across, 1)] = 1.
        joint[row.start] = 1.
    # The edge break catches grazing light. Use a common groove through all channels.
    lip = np.maximum(np.roll(joint, 1, 0), np.roll(joint, -1, 1))
    seam = np.maximum(joint, .39*lip)
    colour -= .226*seam[:, :, None]
    rough += .14*seam + .014*noise(rng, size, (1.2, 17.))
    return Maps(colour, rough.clip(.091, .54), slopes + gradients(-.41*seam))
