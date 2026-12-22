"""Fabrication details and passive joints shared by the bench instruments.

Each moving link is a regular Model in its own subdirectory. The product's
object.usda only assembles those links and their mechanical constraints.
"""

from itertools import product
import math

from manifold3d import CrossSection, FillRule, Manifold
import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics

from env.paths import ASSETS
from .model import Model, box, plate, save_product, union

# Linear RGB. Coated aluminium retains the density of the metal underneath.
# Density references apply to the stock. Contact coefficients are estimates.
MATERIALS = {
    "Alloy": ((.53, .57, .60), .32, .92, 2700, (.42, .29)),
    "Cobalt": ((.023, .089, .286), .34, .61, 2700, (.45, .32)),
    "Slate": ((.256, .274, .295), .43, .05, 2700, (.46, .34)),
    "Indigo": ((.039, .052, .146), .36, .04, 2700, (.46, .34)),
    "Oxblood": ((.348, .032, .028), .29, .03, 2700, (.46, .34)),
    "Stone": ((.391, .348, .278), .44, .03, 2700, (.46, .34)),
    "Ultramarine": ((.025, .115, .385), .39, .05, 2700, (.46, .34)),
    "Iron": ((.058, .056, .055), .45, .08, 2700, (.46, .34)),
    "Charcoal": ((.036, .045, .055), .38, .34, 2700, (.45, .32)),
    "Steel": ((.43, .46, .49), .26, .96, 7850, (.39, .28)),
    "Brass": ((.78, .49, .17), .28, .93, 8530, (.35, .25)),
    "Rubber": ((.014, .017, .021), .74, .0, 1120, (.92, .72)),
    "Ochre": ((.98, .57, .09), .48, .0, 1040, (.47, .34)),
    "Amber": ((.93, .225, .019), .34, .0, 1040, (.47, .34)),
    "Ivory": ((.865, .818, .718), .42, .0, 1040, (.47, .34)),
    "Ink": ((.006, .011, .016), .41, .0, 1040, (.47, .34)),
    "Red": ((.85, .021, .009), .36, .0, 1040, (.47, .34)),
    "Green": ((.014, .49, .135), .44, .0, 1040, (.47, .34)),
}
STOCK = [
    "https://www.thyssenkrupp-materials.co.uk/technical-knowledge-hub/density-of-metal",
    "https://alloys.copper.org/alloy/C26000",
    "https://www.ensingerplastics.com/en-us/-/media/ensinger/files/document-teaser-files/brochures/shapes/engineering-plastics-manual-english.ashx#page=88",
]
NOTES = [
    "Original design. Metal dimensions include finish. Coloured mouldings and inlays use ABS.",
    "Rubber density, dry contact, damping, preload and restitution are engineering estimates.",
    "Roundovers, fine ribbing and print are simplified on the contact surfaces.",
]


def link(folder, name, materials, *, brushed=False):
    m = Model(f"{folder}/{name}", name)
    for mat in materials:
        m.material(mat, *MATERIALS[mat])
    # Keep the machining grain on exposed metal only. Enamel and injected
    # polymer retain their own texture even on a brushed instrument.
    paint = [s for s in materials if s in ("Slate", "Indigo", "Oxblood", "Stone", "Ultramarine", "Iron")]
    machined = [s for s in materials if s in ("Alloy", "Cobalt", "Charcoal", "Steel", "Brass")]
    polymer = [s for s in materials if s in ("Amber", "Ivory")]
    if paint:
        m.finish(paint, tile_mm=45, pattern="powder")
    if brushed and machined:
        m.finish(machined, tile_mm=43, pattern="brushed")
    if polymer:
        m.finish(polymer, tile_mm=31)
    return m


def disk(x, y, z, radius, height, segments=48):
    return Manifold.cylinder(height, radius, circular_segments=segments, center=True).translate((x, y, z))


def front(solid, x, y, z):
    """Set an XY drawing on a vertical face. Normal towards -Y, up along +Z."""
    return solid.rotate((90, 0, 0)).translate((x, y, z))


def label(text, height, thickness=.08):
    """Centred physical lettering in the XY plane, extruded along +Z."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    letters = TextPath((0, 0), str(text), 100, prop=FontProperties(family="DejaVu Sans", weight="bold"))
    lo, hi = letters.get_extents().get_points()
    paths = [(p - (lo+hi)/2) * height/(hi-lo)[1] for p in letters.to_polygons()]
    return CrossSection(paths, FillRule.EvenOdd).extrude(thickness)


def prism(m, name, center, size, mat, radius=0, bevel=0, *, contact_offset_mm=.04):
    """Visible rectangular part with a separate box collider."""
    shape = plate(*center, *size, radius, bevel) if radius else box(*center, *size)
    m.part(name, shape, mat)
    m.collider(name, center, size, mat, contact_offset_mm=contact_offset_mm)


def footplate(m, length, depth, height, material, x=0, y=0):
    """Metal plate with anti-slip feet. Z=0 at the feet, Z=height on the deck."""
    pads = []
    for i, (sx, sy) in enumerate(product((-1, 1), repeat=2)):
        px, py = x+sx*(length/2-15), y+sy*(depth/2-13)
        pads.append(plate(px, py, 2, 22, 15, 4, 4, .6))
        m.collider(f"Pad{i}", (px, py, 2), (20, 14, 4), "Rubber")
    m.part("RubberFeet", union(pads), "Rubber")
    deck = plate(x, y, (4+height)/2, length, depth, height-4, 8, .9)
    m.part("Deck", deck, material)
    m.convex_collider("Deck", deck, material)


def bolts(m, name, locations, *, facing=False):
    """Socket-head fasteners, with the underside touching the given face."""
    fastener = disk(0, 0, .75, 3.35, 1.5) - disk(0, 0, 1.5, 1.58, 1.9, 6)
    if facing:
        fastener = front(fastener, 0, 0, 0)
    m.part(name, union(fastener.translate(pt) for pt in locations), "Steel")


class Assembly:
    def __init__(self, folder, name):
        self.directory = ASSETS / "object" / folder
        self.stage = Usd.Stage.CreateNew(str(self.directory / "object.usda"))
        self.root = UsdGeom.Xform.Define(self.stage, "/" + name).GetPrim()
        self.stage.SetDefaultPrim(self.root)
        UsdGeom.SetStageMetersPerUnit(self.stage, 1.)
        UsdGeom.SetStageUpAxis(self.stage, UsdGeom.Tokens.z)
        UsdPhysics.SetStageKilogramsPerUnit(self.stage, 1.)

    def body(self, name, xyz=(0, 0, 0), source=None):
        path = self.root.GetPath().AppendChild(name)
        body = UsdGeom.Xform.Define(self.stage, path).GetPrim()
        body.GetReferences().SetReferences([Sdf.Reference(f"./{source or name}/object.usda")])
        if not body.HasAPI(UsdPhysics.RigidBodyAPI):
            raise ValueError(f"Missing rigid link at {path}")
        UsdGeom.XformCommonAPI(body).SetTranslate(Gf.Vec3d(*(np.array(xyz)*.001)))
        return body

    def bearing(self, name, parent, child, axis, pivot, limits, *, angular=False,
                damping, stiffness=0., max_force=None, target=0.):
        """Prismatic / revolute passive joint. Linear lengths in mm, angles in degrees.

        The child origin lies on its axis. Gains are specified in SI per metre
        or per radian, then converted to USD units. A zero-stiffness, limited
        damper approximates dry guide resistance at ordinary operating speeds.
        """
        cls = UsdPhysics.RevoluteJoint if angular else UsdPhysics.PrismaticJoint
        length = 1. if angular else .001
        gain = math.pi/180 if angular else 1.
        joint = cls.Define(self.stage, self.root.GetPath().AppendChild(name))
        joint.CreateBody0Rel().SetTargets([parent.GetPath()])
        joint.CreateBody1Rel().SetTargets([child.GetPath()])
        joint.CreateLocalPos0Attr(Gf.Vec3f(*(np.array(pivot)*.001)))
        joint.CreateAxisAttr(axis)
        joint.CreateLowerLimitAttr(limits[0]*length)
        joint.CreateUpperLimitAttr(limits[1]*length)
        joint.CreateCollisionEnabledAttr(False)
        drive = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "angular" if angular else "linear")
        drive.CreateTypeAttr("force")
        drive.CreateTargetPositionAttr(target*length)
        drive.CreateStiffnessAttr(stiffness*gain)
        drive.CreateDampingAttr(damping*gain)
        if max_force is not None:
            drive.CreateMaxForceAttr(max_force)

    def save(self, notes, references):
        links = [p.GetName() for p in self.root.GetChildren() if p.HasAPI(UsdPhysics.RigidBodyAPI)]
        save_product(self.stage, self.directory, notes + NOTES, references + STOCK, {"links": links})
