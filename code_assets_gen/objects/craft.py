"""Shared fabrication details for small tabletop mechanisms and household objects."""

from math import cos, pi, sin
from pathlib import Path

import numpy as np
from manifold3d import CrossSection, FillRule, Manifold
from matplotlib import get_data_path
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from pxr import UsdGeom, Vt
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from .model import box, plate, union

ABS = ("https://eshop.ineos-styrolution.com/Product/Terluran_TERLURAN-GP-35_SKU300600120829.html"
       "?SKU=300600120829&SelectedRegion=Region_EMEA")
BEECH = "https://www.wood-database.com/european-beech/"
ALUMINIUM = "https://www.smithsadvanced.com/assets/pdf/6061-aluminium-plate.pdf"
STEEL = "https://otke-cdn.outokumpu.com/-/media/files/products/prodec/outokumpu_prodec_range_datasheet.pdf"
ESTIMATES = ("Original dimensions. Densities are nominal or estimated bulk values. "
             "Dry contact coefficients, restitution and damping are engineering estimates.")


def disk(x, y, z, radius, h, segments=64):
    return Manifold.cylinder(h, radius, circular_segments=segments, center=True).translate((x, y, z))


def lathe(profile, segments=80):
    """Turn a closed profile of (radius, height) around Z."""
    return CrossSection([profile], FillRule.EvenOdd).revolve(segments)


def smooth_turns(m, *names, angle=28):
    """Smooth shallow turns, leaving hard edges and the mass/collision meshes intact.

    Make one normal per triangle corner. Adjacent corners share a normal only
    across a shallow dihedral. Angle weighting keeps a lathe symmetric where
    triangulation density changes, for example where a sleeve meets a label.
    """
    missing = set(names)
    for path, (mesh, _, _) in m.parts.items():
        name = path.rsplit("/", 1)[-1]
        if name not in names:
            continue
        missing.discard(name)
        pairs = mesh.face_adjacency
        join = mesh.face_adjacency_angles < np.deg2rad(angle)
        if not join.any():
            continue
        pair = pairs[join]
        edge = mesh.face_adjacency_edges[join]
        indices = mesh.faces[pair]
        # Each shared edge connects two pairs of corners, one pair at each endpoint.
        corners = 3*pair[:, :, None] + (indices[:, :, :, None] == edge[:, None, None, :]).argmax(axis=2)
        links = (corners[:, 0].ravel(), corners[:, 1].ravel())
        n = mesh.faces.size
        graph = coo_matrix((np.ones(links[0].size), links), shape=(n, n))
        count, groups = connected_components(graph, directed=False)
        directions = np.zeros((count, 3))
        weighted = mesh.face_angles[:, :, None] * mesh.face_normals[:, None, :]
        np.add.at(directions, groups, weighted.reshape(-1, 3))
        length = np.linalg.norm(directions, axis=1)
        if np.any(length < 1e-12):
            raise ValueError(f"Degenerate corner normal at {path}")
        normals = (directions / length[:, None])[groups]
        surface = UsdGeom.Mesh.Get(m.geometry, path)
        surface.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals.astype("float32")))
        surface.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)
    if missing:
        raise ValueError(f"Unknown parts of {m.path}: {sorted(missing)}")


def wrap_grain(m, name, radius):
    """Continue a periodic texture around a Z-axis turned part, keeping planar end caps."""
    path = m.root + "/Visuals/" + name
    mesh, material, _ = m.parts[path]
    tile = m.tile_mm[material]
    repeats = max(1, round(2*pi*radius/tile))
    surface = UsdGeom.Mesh.Get(m.geometry, path)
    st = UsdGeom.PrimvarsAPI(surface).GetPrimvar("st")
    uv = np.array(st.Get()).reshape(-1, 3, 2)
    side = np.abs(mesh.face_normals[:, 2]) < .7
    x, y, z = mesh.triangles[side].transpose(2, 0, 1)
    # Unwrap within each face. An integral repeat count hides the seam at pi.
    uv[side, :, 0] = np.unwrap(np.arctan2(y, x), axis=1) * (repeats/(2*pi))
    uv[side, :, 1] = z*1000/tile
    st.Set(Vt.Vec2fArray.FromNumpy(uv.reshape(-1, 2)))


def inlay(m, name, substrate, base, mark, stencil, ink, group=""):
    """Replace a thin region with a surface decoration, preserving volume and mass."""
    if m.materials[base]["density_kg_m3"] != m.materials[ink]["density_kg_m3"]:
        raise ValueError(f"{mark} requires equal-density ink and substrate")
    detail, background = substrate.split(stencil)
    m.part(name, background, base, group)
    m.part(mark, detail, ink, group)


def text_solid(text, height, depth=.06):
    """Raised print centred on XY. Use the bundled DejaVu Sans outlines reproducibly."""
    font = Path(get_data_path()) / "fonts/ttf/DejaVuSans-Bold.ttf"
    path = TextPath((0., 0.), text, size=60, prop=FontProperties(fname=font))
    shape = CrossSection(path.to_polygons(), FillRule.EvenOdd)
    x0, y0, x1, y1 = shape.bounds()
    scale = height / (y1 - y0)
    return shape.translate((-(x0+x1)/2, -(y0+y1)/2)).scale((scale, scale)).extrude(depth)


def print_variants(m, key, substrate, marks, base, ink, *, wrap_radius=None):
    """Split a flush print layer once, so pigments on a curved surface share their boundary."""
    variants = m.geometry.GetDefaultPrim().GetVariantSets().AddVariantSet(key)
    for name, stencil in marks.items():
        variants.AddVariant(name)
        variants.SetVariantSelection(name)
        with variants.GetVariantEditContext():
            inlay(m, key+"Surface", substrate, base, key+"Print", stencil, ink)
            if wrap_radius:
                wrap_grain(m, key+"Surface", wrap_radius)
                smooth_turns(m, key+"Surface", key+"Print")


def front_print(text, height, center, depth=.06):
    """Text on a vertical surface facing -Y. Centre lies on the unprinted surface."""
    return text_solid(text, height, depth).rotate((90, 0, 0)).translate(center)


def rubber(m):
    m.material("Rubber", (.018, .022, .025), .71, 0., 1120, (.84, .65), .09)


def metal(m):
    m.material("Steel", (.56, .59, .62), .31, .96, 7900, (.38, .28))
    m.material("Aluminium", (.58, .62, .66), .36, .85, 2700, (.43, .32))


def ink(m):
    m.material("Carbon", (.009, .012, .015), .51, 0., 1200)
    m.material("Ivory", (.91, .866, .735), .54, 0., 1200)


def footpads(m, dx, dy, size=(18., 15., 2.)):
    """Bond four corner pads to a base that starts at size[2] above the table."""
    w, d, h = size
    for i, (x, y) in enumerate(((-dx, -dy), (-dx, dy), (dx, -dy), (dx, dy))):
        pad = plate(x, y, h/2, w, d, h, min(w, d)*.22, min(.3, h/4))
        m.part(f"Pad{i}", pad, "Rubber")
        m.convex_collider(f"Pad{i}", pad, "Rubber")


def slot_screws(points, radius=2.1):
    """Flush cross-recessed heads with a common cylindrical counterbore."""
    bore, heads = [], []
    for i, (x, y, z) in enumerate(points):
        blank = disk(x, y, z-.6, radius, 1.2, 28)
        cross = union((box(0, 0, 0, .62, radius*1.29, .96),
                       box(0, 0, 0, radius*1.29, .62, .96)))
        bore.append(blank)
        heads.append(blank - cross.rotate((0, 0, i*31 + 13)).translate((x, y, z)))
    return union(bore), union(heads)


def annular_contacts(m, name, inner, outer, low, high, material, *, n=20,
                     center=(0., 0., 0.), angles=(0., 0., 0.), group=""):
    """Segment a tube into convex radial sectors without closing the bore."""
    for i in range(n):
        points = [(r*cos(2*pi*j/n), r*sin(2*pi*j/n))
                  for r, j in ((inner, i), (outer, i), (outer, i+1), (inner, i+1))]
        wedge = CrossSection([points]).extrude(high-low).translate((0, 0, low))
        m.convex_collider(f"{name}{i}", wedge.rotate(angles).translate(center), material, group)
