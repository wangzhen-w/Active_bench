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
