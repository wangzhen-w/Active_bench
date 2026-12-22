"""Printed paper for the pantry. All artwork is drawn in the asset builder."""

from math import cos, sin

import numpy as np
from PIL import Image, ImageDraw

from code_assets_gen.printing import font


def botanical(citrus):
    """Two framed specimen plates. Each leaf follows a bowed midrib with paired veins."""
    rng = np.random.default_rng(168 if citrus else 91)
    image = Image.new("RGB", (806, 1100), "#eae2ce")
    d = ImageDraw.Draw(image)
    ink = "#565747"
    d.rectangle((27, 27, 779, 1073), outline="#aaa38d", width=2)
    d.text((57, 53), "HORTUS     •     FRUCTUS", ink, font(16))
    d.text((747, 53), "PL.  XVII" if citrus else "PL.  XVIII", ink, font(16), anchor="ra")

    def leaf(start, end, width, turn):
        origin, tip = np.array(start), np.array(end)
        axis = tip-origin
        normal = np.array((-axis[1], axis[0])) / np.linalg.norm(axis)
        t = np.linspace(0, 1, 29)[:, None]
        bend = turn*width*np.sin(t*np.pi) + 3*np.sin(t*np.pi*2)
        mid = origin+t*axis+bend*normal
        shape = width*(np.sin(t*np.pi)**.9)*(1.18-.44*t)
        points = np.vstack((mid+normal*shape, (mid-.79*normal*shape)[::-1]))
        tone = rng.integers(-19, 19)
        primary = tuple(np.array([100, 119, 73] if citrus else [115, 130, 98])+tone)
        secondary = tuple(np.array(primary)-[32, 30, 22])
        d.polygon(list(map(tuple, points)), primary, ink)
        d.polygon(list(map(tuple, np.vstack((mid+normal*shape, mid[::-1])))), secondary)
        for i in range(4, 23, 3):
            for side in (1, -.82):
                outer = mid[i+5]+.82*side*shape[i+5]*normal
                d.line((tuple(mid[i]), tuple(outer)), "#b4b695")
        d.line(list(map(tuple, mid)), "#c8cba1", 2)
        d.line((start, tuple(mid[5])), ink, 3)

    def fruit(x, y, radius):
        hue = (211, 120, 34) if citrus else (68, 72, 51)
        inc = (41, 71, 18) if citrus else (58, 68, 9)
        for i in range(34):
            r = radius*(1-i/36)
            a, b = x-i*.008*radius, y-i*.01*radius
            colour = tuple(int(z+k*i/34) for z, k in zip(hue, inc))
            d.ellipse((a-r, b-r*1.17, a+r, b+1.17*r), colour)
        for _ in range(int(radius*9)):
            r, phi = radius*np.sqrt(rng.random())*.97, rng.random()*6.28
            px, py = x+r*cos(phi), y+1.17*r*sin(phi)
            d.line((px, py, px+.6, py+1.7), "#ab7529" if citrus else "#b1b184", 1)
        d.polygon([(x+15*cos(i*2.51), y-radius*1.13+10*sin(i*2.51)) for i in range(5)], ink)

    # Four branches of a single stem. The two prints differ in habit and leaf shape.
    stem = [(290, 921), (367, 719), (421, 543), (395, 365), (460, 198)]
    branches = [(stem[1], (259, 635), (181, 531)), (stem[2], (525, 409), (627, 318)),
                (stem[2], (319, 418), (198, 319)), (stem[1], (493, 632), (622, 568))]
    d.line(stem, "#735332", 13, joint="curve")
    d.line(stem, "#a48b5e", 6, joint="curve")
    leaf(stem[4], (534, 104), 28, .7)
    leaf(stem[4], (316, 152), 34, -.6)
    for i, branch in enumerate(branches):
        d.line(branch, "#856446", 7, joint="curve")
        side = -1 if i % 2 == 0 else 1
        for j, (x, y) in enumerate(branch[1:]):
            for k, (dx, dy) in enumerate(((109, -23), (-19, -172), (58, 124))):
                tip = x+side*dx+rng.integers(-16, 16), y+dy+rng.integers(-18, 18)
                leaf((x, y), tip, rng.integers(26, 47) if citrus else rng.integers(14, 24), .51*(-1)**k)
    if citrus:
        for x, y, r in ((281, 520, 74), (511, 505, 86), (602, 692, 72)):
            fruit(x, y, r)
    else:
        for branch in branches:
            x, y = branch[1]
            for dx, dy in ((32, 37), (-31, 56), (8, 93)):
                d.line((x, y, x+dx, y+dy), ink, 3)
                fruit(x+dx, y+dy, rng.integers(19, 26))
    d.text((403, 980), "Citrus  limon" if citrus else "Olea  europaea", ink, font(37), anchor="mm")
    d.text((403, 1025), "R U T A C E A E" if citrus else "O L E A C E A E", ink, font(15), anchor="mm")
    return image


def note(recipe):
    image = Image.new("RGB", (410, 500), "#f7ebc4" if recipe else "#f4f3ec")
    draw = ImageDraw.Draw(image)
    ink = "#4e5a68"
    draw.text((34, 69), "Sourdough" if recipe else "Market", ink, font(39, True))
    draw.line((30, 134, 372, 134), "#a07c61", 3)
    lines = (("Flour", "500 g"), ("Water", "350 g"), ("Starter", "100 g"), ("Salt", "10 g")) if recipe else (
        ("Milk", "1 L"), ("Basil", ""), ("Apples", "6"), ("Olives", ""), ("Coffee", "250 g"))
    for i, (name, amount) in enumerate(lines):
        y = 160+i*57
        draw.line((33, y+41, 376, y+41), "#bebbb0", 1)
        draw.text((44, y), name, ink, font(28))
        draw.text((355, y), amount, ink, font(27), anchor="ra")
    return image
