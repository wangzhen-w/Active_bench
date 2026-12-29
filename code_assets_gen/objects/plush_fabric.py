"""Cut cloth in millimetres. Keep surface relief separate from the stuffed volume."""

from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from shutil import copyfile

import numpy as np
from pxr import Gf, Sdf, UsdGeom, UsdShade, Vt
from scipy.ndimage import map_coordinates
from scipy.spatial.transform import Rotation

from code_assets_gen.finishes.maps import gradients, noise, standardized
from .craft import rgb
from .surface import _png, colour_map


TILE = 64.
# Mean linear reflectance of the neutral 64 mm velboa sample. The original PNG
# was generated with OpenAI ImageGen for this asset. No photographed artwork is used.
GREY = np.array([.34006203, .32525661, .32954826])


def dye(colour):
    return Gf.Vec4f(*(rgb(colour)/GREY), 1.)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1.e-10)


@lru_cache(maxsize=1)
def minky():
    """Short, combed polyester pile with coarse whorls and individual fine fibres."""
    rng = np.random.default_rng(921)
    size = 512

    def field(sigma):
        return noise(rng, size, sigma)

    y, x = np.mgrid[:size, :size]
    angle = 1.12*field(15.) + .22*field(4.)
    seed = field(.51)
    strokes = sum(map_coordinates(seed, [y+t*np.sin(angle), x+t*np.cos(angle)],
                                  mode="grid-wrap", order=1) for t in np.linspace(-5., 5., 12))
    ends = standardized(strokes)
    locks = field(3.6)
    height = .38*ends + .28*field(.78) + .27*locks + .16*field(9.)
    shade = np.clip(.26*height + .048*field(15.), -.53, .54)
    normal = unit(np.dstack((gradients(height), np.ones_like(height))))
    # Knit jersey has alternating slants on either side of the centre of each wale.
    u = 2*np.pi*x/size
    v = 2*np.pi*y/size
    row = np.cos(30*v + 2.2*np.abs(np.sin(9*u)) + .12*locks)
    knit = .24*row - .17*np.cos(18*u) + .09*ends + .07*field(1.1)
    satin = .17*np.cos(120*u + .28*locks) + .075*ends
    return shade, knit, satin, _png(.5 + .5*normal), _png(.5 + .093*height)


def dress(model, kind, fabric):
    model.finish(fabric, tile_mm=TILE, pattern="felt", seed=921)
    pile, knit, satin, normal, roughness = minky()
    model.textures.update({"normal.png": normal, "roughness.png": roughness})
    # Preserve the swatch byte-for-byte. The same yarn is dyed by the UV texture
    # at runtime. The short pressed patches have a finer, less directional nap.
    target = model.path / "material" / "basecolor_Pile.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    copyfile(Path(__file__).with_name("plush_minky.png"), target)
    del model.textures[target.name]
    uv = UsdShade.Shader.Get(model.looks, "/Looks/Pile/diffuseColor")
    uv.GetInput("scale").Set(dye(fabric["Pile"]))
    for name, colour in fabric.items():
        if name == "Pile":
            continue
        field = pile
        if name == "Trim" and kind == "bear":
            field = knit
        if name in {"Floss", "Rose"}:
            field = satin
        model.textures[f"basecolor_{name}.png"] = colour_map(rgb(colour), field)


def nap(points, normals, uv, faces, count, rng):
    """Scatter tapered tufts on the cloth by area. Each root inherits the local grain."""
    a, b, c = points[faces].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(b-a, c-a), axis=1)
    area[np.minimum.reduce([a[:, 2], b[:, 2], c[:, 2]]) < 2.] = 0.
    tri = faces[rng.choice(len(faces), count, p=area/area.sum())]
    weights = rng.dirichlet(np.ones(3), count)[:, :, None]

    def sample(field):
        return (weights*field[tri]).sum(axis=1)

    n = unit(sample(normals))
    root = sample(points)
    grain = sample(uv)
    # Most of the fibre lies flat, in loose wavering locks brushed towards the hem.
    x, y, z = root.T
    comb = np.column_stack((.62*np.sin(.51*y+.21*z), .75*np.sin(.38*x+.42*z),
                            -.52 + .46*np.sin(.47*y+.34*x)))
    across = unit(np.cross(comb + rng.normal(0, .46, root.shape), n))
    down = np.cross(n, across)
    # Use three facets around a common tip. A single flat blade would show
    # black back faces in the silhouette, especially through a second pane.
    direction = unit(n + down*rng.uniform(.18, .77, (count, 1)))
    angle = np.arange(3)[:, None]*2*np.pi/3
    radial = across[:, None, :]*np.cos(angle) + down[:, None, :]*np.sin(angle)
    base = root[:, None, :] - .14*direction[:, None, :] + radial*rng.uniform(.052, .12, (count, 1, 1))
    tips = root + direction*rng.uniform(.58, 1.57, (count, 1))
    p = np.concatenate((base, tips[:, None, :]), axis=1)
    ns = np.concatenate((unit(direction[:, None, :] + .24*radial), direction[:, None, :]), axis=1)
    tex = grain[:, None, :] + np.array([[-.16, 0], [0, .16], [.16, 0], [0, -.92]])
    faces = 4*np.arange(count)[:, None] + np.array([0, 1, 3, 1, 2, 3, 2, 0, 3])
    return p.reshape(-1, 3), ns.reshape(-1, 3), tex.reshape(-1, 2), faces.reshape(-1, 3)


def join(panels):
    offsets = np.cumsum([0] + [len(p[0]) for p in panels[:-1]])
    points, normals, uv, faces = zip(*panels)
    return (np.concatenate(points), np.concatenate(normals), np.concatenate(uv),
            np.concatenate([f + start for f, start in zip(faces, offsets)]))


def signed_power(v, power):
    return np.sign(v) * np.abs(v)**power


class Cloth:
    """Parametric panels and embroidery collected into a single mesh per textile."""

    def __init__(self, shelf):
        self.shelf = shelf
        self.pieces = defaultdict(list)
        self.rng = np.random.default_rng(1308)

    def grid(self, material, points, *, patch=False):
        """U wraps around each ring or spans a patch. V runs from hem to crown."""
        rows, cols = points.shape[:2]
        if patch:
            du = np.gradient(points, axis=1)
        else:
            du = np.roll(points[:, :-1], -1, 1) - np.roll(points[:, :-1], 1, 1)
            du = np.concatenate((du, du[:, :1]), axis=1)
        normals = unit(np.cross(np.gradient(points, axis=0), du))
        for end, near in [(0, 1), (-1, -2)]:
            if np.linalg.norm(du[end]).max() < .0001:
                normals[end] = unit(normals[near, :-1].mean(axis=0))
        # A single strip has a seam at the back, where the texture is cut.
        # Use arc length at the widest ring for U and the mean meridian for V.
        width = np.linalg.norm(np.diff(points, axis=1), axis=-1).sum(axis=1).max()
        height = np.linalg.norm(np.diff(points, axis=0), axis=-1).mean(axis=1)
        u, v = np.meshgrid(np.linspace(0, width, cols), np.r_[0, np.cumsum(height)])
        uv = (points[..., 1:] if patch else np.dstack((u, v))) + self.rng.uniform(0, TILE, 2)
        starts = np.arange(rows*cols).reshape(rows, cols)[:-1, :-1].reshape(-1, 1)
        faces = (starts + np.array([0, cols, 1, 1, cols, cols+1])).reshape(-1, 3)
        points = points.reshape(-1, 3)
        p, q, r = points[faces].transpose(1, 0, 2)
        keep = np.linalg.norm(np.cross(q-p, r-p), axis=1) > .00001
        self.pieces[material].append((points, normals.reshape(-1, 3), uv.reshape(-1, 2), faces[keep]))

    def pad(self, mat, origin, radii, angles=(0, 0, 0), *, taper=0., shape=.94, warp=None, count=20):
        """A sewn insert with a rounded edge, an optional dart at the top and a local fit."""
        n = max(8, 2*(count//4)) if self.shelf else count
        a, b = np.meshgrid(np.linspace(-np.pi, np.pi, n+1), np.linspace(-np.pi/2, np.pi/2, n//2+1))
        z = signed_power(np.sin(b), shape)
        w = np.cos(b)**shape * (1-taper*z)
        p = np.stack((-np.cos(a)*w, np.sin(a)*w, z), axis=-1)*radii
        p = p @ Rotation.from_euler("xyz", angles, degrees=True).as_matrix().T + origin
        if warp is not None:
            warp(p)
        self.grid(mat, p)

    def thread(self, mat, path, radius, axis=(1, 0, 0)):
        """Sweep a satin stitch around a curved centreline. Taper both ends into the cloth."""
        path = np.asarray(path)
        tangent = unit(np.gradient(path, axis=0))
        left = unit(np.cross(tangent, axis))
        right = np.cross(tangent, left)
        a = np.linspace(-np.pi, np.pi, 6 if self.shelf else 10)[:, None]
        direction = left[:, None, :]*np.cos(a) - right[:, None, :]*np.sin(a)
        width = np.full(len(path), radius, dtype=float)
        width[[0, -1]] *= .18
        self.grid(mat, path[:, None, :] + width[:, None, None]*direction)

    def write(self, stage, scale):
        UsdGeom.Scope.Define(stage, "/Plush/Finish")
        for mat, panels in self.pieces.items():
            panel = join(panels)
            if not self.shelf and mat in {"Pile", "Patch"}:
                count = 11700 if mat == "Pile" else 1260
                panel = join([panel, nap(*panel, count, self.rng)])
            points, normals, uv, faces = panel
            mesh = UsdGeom.Mesh.Define(stage, "/Plush/Finish/"+mat)
            points[:, 2] = np.maximum(points[:, 2], 0.)
            xyz = Vt.Vec3fArray.FromNumpy((points*scale*.001).astype("float32"))
            mesh.CreatePointsAttr(xyz)
            mesh.CreateExtentAttr(mesh.ComputeExtent(xyz))
            mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(faces.ravel().astype("int32")))
            mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(faces), 3, "int32")))
            mesh.CreateSubdivisionSchemeAttr("none")
            mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals.astype("float32")))
            mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
            st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                        UsdGeom.Tokens.faceVarying)
            st.Set(Vt.Vec2fArray.FromNumpy((uv[faces].reshape(-1, 2)*scale/TILE).astype("float32")))
            binding = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
            binding.Bind(UsdShade.Material.Define(stage, "/Plush/Looks/"+mat))
