"""Curtain, towel and runner with closed surfaces and a physical woven repeat."""

from math import pi

from manifold3d import Manifold, Mesh
import numpy as np

from .architecture import pull
from .geometry import pin


def _cloth(front, back):
    """Stitch the two skins and the four turned edges of a rectangular sheet."""
    rows, cols, _ = front.shape
    n = rows*cols
    ids = np.arange(n).reshape(rows, cols)
    a = ids[:-1, :-1].ravel()
    top = np.vstack((np.column_stack((a, a+1, a+cols)),
                     np.column_stack((a+1, a+cols+1, a+cols))))
    ring = np.r_[ids[0, :-1], ids[:-1, -1], ids[-1, :0:-1], ids[:0:-1, 0]]
    b = np.roll(ring, -1)
    faces = np.vstack([top, top[:, ::-1]+n, np.column_stack((ring, ring+n, b+n)),
                       np.column_stack((ring, b+n, b))])
    vertices = np.vstack([front.reshape(-1, 3), back.reshape(-1, 3)]).astype("float32")
    shape = Manifold(Mesh(vertices, faces.astype("uint32")))
    if shape.volume() < 0:
        shape = Manifold(Mesh(vertices, faces[:, ::-1].astype("uint32")))
    return shape


def curtains(room):
    g = room.group("Curtains", -90)
    g.cyl("Brass", 2290, -280, 2615, 13, 3800, "y")
    for side in (-1, 1):
        y = -280+side*1660
        g.cyl("Brass", 2370, y, 2615, 9, 160, "x")
        g.cyl("Brass", 2290, -280+side*1912, 2615, 21, 24, "y")
        # Rings spaced at 60 mm. Pinched at the head, the folds flare and settle at the hem.
        u, v = np.meshgrid(np.linspace(0, 7, 113), np.r_[np.linspace(0, .95, 22), .978, .988, 1.])
        phase = u*2*pi + v*(.72*np.sin(3*u+4*v)+.61*side*np.cos(.53*u+3*v))
        x = 2290+(30+6*v)*np.sin(phase) + v*(14*np.cos(1.24*u+v*3)-9)
        yy = y+(u-3.5)*(60+9*v**2) + v*(6*np.sin(u*1.3+3*v)+13*side)
        z = 2583-2532*v+v**6*(7*np.sin(phase+.61)+5*np.sin(u))
        front = np.stack([x, yy, z], axis=2)
        g.part("Linen", _cloth(front, front+[4., 0, 0]))
        for i in range(8):
            loop = pin(30, 8, 24) - pin(23, 12, 24)
            # The inside of each ring bears directly on the pole.
            g.part("Brass", loop.rotate((90, 0, 0)).translate((2290, y+60*(i-3.5), 2605)))
            g.box("Brass", 2290, y+60*(i-3.5), 2571, 10, 13, 22, 2)
        for i in range(3):
            clip = g.local(0, -280+side*1660, 0)
            clip.cyl("Brass", 2435, 0, 2615, 20+5*i, 10+10*i, "x", contact=False)


def tea_towel(g):
    """One 3 mm towel over the rail. Match the cross-sections at each stripe boundary."""
    pull(g, 1700, -410, 830, 340, finish="Brass")
    back = np.linspace(512, 830, 15, endpoint=False)
    drape = np.linspace(830, 357, 26)[1:]
    theta = np.r_[np.zeros_like(back), np.linspace(0, pi, 21), np.full_like(drape, pi)]
    high = np.r_[back, np.full(21, 830.), drape]
    flex = ((830-high)/473)[:, None]
    edge = -278
    for width in (16, 4, 7, 11, 188, 11, 7, 4, 16):
        y = edge-np.linspace(0, width, max(2, round(width/4)+1))
        edge -= width
        t = (y+410)/132
        phase = 11*t+2.3*flex+.53*np.sin(7*t+5*flex)
        w = flex*(10*np.sin(phase)+6*np.sin(4.4*t+flex))
        drop = flex**4*(11*t+3*np.cos(phase))
        angle = theta[:, None]
        offset = 1670 - flex*(10-8*np.cos(angle)) + w
        yy = y + flex*(7*np.sin(2*t+flex)-2*flex)

        skins = []
        for radius in (10, 7):
            x = offset + radius*np.cos(angle)
            height = high[:, None]+radius*np.sin(angle)+drop
            skins.append(np.stack([x, yy, height], axis=2))

        g.part("Madder" if width in (4, 11) else "Towel", _cloth(*skins))


def runner(room):
    g = room.group("Runner", origin=(1586, 390, 0))
    g.box("kilim", 0, 0, 3, 360, 3140, 6, 2)
    for side in (-1, 1):
        for y, width in ((1566, 3), (1544, 4), (1538, 1.5)):
            g.box("Linen", 0, side*y, 6.15, 340, width, .3, contact=False)
        for x in range(-171, 175, 6):
            tip = (x+3*np.sin(.36*x), side*(1589+6*np.cos(x)), 1.1)
            g.rod("Linen", (x, side*1567, 4), tip, 1.1, sides=6, contact=False)
