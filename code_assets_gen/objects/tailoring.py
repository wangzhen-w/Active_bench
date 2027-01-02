"""Pressed wool coating, a partially unwound tape and tailor's chalk for a cutting table."""

from math import cos, pi
from pathlib import Path

from manifold3d import CrossSection, Manifold, Mesh64
from matplotlib import get_data_path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial import cKDTree

from code_assets_gen.curves import tube
from code_assets_gen.finishes.maps import gradients, noise
from .craft import ESTIMATES, annular_contacts, disk, rgb, smooth_turns
from .model import Model, box, plate, union


def herringbone(m):
    """Two-over-two broken twill. Reverse the diagonal after each strip of sixteen yarns."""
    # Each .75 mm yarn gets three texels across. Keep the wool dark and
    # mottled even when the floats are too fine to resolve at working distance.
    rng = np.random.default_rng(m.finish_seed)
    n = 1536
    v, u = np.indices((n, n), dtype=np.float32)
    warp, weft = (u//3).astype(int), (v//3).astype(int)
    direction = np.where(warp//16 % 2 == 0, 1, -1)
    over = (warp + direction*weft) % 4 < 2
    fibres = noise(rng, n, .8)
    shades = rng.normal(0., 3., (2, n//3))
    yarn = np.where(over, 43.+shades[0, warp], 20.+shades[1, weft])
    # Heathered wool contains small tufts of different coloured fibres.
    # Longer slubs follow either yarn while the spun-in flecks are irregular.
    flecks = np.maximum(0., noise(rng, n, (1.1, 2.7))-1.55)
    cloud = noise(rng, n, 12.)*6.5 + noise(rng, n, 4.4)*5.5
    lightness = yarn + 6*fibres + cloud + 30*flecks
    colour = lightness[:, :, None] + [-2., 0., 3.]
    for sigma, tint in (((5., 2.3), (66., 62., 53.)), ((2.1, 4.4), (44., 50., 57.)),
                        ((3.5, 3.), (51., 34., 24.))):
        slubs = np.clip(noise(rng, n, sigma) + .22*fibres - 1.76, 0., 1.)
        colour += slubs[:, :, None]*tint
    m.textures["basecolor_Wool.png"] = Image.fromarray(np.rint(colour).clip(0, 255).astype("uint8"))
    crown = np.where(over, u, v)
    nap = .225*np.cos((crown-1.)*2*pi/3) + .13*fibres + .68*flecks
    normal = np.dstack((gradients(nap), np.ones_like(u)))
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    m.textures["normal.png"] = Image.fromarray(np.rint(127.5*(1+normal)).astype("uint8"))


def cut_edge(m, rng):
    """Warps left at the cut, with a few threads curling onto the wood."""
    fringe = []
    for y in np.arange(-657., 657., .8):
        reach = rng.uniform(2., 8.) + 1.1*cos(.1*y)
        fibre = box(0., 0., 0., reach, .38, .23).rotate((0, 0, rng.uniform(-16., 16.)))
        fringe.append(fibre.translate((-309.-reach*.3, y, .6)))
    m.detail("Fringe", union(fringe), "Wool", angle=0)
    for i, y in enumerate(rng.uniform(-633., 633., 35)):
        dy = rng.uniform(-8., 8.)
        path = [(-308., y, .62), (-313., y+.1*dy, .52),
                (-317., y+.56*dy, .33), (rng.uniform(-326., -321.), y+dy, .28)]
        m.detail(f"Stray{i}", tube(path, .24, steps=12, sides=8), "Wool")


def turned_edge(m):
    """A narrow return along the back of the length, outside the flat cutting area."""
    # A loose curve at the fold and a lightly rippled lip. The dark red
    # and ecru yarns are a woven mill edge along the grain.
    def drape(points):
        x, y, z = points.T
        bulge = np.exp(-((x-295.)/9.)**2)
        z = z + bulge*(1.75 + .95*np.cos(y/57.))
        width = 6.*np.sin(y/65.) + 14.*np.sin(y/207.) + .8*np.sin(y/12.)
        return np.c_[x+(305.-x)*width/51., y, z]

    def strip(outline):
        raw = CrossSection([outline]).extrude(1290., 215).rotate((90, 0, 0))
        return raw.translate((0., 647., 0.)).warp_batch(drape).rotate((0, 0, .24))

    edge = [(254., 3.6), (277., 3.61), (286., 3.62), (292., 3.63), (296., 3.62),
            (300., 3.61), (304., 3.60)]
    face = edge + [(x, z+1.2) for x, z in reversed(edge)]
    m.part("Return", strip(face), "Wool", uv=lambda p: (p[:, :2]*[-1., 1.] + [610., 0.])/384.)
    for i, (x, width) in enumerate(((256., .9), (258., 2.7), (263., .76))):
        line = [(x, 4.8), (x+width, 4.8), (x+width, 4.84), (x, 4.84)]
        m.detail(f"Selvedge{i}", strip(line), "Wine" if i == 1 else "Ecru")
    m.detail("Roll", tube([(304., y, 3.7) for y in (-643., 647.)], 1.55, sides=16)
             .rotate((0, 0, .24)), "Wool")
    # Sectional boxes follow both the free edge and the raised crease.
    for i, y in enumerate(np.linspace(-589.25, 593.25, 12)):
        lip = drape(np.array([[254., y, 3.6]]))[0, 0]
        rise = 1.75 + .95*cos(y/57.)
        for name, x, z, width, height in (("Return", (lip+304.)/2, 4.2, 304.-lip, 1.2),
                                          ("Crease", 295., 4.8+rise/2, 15., rise)):
            a = np.radians(.24)
            centre = (x*np.cos(a)-y*np.sin(a), x*np.sin(a)+y*np.cos(a), z)
            m.collider(f"{name}{i}", centre, (width, 107.5, height), "Wool", angles=(0, 0, .24))


def chalk_line(m, rng):
    """A short unfinished sleeve curve away from the tool and fastener."""
    m.coating("Powder", rgb("a19888"), .98)
    t = np.linspace(0., 1., 171)
    curve = np.c_[12.+260.*t-103.*t**2, 452.-362.*t+13.*np.sin(t*pi)]
    fragments = []
    for a, b in zip(curve, curve[1:]):
        if rng.random() < .13:
            continue
        w = rng.uniform(.24, 1.12)
        xy = (a+b)/2 + rng.normal(0., .19, 2)
        phi = np.degrees(np.arctan2(*(b-a)[::-1]))
        mark = box(0, 0, 0, np.linalg.norm(b-a)*rng.uniform(.55, 1.1), w, .024)
        fragments.append(mark.rotate((0, 0, phi)).translate((*xy, 3.605)))
    m.detail("SleeveCurve", union(fragments), "Powder", angle=0)


def cloth():
    m = Model("folded_wool", "FoldedWool")
    m.material("Wool", rgb("222428"), .91, 0., 335., (.78, .61), .01)
    m.finish(["Wool"], tile_mm=384., pattern="linen")
    herringbone(m)
    m.coating("Ecru", rgb("86735b"), .9)
    m.coating("Wine", rgb("69353c"), .88)
    # A broad length folded back twice. The top ply is entirely flat under
    # the tools. Use a separate full bearing surface for each layer.
    for i, (x, y, w, d, angle) in enumerate(((0., 0., 618., 1320., 0.),
                                           (1., -2., 616., 1318., -.18),
                                           (0., 2., 610., 1310., .24))):
        ply = plate(x, y, .6+1.2*i, w, d, 1.2, 1.8, .38).rotate((0, 0, angle))

        def weave(p, layer=i):
            sign = -1. if layer == 1 else 1.
            return (p[:, :2]*[sign, 1.] + [616.*layer, 0.])/384.

        m.part(f"Ply{i}", ply, "Wool", uv=weave)
        m.collider(f"Ply{i}", (x, y, .6+1.2*i), (w-.5, d-.5, 1.2), "Wool", angles=(0, 0, angle))
    rng = np.random.default_rng(518)
    cut_edge(m, rng)
    turned_edge(m)
    chalk_line(m, rng)
    m.export(["Charcoal herringbone, three 1.2 mm pressed layers at about 402 g per square metre each.",
              "The folded length is a single resting rigid body. Local compression and unfolding are omitted.",
              "The return uses short contact sections. Loose fibres and chalk dust have no separate mass.",
              ESTIMATES], ["Roughness adapted from Rough Linen by colormass and Rico Cilliers, "
                           "CC0, https://polyhaven.com/a/rough_linen"])


def graduations():
    """Print the centimetres along the full tape, including its turns in the coil."""
    image = Image.new("RGB", (8192, 104), "#e1b956")
    draw = ImageDraw.Draw(image)
    path = Path(get_data_path()) / "fonts/ttf/DejaVuSans-Bold.ttf"
    fonts = [ImageFont.truetype(str(path), size) for size in (32, 29, 21)]
    for mm in range(10, 1500):
        x = round(mm*image.width/1500)
        length = 29 if mm%10 == 0 else 19 if mm%5 == 0 else 11
        width = 3 if mm%5 == 0 else 2
        ink = "#392b20" if mm%100 else "#943424"
        for k in (0, image.height-1):
            draw.line((x, k, x, abs(k-length)), fill=ink, width=width)
        if mm%10 == 0:
            font = fonts[len(str(mm//10))-1]
            draw.text((x, 52), str(mm//10), font=font, fill=ink, anchor="mm")
    return image


def tape():
    """Unroll a length of a metric tape, turning the free end flat against the wool."""
    m = Model("tailor_tape", "TailorTape")
    m.material("Ribbon", rgb("e1b956"), .62, 0., 1260., (.63, .51), .03)
    m.material("Brass", rgb("c9a065"), .28, .81, 8300., (.47, .34), .04)
    m.finish(["Brass"], tile_mm=52., pattern="brushed")
    m.finish(["Ribbon"], tile_mm=1500., pattern="ribbon", print_layer=True)
    m.textures["basecolor_Ribbon.png"] = graduations()
    # The ribbon follows a six-turn spiral and comes off tangent to it.
    theta = np.linspace(-12*pi, 0., 481)
    radius = np.linspace(28.7, 36.1, len(theta))
    coil = np.c_[radius*np.cos(theta), radius*np.sin(theta)]
    length = np.r_[0., np.linalg.norm(np.diff(coil, axis=0), axis=1).cumsum()]
    tail = np.linspace(0., 1490.-length[-1], 61)[1:]
    distance = np.r_[length, length[-1]+tail]
    twist = (pi/2)*np.clip((distance-length[-1]-20.)/110., 0., 1.)
    angle = np.r_[theta, np.zeros_like(tail)]
    radial = np.c_[np.cos(angle), np.sin(angle), np.zeros_like(angle)]
    across = np.cos(twist[:, None])*[0., 0., 1.] - np.sin(twist[:, None])*radial
    normal = np.cross(np.c_[-np.sin(angle), np.cos(angle), np.zeros_like(angle)], across)
    z = 8.5*np.cos(twist) + .27*np.sin(twist)
    centre = np.c_[np.vstack((coil, np.c_[np.full_like(tail, radius[-1]), tail])), z]
    corners = np.stack([centre+w*across+d*normal
                        for w, d in ((-8.5, -.27), (8.5, -.27), (8.5, .27), (-8.5, .27))], axis=1)
    points = corners.reshape(-1, 3)
    i = np.arange(len(points)-4)
    j = i+1-4*(i%4 == 3)
    cap = np.array([[0, 1, 2], [0, 2, 3]])
    faces = np.vstack((np.c_[i, j, i+4], np.c_[j, j+4, i+4], cap[:, ::-1], cap+len(points)-4))
    strip = Manifold(Mesh64(points, faces.astype(np.uint64)))
    # Reverse the transverse coordinate on the underside, so neither face
    # of the tape shows a mirrored scale.
    uv = np.c_[np.repeat(1.-distance/1500., 4), np.tile([0., 1., 0., 1.], len(distance))]
    vertices = cKDTree(points)
    m.part("Ribbon", strip, "Ribbon", uv=lambda p: uv[vertices.query(p)[1]])
    smooth_turns(m, "Ribbon")
    # Leave the centre clear and follow the twist down to the cutting surface.
    annular_contacts(m, "Coil", 28.7, 36., 0., 17., "Ribbon", n=24)
    for k in range(0, len(tail), 4):
        points = corners[len(coil)-1+k:len(coil)+4+k].reshape(-1, 3)
        m.convex_collider(f"Tail{k}", Manifold.hull_points(points), "Ribbon", cook_scale=16.)
    tab = plate(radius[-1], tail[-1]+5., .42, 17.4, 10., .84, .8, .22)
    m.part("Tab", tab, "Brass")
    m.convex_collider("Tab", tab, "Brass", cook_scale=12.)
    for i, offset in enumerate((-5., 5.)):
        m.detail(f"Crimp{i}", disk(radius[-1]+offset, tail[-1]+4., .85, 1.5, .2, 24), "Brass")
    m.export(["1.5 m vinyl coated tape, 17 mm wide, with a brass end tab. The other end is inside the coil.",
              "One rigid body in a relaxed coil. The scale follows arc length. The turns share an annular "
              "contact envelope. Unrolling and bending during use are not modelled.", ESTIMATES], [])


def chalk():
    m = Model("tailor_chalk", "TailorChalk")
    m.material("Chalk", rgb("e1d3bb"), .95, 0., 1680., (.72, .58), .02)
    m.finish(["Chalk"], tile_mm=36., pattern="felt")
    triangle = CrossSection([[(-18., -10.), (18., -10.), (0., 20.)]]).offset(6., circular_segments=36)
    blank = Manifold.batch_hull([triangle.extrude(1.).translate((0., 0., 2.7)),
                                 triangle.offset(-5.).extrude(6.)])
    grooves = union(plate(0., y, 6., 12.-.7*y, 1.8, 1.4, .87, .34) for y in (-4., 0., 4.))
    m.part("Chalk", blank-grooves, "Chalk")
    m.convex_collider("Chalk", blank, "Chalk")
    m.export(["Pressed clay marking chalk with three shallow thumb grooves and bevelled marking edges.",
              "The rounded triangular hull omits the shallow finger grooves.", ESTIMATES], [])


def build():
    cloth()
    tape()
    chalk()


if __name__ == "__main__":
    build()
