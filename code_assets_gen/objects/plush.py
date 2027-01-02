"""Small sewn prizes. The moving mass is the fabric, filling and trim combined."""

import numpy as np
from manifold3d import Manifold
from pxr import Usd, UsdGeom

from .craft import ESTIMATES, rgb
from .model import Model, _stage, box, union
from .plush_display import coats, display
from .plush_fabric import dress
from .plush_skin import Pattern


# Dye colours for the main pile, contrasting panels and trim, then the cut size.
KINDS = {
    "bear": ("bd7235", "ffe6bc", "00c9cf", 1.),
    "bunny": ("f881a6", "fff2df", "df536c", .90),
    "cat": ("fff3da", "ee8335", "493c42", .94),
    "penguin": ("284874", "fff4df", "ffb022", .97),
    "frog": ("72be7d", "f4ebc3", "49845a", .93),
}

REFERENCES = [
    "https://andamirousa.com/product/crazy-toy-31/",
    "https://www.china-amusements.com/product/chinee-mini-4-inch-plush-keychain-vending-doll-stuffed-animal-plush-toy-arcade-game-claw-crane-machine/",
    "https://www.shannonfabrics.com/download_patterns/Cuddle101_2024.pdf#page=2",
]


def oval(x, y, z, rx, ry, rz, roll=0., pitch=0., *, n=36):
    return Manifold.sphere(1, n).scale((rx, ry, rz)).rotate((roll, pitch, 0)).translate((x, y, z))


def shape(points):
    """The stuffing bulges between the crown seams and dimples under each eye."""
    p = np.array(points)
    a = np.arctan2(p[:, 1], p[:, 0])
    z = p[:, 2]
    puffs = np.cos(6*a) * (1-z*z)
    p[:, 0] *= 1 + .022*puffs - .042*z
    p[:, 1] *= 1 + .022*puffs - .04*z
    p[:, 0] += .035*(1.-np.sin(4*a)) * np.exp(-((z-.26)/.2)**2) * (p[:, 0] < -.82)
    p[:, 2] -= .015*(p[:, 1]**2)
    return p


def stuffing(m, kind, scale):
    # The combined filled volume determines the rigid body's inertia. Decorative
    # panels, dimples, stitching and individual tufts are carried by this shell.
    belly = Manifold.sphere(1, 76).warp_batch(shape).scale((46, 49, 55)).translate((0, 0, 51))
    seat = box(0, 0, -10, 140, 160, 20)
    extra = {}
    for i, s in enumerate((-1, 1)):
        if kind == "penguin":
            extra[f"Flipper{i}"] = oval(-8, s*46, 43, 13, 9, 26, -s*14, -16)
        else:
            extra[f"Arm{i}"] = oval(-18, s*41, 38, 15, 13, 19, -s*18, 18)
            extra[f"Foot{i}"] = oval(-24, s*23, 13, 19, 15, 14, 0, -14)
        if kind == "bear":
            extra[f"Ear{i}"] = oval(-1, s*33, 92, 12, 18, 18)
        elif kind == "bunny":
            z, a = (113, 18) if s == 1 else (115, -8)
            extra[f"Ear{i}"] = oval(2, 19*s, z, 11, 12, 31, -a, 7)
        elif kind == "cat":
            extra[f"Ear{i}"] = Manifold.batch_hull(
                [oval(-4, s*28, 84, 15, 17, 12), oval(-4, s*39, 106, 4, 4, 5)])
        elif kind == "frog":
            extra[f"EyeSocket{i}"] = oval(-10, s*26, 94, 16, 16, 16)
    m.part("Shell", (union([belly, *extra.values()]) - seat).scale((scale,)*3), "Pile")
    UsdGeom.Imageable(m.geometry.GetPrimAtPath("/Plush/Visuals/Shell")).MakeInvisible()
    hull = oval(0, 0, 51, 46, 49, 55, n=28) - seat
    for name, solid in [("Belly", hull), *extra.items()]:
        m.convex_collider(name, (solid-seat).scale((scale,)*3), "Pile")


def make(kind):
    tint, patch, accent, scale = KINDS[kind]
    m = Model("plush_"+kind, "Plush")
    fabric = {"Pile": tint, "Patch": patch, "Trim": accent, "Cream": "fff1da",
              "Floss": "382524", "Rose": "f88e8c", "Gold": "f6b039"}
    m.material("Pile", rgb(tint), .91, 0., 139., (.79, .57), .03, spring=(900., 8.))
    for mat, colour in fabric.items():
        if mat != "Pile":
            m.coating(mat, rgb(colour), .76 if mat == "Floss" else .88)
    dress(m, kind, fabric)
    stuffing(m, kind, scale)
    Pattern(kind, shelf=False).sew().write(m.geometry, scale)
    m.export(["Original sewn animal, about 10–13 cm tall. Effective density includes the stuffing and air.",
              "Separate convex contacts for raised ears and limbs. Compliant contact with an undeformed render mesh.",
              "The hidden shell represents filled volume. Visible panels, whiskers, scarf and short polyester "
              "pile move with it. Original grey velboa swatch generated with OpenAI ImageGen. "
              "Fibre lengths and dye colours are estimates.", ESTIMATES], REFERENCES)
    stage = Usd.Stage.Open(str(m.path / "object.usda"))
    # The long, floppy ears dissipate energy when a rabbit rolls over.
    rotation_loss = 2.2 if kind == "bunny" else 1.6
    stage.GetDefaultPrim().GetAttribute("physxRigidBody:angularDamping").Set(rotation_loss)
    if kind != "bear":
        coats(stage)
    stage.GetRootLayer().Save()

    # Stockroom and cabinet displays omit the bear's scarf and the fine flyaway fibres.
    shelf = _stage("Plush")
    Pattern(kind, shelf=True).sew().write(shelf, scale)
    shelf.GetRootLayer().Export(str(m.path/"display_geometry.usdc"))
    display(m.path)


def build():
    for kind in KINDS:
        make(kind)


if __name__ == "__main__":
    build()
