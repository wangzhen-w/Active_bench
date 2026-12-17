"""Build the camera-arm riser. Nominal millimetres, centred on the mounting envelope."""

from manifold3d import CrossSection
from pxr import UsdGeom

from env.paths import ASSETS
from code_assets_gen.objects.craft import lathe
from code_assets_gen.objects.model import box, plate, union
from code_assets_gen.scene_models import StaticModel, cylinder


def fastener(length):
    """An M5 flat head seated 0.2 mm below its mounting face, with a recessed hex drive."""
    bolt = lathe([(0, -length), (2.5, -length), (2.5, -3.05), (5, -.55),
                  (4.65, -.2), (0, -.2)], 32)
    socket = cylinder(0, 0, -.9, 2.31, 2.6, 6)
    bore = lathe([(0, -length), (2.65, -length), (2.65, -2.9), (6, .45), (0, .45)], 32)
    return bolt - socket, bore


def mounts(x, y, z, length):
    bolt, bore = fastener(length)
    places = [(dx, dy, z) for dx in (-x, x) for dy in (-y, y)]
    return (union(bolt.translate(p) for p in places), union(bore.translate(p) for p in places))


def extrusion():
    """Hollow aluminium section with two covered T-slots on each face."""
    body = plate(0, 0, 0, 104, 104, 220, 16, .8) - plate(0, 0, 0, 66, 66, 222, 9)
    # Section in XY, with a chamfer on the two lips of each 8 mm opening.
    groove = CrossSection([[(-7, 42), (7, 42), (7, 47), (4, 47), (4, 51),
                            (6, 53), (-6, 53), (-4, 51), (-4, 47), (-7, 47)]])
    groove = groove.extrude(222).translate((0, 0, -111))
    strip = box(0, 48.7, 0, 7.8, 3.4, 220) + box(0, 46.4, 0, 10, 1.2, 220)

    def repeat(piece):
        return union(piece.translate((x, 0, 0)).rotate((0, 0, angle))
                     for x in (-22.5, 22.5) for angle in range(0, 360, 90))

    return body - repeat(groove), repeat(strip)


def build():
    model = StaticModel(
        ASSETS / "robot" / "pedestal", "pedestal", "Pedestal",
        dict(column="satin_metal", plates="charcoal_powder_coat", screws="satin_steel", seals="black_rubber"),
        "Custom 120 × 120 × 250 mm robot riser. The upper plate bolts into the extrusion. "
        "The table anchors terminate at the support plane. Threads and hidden joints are omitted. "
        "One static box uses the column finish for contact. The assembly scales to the mounted base.")
    # The head pattern clears the 80 mm-wide Piper foot. The lower anchors clear the corner radii.
    screws, holes = mounts(38.5, 46.5, 125, 27)
    anchors, seats = mounts(51.5, 51.5, -110, 15)
    column, covers = extrusion()
    model.part("Column", column - holes, "column")
    model.part("SlotCovers", covers, "seals")
    model.part("TopPlate", plate(0, 0, 117.5, 120, 120, 15, 10, 1.25) - holes, "plates")
    model.part("FootPlate", plate(0, 0, -117.5, 120, 120, 15, 10, 1.25) - seats, "plates")
    model.part("Fasteners", screws + anchors, "screws")
    root = model.geom.GetDefaultPrim()
    bounds = UsdGeom.BBoxCache(0, ["default"]).ComputeLocalBound(root).ComputeAlignedRange()
    model.box_collider("Collision", (0, 0, 0), bounds.GetSize() * 1000, "column")
    # Keep the hidden proxy in the default purpose used by the robot's support-height query.
    UsdGeom.Cube(root.GetChild("Collision")).GetPurposeAttr().Clear()
    model.save()


if __name__ == "__main__":
    build()
