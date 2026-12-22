"""Check PhysX convex hull cooking for every registered task layout."""

import argparse

import numpy as np
from scipy.spatial import ConvexHull

from env.simulation.runtime import application
from tasks.registry import list_tasks, load_task
from test.layouts.bank import seeds_for


def changes(vertices, cooked):
    """Compare volumes and support planes in the mesh frame."""
    source = ConvexHull(vertices)
    result = ConvexHull(cooked)
    # Test normals from both hulls. Express displacement in fractions of
    # the original thickness along each normal so thin sheets stand out.
    directions = np.vstack((source.equations, result.equations))[:, :3].T
    before = source.points[source.vertices] @ directions
    after = result.points[result.vertices] @ directions
    shift = (after.max(axis=0) - before.max(axis=0)) / np.ptp(before, axis=0)
    return result.volume/source.volume, float(np.max(np.abs(shift)))


def spray_edge_loss_mm(vertices, cooked):
    """How far did the flat bearing edge recede at the rounded tip?"""
    mm = vertices * 1000
    # Each half-tip has two outer corners at each end of its roundover.
    # The 0.4 mm flat at the tip straddles the internal split at y=0.
    side = np.all(np.isclose(np.abs(mm), [147.2, 13., 8.], atol=.001), axis=1)
    end = np.all(np.isclose(np.abs(mm), [160., .2, 8.], atol=.001), axis=1)
    assert side.sum() == end.sum() == 2, "Missing spray bar contact edges"
    cooked_mm = cooked * 1000
    planes = ConvexHull(cooked_mm).equations
    radius_error = abs(160. - np.abs(cooked_mm[:, 0]).max())
    return float(max(radius_error, (mm[side | end] @ planes[:, :3].T + planes[:, 3]).max()))


def face_shift_mm(vertices, planes, basis):
    """Compare each PhysX face with the parallel supporting plane of the input solid."""
    normals = planes[:, :3]
    shift = (vertices @ normals.T).max(axis=0) + planes[:, 3]
    # USD uses row vectors. Express distances in the parent frame even
    # when a small bevel was cooked in enlarged mesh coordinates.
    lengths = np.linalg.norm(np.linalg.solve(basis, normals.T), axis=0)
    return float(np.max(np.abs(shift) / lengths) * 1000)


def cook(stage_id, path):
    from omni.physx import get_physx_cooking_interface
    from omni.physx.bindings._physx import PhysxCollisionRepresentationResult
    from pxr import PhysicsSchemaTools

    results = []

    def receive(status, convexes):
        if status == PhysxCollisionRepresentationResult.RESULT_VALID:
            for hull in convexes:
                vertices = np.array([tuple(p) for p in hull.vertices])
                planes = np.array([tuple(face.plane) for face in hull.polygons])
                results.append((vertices, planes))

    get_physx_cooking_interface().request_convex_collision_representation(
        stage_id=stage_id, collision_prim_id=PhysicsSchemaTools.sdfPathToInt(str(path)),
        run_asynchronously=False, on_result=receive,
    )
    assert len(results) == 1, f"Expected one convex hull for {path}, got {len(results)}"
    return results[0]


def check(name):
    from pxr import Usd, UsdGeom, UsdPhysics, UsdUtils

    task = load_task(name)
    cache = UsdUtils.StageCache.Get()
    seen = set()
    largest = 0.
    for seed in seeds_for(name):
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=seed)
        stage_id = cache.Insert(stage).ToLongInt()
        try:
            for root in task.objects.values():
                for prim in Usd.PrimRange(root):
                    if not prim.IsA(UsdGeom.Mesh) or not prim.HasAPI(UsdPhysics.CollisionAPI):
                        continue
                    if UsdPhysics.MeshCollisionAPI(prim).GetApproximationAttr().Get() != "convexHull":
                        continue
                    mesh = UsdGeom.Mesh(prim)
                    points = np.asarray(mesh.GetPointsAttr().Get())
                    basis = np.asarray(mesh.GetLocalTransformation())[:3, :3]
                    key = (points.tobytes(), basis.tobytes(),
                           np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).tobytes(),
                           np.asarray(mesh.GetFaceVertexCountsAttr().Get()).tobytes())
                    if key in seen:
                        continue
                    seen.add(key)
                    cooked, planes = cook(stage_id, prim.GetPath())
                    volume, shift = changes(points, cooked)
                    if name == "balance_scale" and (
                        str(prim.GetPath()).startswith(("/World/Scale/Weight/", "/World/Scale/RearWeight/"))
                        or prim.GetName() == "PanFloor"
                    ):
                        # A reduced hull can tilt the foot or lose a bevel.
                        error = face_shift_mm(points, planes, basis)
                        assert error < .04, (prim.GetPath(), "weight or pan face shift in mm", error)
                    if name == "complete_domino_chain" and prim.GetName() == "Tile":
                        # A misfitted face can leave a loaded finger clear of the
                        # visible tile. Stay within its contact prediction offset.
                        error = face_shift_mm(points, planes, basis)
                        assert error < .04, (prim.GetPath(), "tile face shift in mm", error)
                    if name == "clear_spray_arm" and prim.GetName() in (
                        "Spray", "SprayNearBack", "SprayFar", "SprayFarBack"
                    ):
                        # Losing one corner affects grip even with almost no volume loss.
                        loss = spray_edge_loss_mm(points, cooked)
                        assert loss < .05, (prim.GetPath(), "spray edge loss in mm", loss)
                    if name == "clear_spray_arm" and prim.GetName() == "Grip":
                        # The fingers hold a narrow flat between two long radiused edges.
                        error = face_shift_mm(points, planes, basis)
                        assert error < .05, (prim.GetPath(), "grip face shift in mm", error)
                    # Catch gross shape loss or an edge displaced by half a part.
                    # Assemblies with close fits need their own contact tests.
                    assert .5 < volume < 1.5 and shift < .5, (
                        name, seed, str(prim.GetPath()), "volume ratio", volume, "relative shift", shift)
                    largest = max(largest, shift)
        finally:
            cache.Erase(stage)
    print(name, len(seen), "convex meshes, max relative support shift", round(largest, 5), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", help="Task ID, core or all")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        for task_name in list_tasks(args.task) if args.task in ("core", "all") else [args.task]:
            check(task_name)
