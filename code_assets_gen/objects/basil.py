"""Tabletop nursery. Mesh dimensions in mm, including a separate bore for the removable stake."""

import math

import numpy as np
from scipy.spatial.transform import Rotation

from code_assets_gen.curves import tube
from .craft import lathe, rgb
from .instrument_parts import disk
from .model import CrossSection, Manifold, Model, box, face


def rot(axis, degrees):
    return Rotation.from_euler(axis, degrees, degrees=True).as_matrix()


def coat(m, name, code, rough):
    m.coating(name, rgb(code), rough)
    return name


def clay(m):
    m.material("Clay", rgb("C57453"), 0.8, 0.0, 1870, (0.7, 0.6), bounce=0.015)
    m.material("Unglazed", rgb("A65435"), 0.84, 0.0, 1840)
    m.finish(["Clay", "Unglazed"], tile_mm=46, pattern="powder", seed=831)
    rolled = coat(m, "Roll", "DA8862", 0.78)
    foot = lathe(
        [
            (0, 0),
            (60, 0),
            (61, 0.6),
            (61.9, 2.1),
            (65.9, 11.5),
            (66.0, 12.8),
            (65.4, 13.3),
            (63.3, 13.3),
            (62.4, 12.4),
            (59.0, 5.0),
            (0, 5.0),
        ],
        96,
    )
    profile = [
        (0, 5.02),
        (49.6, 5.02),
        (51.2, 5.7),
        (51.9, 7.2),
        (61.8, 73.9),
        (64, 74.9),
        (65.3, 75.8),
        (66.9, 96),
        (66.6, 97.2),
        (65.8, 97.9),
        (61.8, 97.9),
        (60.9, 97.5),
        (60.4, 96.4),
        (59.0, 78.0),
        (46.0, 12.0),
        (0.0, 12.0),
    ]
    m.part("Saucer", foot, "Unglazed")
    m.part("Pot", lathe(profile, 96), "Clay")
    m.detail(
        "Bead",
        lathe([(64.96, 74.99), (65.75, 75.7), (65.95, 76.95), (65.3, 77.45), (64.1, 76.3)], 96),
        rolled,
    )
    for i in range(24):
        location = rot("z", i * 15) @ [63.35, 0.0, 64.0]
        m.collider(f"Rim{i}", location, [6.7, 17.62, 68.0], "Clay", angles=(0, 0, i * 15))
    m.collider("Foot", [0, 0, 1.6], [83.0, 83.0, 3.2], "Clay")
    m.convex_collider("Seat", disk(0, 0, 3.8, 62.8, 4.8), "Clay")


def soil(m, rng, side):
    m.material("Peat", rgb("3C2A1E"), 0.96, 0.0, 604, (0.68, 0.52), bounce=0.015)
    bank = lathe([(0.0, 12.15), (45.8, 12.15), (58.6, 77.0), (59.1, 86.0), (0.0, 86.0)], 72)
    x, y = -32.0, side * 24.0
    # The stick has been in place for a while. Model the surrounding potting
    # mix as four blocks with a free passage, and collect water under the surface.
    slot = box(x, y, 60.0, 7.7, 17.7, 60.0)
    m.part("Loam", bank - slot, "Peat")
    m.convex_collider("Base", disk(0, 0, 18.0, 52.0, 24.0), "Peat")
    core = disk(0, 0, 53.5, 59.94, 47.0)
    for i, sign in enumerate((-1, 1)):
        outer = box(x + sign * (3.85 + 51.0), 0.0, 53.5, 102.0, 124.0, 50.0)
        inner = box(x, y + sign * (8.85 + 51.0), 53.5, 7.7, 102.0, 50.0)
        m.convex_collider(f"Fill{i}", core ^ outer, "Peat")
        m.convex_collider(f"Strip{i}", core ^ inner, "Peat")
    clods = [[], [], [], [], []]
    for j in range(920):
        r = 58.8 * math.sqrt(rng.random())
        a = rng.random() * 2 * np.pi
        x, y = r * np.cos(a), r * np.sin(a)
        if abs(x + 32) < 4.2 and abs(abs(y) - 24) < 10.0:
            continue
        i = rng.choice(5, p=(0.35, 0.29, 0.17, 0.135, 0.055))
        size = rng.uniform(0.6, 2.35)
        if i == 4:
            size *= 0.69
        body = Manifold.sphere(1, 8).scale((1.15 * size, 0.75 * size, size * rng.uniform(0.32, 0.87)))
        body = body.rotate((rng.normal(0, 12), rng.normal(0, 8), rng.uniform(0, 360)))
        clods[i].append(body.translate((x, y, rng.uniform(85.63, 86.24))))
    for j, palette in enumerate(["36281E", "4E392B", "6D5141", "81583C", "DBCCAC"]):
        m.detail(f"Clods{j}", Manifold.compose(clods[j]), coat(m, "Clod" + str(j), palette, 0.91), angle=0)


def blade(length, breadth, rng):
    rise = rng.uniform(0.13, 0.27)
    arc = rng.uniform(0.28, 0.48)
    turn = rng.uniform(-0.2, 0.2)

    def curve(x, t, z):
        ridge = rise * t - arc * t**2.8
        veins = 0.016 * np.cos(29 * (t - 0.22 * abs(x))) * np.sin(np.pi * t) * abs(x)
        fold = -0.081 * x**2 - 0.018 * np.exp(-12 * x * x) + veins + turn * x * (t - 0.37)
        return np.stack([breadth * x * (0.95 + 0.15 * t), length * t, length * (ridge + fold) + z], axis=-1)

    slab = Manifold.sphere(1, 32).warp_batch(lambda p: curve(p[:, 0], 0.5 + 0.5 * p[:, 1], p[:, 2] * 0.265))
    u = np.linspace(0.018, 0.927, 12)
    midvein = tube(curve(np.zeros_like(u), u, 0.24), 0.25, steps=14, sides=6)
    return slab, midvein


def herb(m, rng, sign):
    leaves = [[] for _ in range(6)]
    stalks = []
    veins = []
    for i in range(8):
        a = i * 137.5 + 17 * sign
        d = rot("z", a)[:, 0]
        radius = rng.uniform(15, 29) if i < 6 else 8
        root = np.array([12.0, 0.0, 85.2]) + radius * 0.4 * d
        length = (i * 0.7 + 50 if i < 6 else 75) + rng.uniform(-8, 12)
        upper = root + radius * 0.67 * d + [0, 0, length]
        waist = 0.46 * root + 0.54 * upper - d * 2.5
        stalks.append(tube([root, waist, upper], 1.14, steps=8, sides=9))
        for k in range(3):
            t = 1.0 - k * 0.274
            where = root * (1.0 - t) + upper * t - d * 2.4 * np.sin(np.pi * t)
            for side in [-1, 1]:
                yaw = a + 90 * k + side * 87 + rng.uniform(-19, 19)
                R = rot("z", yaw) @ rot("x", rng.uniform(16, 52) - k * 12) @ rot("y", rng.normal(0, 9))
                size = rng.uniform(25.0, 33.0) * (0.8 if not k else 1.0)
                if R[0, 1] < -0.4 and where[0] < 12:
                    size *= 0.64
                leaf, vein = blade(size, rng.uniform(0.29, 0.43) * size, rng)

                def set_leaf(x):
                    matrix = np.column_stack([R, where])
                    return x.transform(matrix.tolist())

                leaves[int(rng.integers(2, 6) if not k else rng.integers(0, 4))].append(set_leaf(leaf))
                veins.append(set_leaf(vein))
    sprig = coat(m, "Sprig", "81A43C", 0.55)
    m.detail("Stalks", Manifold.compose(stalks), sprig)
    m.detail("LeafVeins", Manifold.compose(veins), coat(m, "Veins", "97BD52", 0.45))
    for i, v in enumerate(["365720", "467323", "548827", "65952C", "7BAE3D", "93B936"]):
        if leaves[i]:
            m.detail(
                "Basil" + str(i),
                Manifold.compose(leaves[i]),
                coat(m, "BasilLeaf" + str(i), v, 0.41),
                angle=65.0,
            )


def stake():
    m = Model("basil_stake", "Stake")
    m.material("Birch", rgb("DBB17D"), 0.56, 0.0, 601, (0.54, 0.4), bounce=0.015)
    m.material("Damp", rgb("774022"), 0.46, 0.0, 601)
    m.finish(["Birch", "Damp"], tile_mm=76, pattern="wood", seed=712)
    rng = np.random.default_rng(72)
    raw = face(0.0, 0.0, 0.0, 5.98, 15.98, 114.0, 7.5, 0.52)
    cut = np.linspace(-10.0, 10.0, 22)
    boundary = -15.0 + 1.4 * np.sin(0.61 * cut) + 1.1 * np.cos(0.39 * cut) + rng.normal(0, 0.76, len(cut))
    outline = [(-10.0, -60.0), (10.0, -60.0)] + list(zip(cut[::-1], boundary[::-1]))
    bottom = CrossSection([outline]).extrude(12.0).translate((0, 0, -6.0)).rotate((90, 0, 90))
    # Keep all wood above the soil identical, including its vertex normals and UVs.
    m.part("Wood", raw - bottom, "Birch")
    m.part("End", raw ^ bottom, "Birch")
    m.collider("Grip", [0.0, 0.0, 0.0], [5.98, 15.98, 114.0], "Birch")
    # Use one solid, mass and silhouette. Only the buried segment has a
    # different material binding and a thin layer of attached soil.
    colours = [coat(m, "Loam" + str(j), c, 0.72) for j, c in enumerate(("302117", "5E422B", "442D19"))]
    tip = m.geometry.GetPrimAtPath(m.root + "/Visuals/End")
    # A local material binding would take precedence over both variants.
    tip.RemoveProperty("material:binding")
    variants = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet("moisture")
    for state in ("dry", "damp"):
        moist = state == "damp"
        variants.AddVariant(state)
        variants.SetVariantSelection(state)
        with variants.GetVariantEditContext():
            finish = "/Looks/Damp" if moist else "/Looks/Birch"
            tip.CreateRelationship("material:binding", custom=False).SetTargets([m.root + finish])
            crumbs = [[], [], []]
            for j in range(275 if moist else 9):
                y = rng.uniform(-6.56, 6.56)
                z = rng.uniform(-53, -10)
                if z < -48 and abs(y) > 4.4:
                    continue
                r = rng.uniform(0.28, 1.53) if moist else rng.uniform(0.22, 0.77)
                x = rng.choice([-1, 1]) * 2.97
                fleck = (
                    Manifold.sphere(r, 8)
                    .scale((0.55, 1.0, rng.uniform(0.6, 1.22)))
                    .rotate((rng.uniform(-20, 20), 0.0, 0.0))
                )
                crumbs[j % 3].append(fleck.translate((x, y, z)))
            for i, mat in enumerate(colours):
                # Soil aggregates retain their faceted surface.
                m.detail(f"Soil{i}", Manifold.compose(crumbs[i]), mat, angle=0)
    variants.SetVariantSelection("dry")
    m.export(
        [
            "Unfinished 114 x 16 x 6 mm marker. Thin dirt deposits have negligible mass.",
            "Surface staining is pre-existing. No in-situ model of capillary uptake.",
        ],
        ["https://www.hortygirl.com/plant-care/how-do-i-know-when-to-water-my-plants/"],
    )


def cup():
    m = Model("celadon_cup", "Cup")
    m.material("Celadon", rgb("BDD0C8"), 0.235, 0.0, 2270, (0.64, 0.512), bounce=0.015)
    m.material("Porcelain", rgb("F4EFE0"), 0.23, 0.0, 2270)
    m.finish(["Celadon", "Porcelain"], tile_mm=41)
    sea = coat(m, "Gosun", "225555", 0.26)
    bottom = lathe(
        [
            (0, 0),
            (24.8, 0),
            (25.6, 0.4),
            (25.6, 1.3),
            (26.9, 1.8),
            (27.8, 3.1),
            (28, 5.0),
            (28, 54.2),
            (27.6, 55.23),
            (26.6, 55.95),
            (26.0, 56.0),
            (25.96, 50.0),
            (25.0, 3.2),
            (0, 3.2),
        ],
        96,
    )
    inside = lathe(
        [
            (0, 3.21),
            (24.99, 3.21),
            (25.95, 55.98),
            (25.7, 56.0),
            (24.5, 55.6),
            (24.0, 54.7),
            (24.0, 9.0),
            (23.5, 7.44),
            (22.4, 6.1),
            (19.5, 5.0),
            (0, 5.0),
        ],
        96,
    )
    m.part("Stoneware", bottom, "Celadon")
    m.part("Inside", inside, "Porcelain")
    for j, (z, h) in enumerate([(6.0, 1.9), (9.35, 0.75), (50.0, 0.8), (52.0, 1.5)]):
        m.detail(f"Tide{j}", lathe([(27.8, z), (28.045, z), (28.045, z + h), (27.8, z + h)], 96), sea)
    for i in range(24):
        centre = rot("z", i * 15.0) @ [26.0, 0.0, 28.725]
        m.collider(
            f"Wall{i}",
            centre,
            [4.0, 56.0 * math.tan(math.pi / 24), 54.55],
            "Celadon",
            angles=(0, 0, i * 15),
        )
    m.collider("Foot", [0, 0, 1.25], [35.0, 35.0, 2.5], "Celadon")
    m.convex_collider("Floor", disk(0, 0, 3.25, 28.0, 3.5), "Celadon")
    m.export(
        [
            "Small stoneware cup. Contact walls overlap at their edges to retain fluid.",
            "The foot carries the table load. Density and glaze friction are engineering estimates.",
        ],
        [],
    )


def build():
    for cultivar, side in [("sweet", 1), ("genovese", -1)]:
        m = Model("basil_planter/" + cultivar, "Basil")
        rng = np.random.default_rng(72 + 11 * side)
        clay(m)
        soil(m, rng, side)
        herb(m, rng, side)
        m.export(
            [
                "Small terracotta nursery pot and saucer with potting mix, density estimated.",
                "Foliage and perlite are surface details. A rigid well approximates compacted soil.",
                "The upper 9 mm below the soil surface is a receiver, not a porous-medium solver.",
            ],
            [],
        )
    cup()
    stake()


if __name__ == "__main__":
    build()
