"""Line-of-sight tests at a physical exposure, without requesting another observation."""

import numpy as np


def bounds_in_link(root):
    """Use one local box per collider. Thin rails stay separate from the space they enclose."""
    from pxr import UsdGeom, UsdPhysics, Usd

    cache = UsdGeom.XformCache()
    inverse = np.linalg.inv(np.asarray(cache.GetLocalToWorldTransform(root)).T)
    boxes = []
    prims = iter(Usd.PrimRange(root, Usd.TraverseInstanceProxies()))
    for prim in prims:
        if prim != root and prim.HasAPI(UsdPhysics.RigidBodyAPI):
            prims.PruneChildren()
            continue
        if not prim.HasAPI(UsdPhysics.CollisionAPI) or not UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr().Get():
            continue
        frame = inverse @ np.asarray(cache.GetLocalToWorldTransform(prim)).T
        if prim.IsA(UsdGeom.Mesh):
            points = np.asarray(UsdGeom.Mesh(prim).GetPointsAttr().Get())
            points = points @ frame[:3, :3].T + frame[:3, 3]
            low, high = points.min(axis=0), points.max(axis=0)
        else:
            extent = UsdGeom.Boundable(prim).ComputeExtent(0.)
            low, high = np.asarray(extent)
            centre = frame[:3, :3] @ ((low+high)*.5) + frame[:3, 3]
            size = abs(frame[:3, :3]) @ ((high-low)*.5)
            low, high = centre-size, centre+size
        boxes.append((low, high))
    return np.asarray(boxes)


def arm_bounds(stage, arms):
    """Read collider extents from authored links, not from the current policy's images."""
    parts = []
    for robot in arms.values():
        for index, path in enumerate(robot.root_physx_view.link_paths[0]):
            parts.append((robot, index, bounds_in_link(stage.GetPrimAtPath(path))))
    return parts


def arm_solids(parts):
    from env.motion.planning.robot_model import pose_matrix

    for robot, index, boxes in parts:
        state = robot.data.body_link_pose_w[0, index].detach().cpu().numpy()
        yield pose_matrix(state[:3], state[3:]), boxes


def sightlines(points, sources, solids):
    """Test segments between every point and source against the current rigid body poses."""
    visible = np.ones((len(points), len(sources)), dtype=bool)
    for pose, boxes in solids:
        a = (points - pose[:3, 3]) @ pose[:3, :3]
        b = (sources - pose[:3, 3]) @ pose[:3, :3]
        low = np.minimum(a.min(axis=0), b.min(axis=0))
        high = np.maximum(a.max(axis=0), b.max(axis=0))
        delta = b[None, :, :] - a[:, None, :]
        for corner, end in boxes:
            if np.any((low > end) | (high < corner)):
                continue
            # Slab intersection. If parallel, both ends must be inside the slab.
            enter = np.zeros(visible.shape)
            leave = np.ones(visible.shape)
            for axis in range(3):
                start = a[:, None, axis]
                d = delta[:, :, axis]
                parallel = abs(d) < 1.e-10
                denom = np.where(parallel, 1., d)
                u = (corner[axis] - start) / denom
                v = (end[axis] - start) / denom
                outside = (start < corner[axis]) | (start > end[axis])
                enter = np.maximum(enter, np.where(parallel, 0., np.minimum(u, v)))
                leave = np.minimum(leave, np.where(parallel, np.where(outside, -1., 1.), np.maximum(u, v)))
            visible &= enter > leave
    return visible
