"""Flush fittings, markings and thin surface relief. Dimensions in millimetres."""

from functools import lru_cache
from zlib import crc32

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial.transform import Rotation

from code_assets_gen.printing import font
from .craft import disk
from .model import box, plate, union


# U runs right and V runs up as seen from outside the face.
SIDES = {"z": (0, 0, 0), "-z": (180, 0, 0), "x": (90, 0, 90), "-x": (90, 0, -90),
         "y": (90, 0, 180), "-y": (90, 0, 0)}


def place(solid, xyz, side="z", roll=0.):
    angles = SIDES[side] if isinstance(side, str) else side
    return solid.rotate((0, 0, roll)).rotate(angles).translate(xyz)


def surround(w, h, radius, width, depth=.12):
    """Hairline trim with radiused corners. Mount from the back face at Z=0."""
    outer = plate(0, 0, depth/2, w, h, depth, radius)
    return outer - plate(0, 0, 0, w-2*width, h-2*width, depth*3, max(.05, radius-width))


def ring(radius, width, depth=.12, segments=64):
    return disk(0, 0, depth/2, radius, depth, segments) - disk(0, 0, 0, radius-width, 3*depth, segments)


def screws(m, name, points, head, socket, *, side="z", radius=2., group=""):
    """Stamped cross recess, chamfered screw head and a narrow shadow line at the countersink."""
    r = radius
    edge = disk(0, 0, .045, 1.12*r, .09, 28)
    cross = box(0, 0, 0, 1.37*r, .23*r, 1) + box(0, 0, 0, .23*r, 1.37*r, 1)
    blank = disk(0, 0, .14, r, .1, 28) + disk(0, 0, .225, r*.93, .07, 28)
    head_shape = blank - cross
    points = tuple(points)
    m.detail(name+"Recess", union(place(edge, p, side) for p in points), socket, group)
    m.detail(name, union(place(head_shape, p, side, i*37+13) for i, p in enumerate(points)), head, group)


def sticker(m, name, xyz, w, h, artwork, *, side="z", roll=0., radius=.6, rough=.52, group="",
            pigment=None, depth=.085):
    """Register a printed film on the face of a component, including inclined and moving faces."""
    material = pigment or name
    if material not in m.materials:
        m.coating(material, (.7, .7, .7), rough)
        m.finish([material], tile_mm=1, print_layer=True)
        m.textures[f"basecolor_{material}{m.texture_tag}.png"] = artwork.convert("RGB")
    angles = SIDES[side] if isinstance(side, str) else side
    orientation = Rotation.from_euler("xyz", angles, degrees=True) * Rotation.from_euler("z", roll, degrees=True)
    axes = orientation.as_matrix()[:, :2]
    body = plate(0, 0, depth/2, w, h, depth, radius)
    m.detail(name, place(body, xyz, side, roll), material, group,
             uv=lambda points: (points-xyz) @ axes / (w, h) + .5, angle=0)


@lru_cache(maxsize=12)
def data_plate(model, family, *, dark=False, accent="#a24026"):
    """Original model and batch plate. The drawing is fixed for a product family."""
    bg, ink = ("#303334", "#deded5") if dark else ("#dddcd0", "#27292c")
    sheet = Image.new("RGB", (640, 212), bg)
    d = ImageDraw.Draw(sheet)
    d.rectangle((0, 0, 12, 211), fill=accent)
    d.text((34, 46), model, ink, font(48, True), anchor="lm")
    d.text((35, 110), family, ink, font(24, True), anchor="lm")
    d.line((34, 141, 604, 141), ink, 2)
    d.text((35, 174), "MODEL   /   SERIES", ink, font(20), anchor="lm")
    rng = np.random.default_rng(crc32(model.encode()))
    x = 395
    while x < 598:
        w = int(rng.choice((2, 3, 4, 6)))
        d.rectangle((x, 27, x+w-1, 118), fill=ink)
        x += w + int(rng.choice((2, 4, 6)))
    d.text((606, 174), "LOT    " + str(rng.integers(100000, 999999)), ink, font(21), anchor="rm")
    return sheet
