"""Fixed overhead Gemini 345Lg. Dimensions in mm, +X forward at zero pitch."""

from pxr import Gf, Sdf, UsdGeom

from code_assets_gen.objects.model import face, plate, shaft, union
from code_assets_gen.pedestal import extrusion, mounts
from code_assets_gen.scene_models import StaticModel, cylinder
from env.paths import ASSETS

# Leave room for the rotating backplate and the Gemini rear cover at 60° down.
PIVOT_HEIGHT = 84  # Millimetres from the top of the extrusion.


def support(model):
    # Keep the two end plates and fasteners at constant thickness when cutting the post.
    anchors, holes = mounts(24, 32, 8, 8)
    model.part("Foot", plate(0, 0, 4, 64, 80, 8, 6, .6) - holes, "black")
    model.part("Anchors", anchors, "steel")
    model.box_collider("FootCollision", (0, 0, 4), (64, 80, 8), "black")
    post = UsdGeom.Xform.Define(model.geom, model.root + "/Post")
    post.AddTranslateOp().Set((0., 0., .008))
    # One metre long in the asset. Only this segment scales during assembly.
    column, covers = extrusion()
    for name, part, finish in (("Column", column, "metal"), ("SlotCovers", covers, "rubber")):
        model.part("Post/" + name, part.scale((40/104, 40/104, 1000/220)).translate((0, 0, 500)), finish)
    model.box_collider("Post/Collision", (0, 0, 500), (40, 40, 1000), "metal")

    head = UsdGeom.Xform.Define(model.geom, model.root + "/Head")
    head.AddTranslateOp().Set((0., 0., 1.008))
    cap = plate(0, 0, 4, 40, 40, 8, 5, .6)
    low, high = 4, PIVOT_HEIGHT + 8
    cheek = plate(0, 0, 0, 16, high - low, 6, 7, .4).rotate((90, 0, 0))
    cheeks = union(cheek.translate((0, y, (low + high) / 2)) for y in (-12, 12))
    axle = cylinder(0, 0, 0, 4, 30).rotate((90, 0, 0)).translate((0, 0, PIVOT_HEIGHT))
    model.part("Head/Fork", (cap + cheeks) - axle, "black")
    ends = union(cylinder(0, 0, 0, 6.5, 4, n).rotate((90, 0, 0)).translate((0, y, PIVOT_HEIGHT))
                 for y, n in ((17, 32), (-17, 6)))
    model.part("Head/Lock", axle + ends, "steel")
    model.box_collider("Head/CapCollision", (0, 0, 4), (40, 40, 8), "black")
    model.box_collider("Head/ForkCollision", (0, 0, (8 + high) / 2), (16, 38, high - 8), "black")


def cradle(model):
    pivot = UsdGeom.Xform.Define(model.geom, model.root + "/Head/Pivot")
    pivot.AddTranslateOp().Set((0., 0., .001 * PIVOT_HEIGHT))
    # The back face of the factory housing is 43.95 mm behind its front centre.
    # Match its rear M3 pattern, offset 1.5 mm from the housing centre line.
    bores, bolts = [], []
    for y in (-33, 30):
        for z in (-11, 11):
            bores.append(shaft(54, y, z, 1.6, 10))
            socket = cylinder(0, 0, 0, 1.4, 2, 6).rotate((0, 90, 0)).translate((47.5, y, z))
            bolts.append(shaft(56, y, z, 1.45, 12) + (shaft(48.5, y, z, 2.75, 3) - socket))
    back = face(54, -1.5, 0, 8, 78, 36, 4, .5) - union(bores)
    lug = plate(21, 0, 0, 58, 17, 18, 7, .5).rotate((90, 0, 0))
    bore = cylinder(0, 0, 0, 4.05, 20).rotate((90, 0, 0))
    model.part("Head/Pivot/Bracket", back + (lug - bore), "black")
    model.part("Head/Pivot/Screws", union(bolts), "steel")
    model.box_collider("Head/Pivot/LugCollision", (21, 0, 0), (58, 18, 17), "black")
    model.box_collider("Head/Pivot/PlateCollision", (54, -1.5, 0), (8, 78, 36), "black")


def build():
    model = StaticModel(
        ASSETS / "robot" / "camera_stand", "gemini_345lg", "CameraStand",
        dict(metal="satin_metal", black="charcoal_powder_coat", rubber="black_rubber", steel="satin_steel"),
        "Custom static 40 mm aluminium post and locked tilt bracket. Conservative boxes for the "
        "support, original Gemini housing colliders. Threads, wiring and compliance are omitted.")
    support(model)
    cradle(model)
    stage = model.save()
    root = stage.GetDefaultPrim()
    # Gemini factory camera_link bounds in mm are [-39.695, 4.255] along X
    # and [-106, 18] along Y. Use the same colour frame as the wrist bracket.
    link = Gf.Vec3d(.058 + .039695, .044, 0.)
    root.CreateAttribute("activeBench:reach", Sdf.ValueTypeNames.Double).Set(link[0] + .004255)
    frame = UsdGeom.Xform.Define(stage, model.root + "/Head/Pivot/Optics")
    frame.AddTranslateOp().Set(link + Gf.Vec3d(-.0003099, -.036, 0.))
    frame.AddRotateXYZOp().Set((90., 0., -90.))
    root.CreateRelationship("activeBench:mount").SetTargets([frame.GetPath()])
    body = UsdGeom.Xform.Define(stage, frame.GetPath().AppendPath("CameraHousings/gemini_345lg"))
    body.GetPrim().GetReferences().AddReference("../../camera/gemini_345lg/gemini_345lg.usdc")
    body.AddTransformOp().Set(Gf.Matrix4d(1).SetTranslate(link) * frame.GetLocalTransformation().GetInverse())
    stage.GetRootLayer().Save()


if __name__ == "__main__":
    build()
