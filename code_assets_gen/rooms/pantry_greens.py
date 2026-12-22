"""Turned pots, curved basil leaves and a small bowl of fruit."""

from math import cos, pi, sin

from manifold3d import Manifold
import numpy as np

from code_assets_gen.curves import tube
from code_assets_gen.objects.craft import lathe


def leaf(length, width, bend, twist):
    """A folded blade with a raised centre and a stem that droops toward the tip."""
    def curve(x, t, z):
        vein = 15*t-31*t**3 + bend*np.sin(np.pi*t)
        fold = twist*x*(t-.31) - 6*x**2
        return np.stack([width*x*(1.15-.5*t), length*t, vein + fold + z], axis=-1)

    def warp(p):
        return curve(p[:, 0], .5+.5*p[:, 1], p[:, 2]*.54)

    blade = Manifold.sphere(1, 16).warp_batch(warp)
    path = curve(0., np.linspace(0, .84, 6), .38)
    return blade, tube(path, .66, steps=7, sides=6)


def herbs(g, seed=37):
    pot = lathe([(0, 0), (65, 0), (69, 4), (89, 126), (94, 130), (95, 152),
                 (90, 156), (83, 153), (80, 127), (62, 8), (0, 8)], 48)
    g.part("Paprika", pot.translate((0, 0, 4)))
    g.part("dark_timber", lathe([(0, 12), (62, 12), (80, 131), (80.8, 138), (0, 138)], 48))
    g.part("walnut", lathe([(0, 0), (90, 0), (94, 12), (90, 12), (88, 4), (0, 4)], 48))
    rng = np.random.default_rng(seed)
    for i in range(15):
        angle = i*137.5 + .13*seed
        shoot = g.local(0, 0, 138, angle)
        d, h = 90-5*i, 117+10*i+(i % 4)*13
        shoot.rod("Fern", (0, d*.29, 0), (0, d, h), 2, sides=8)
        for j in range(5):
            f = 1-.126*j
            yaw = (0, 103, -84, 23, 130)[j]
            turn = (rng.uniform(21, 62)-11*j, rng.uniform(-30, 30), yaw+rng.normal(0, 8))
            pos = (0, d*(.29+.71*f), h*f)
            blade, vein = leaf(rng.uniform(56, 95), rng.uniform(15, 25), rng.uniform(2, 10),
                               rng.uniform(-12, 12))
            colour = rng.choice(["Fern", "Basil", "NewLeaf"] if j < 2 else ["Fern", "Basil"])
            shoot.part(str(colour), blade.rotate(turn).translate(pos))
            shoot.part("NewLeaf", vein.rotate(turn).translate(pos), contact=False)


def fruit_bowl(g):
    bowl = lathe([(0, 0), (71, 0), (84, 8), (119, 65), (120, 70), (114, 70),
                  (79, 9), (0, 9)], 56)
    g.part("glazed_stoneware", bowl)
    for z in (59, 65):
        band = lathe([(112, z), (116, z), (118, z+2), (114, z+2)], 48)
        g.part("Cobalt", band, contact=False)
    for i in range(3):
        angle = 2*pi*i/3
        shape = Manifold.sphere(35.5, 32).scale((1., .987, 1.03-i*.015))
        g.part("Lime" if i == 2 else "Citrus", shape.translate((42*cos(angle), 42*sin(angle), 44.5)))
    apple = lathe([(0, 74), (11, 67), (20, 70), (31, 79), (39, 101), (41, 115), (37, 128),
                   (28, 138), (19, 140), (13, 137), (6, 130), (0, 128)], 48)

    def lobes(p):
        radius = np.linalg.norm(p[:, :2], axis=1)
        ripple = np.cos(5*np.arctan2(p[:, 1], p[:, 0])) * np.minimum(radius/19., 1.)
        p[:, :2] *= (1+.026*ripple)[:, None]
        p[:, 2] += 1.75*ripple
        return p

    g.part("Apple", apple.warp_batch(lobes))
    g.part("walnut", tube([(1, 0, 125), (-1, 1, 137), (-5, 4, 147), (-8, 11, 155)],
                           2.6, steps=10, sides=8))
    blade, vein = leaf(51, 12, 3., -3.)
    for material, part in (("Basil", blade), ("NewLeaf", vein)):
        g.part(material, part.rotate((25, 15, 19)).translate((-6, 7, 152)), contact=part is blade)
