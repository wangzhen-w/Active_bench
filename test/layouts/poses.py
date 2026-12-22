"""Compare authored and settled task poses independently of text, colors and scene IDs."""

import numpy as np
from scipy.spatial.transform import Rotation

from tasks.core.base_task import body_pose


def authored_poses(objects):
    """Read task rigid bodies from USD before physics, in the same convention as body_pose."""
    from pxr import Usd, UsdGeom, UsdPhysics

    cache = UsdGeom.XformCache()
    poses = {}
    for root in objects.values():
        for prim in Usd.PrimRange(root):
            if prim.HasAPI(UsdPhysics.RigidBodyAPI):
                poses[str(prim.GetPath())] = np.asarray(cache.GetLocalToWorldTransform(prim)).T
    if not poses:
        raise RuntimeError(f"No rigid bodies found in task objects {list(objects)}")
    return poses


def settled_poses(env):
    """Measure the task's rigid bodies after settling, excluding the robot and room."""
    poses = {}
    for path, body in env._sim.scene.rigid_objects.items():
        if path.split("/")[2] in env._task.objects:
            poses[path] = body_pose(body)
    if not poses:
        raise RuntimeError(f"No task rigid bodies found for {env.task_name}")
    return poses


def same_placement(a, b, *, position_mm=0.1):
    """Compare every rigid body, with a tighter position tolerance for solver noise by default."""
    if a.keys() != b.keys():
        return False
    for path, pose in a.items():
        other = b[path]
        if np.linalg.norm(pose[:3, 3] - other[:3, 3]) >= position_mm / 1000:
            return False
        turn = Rotation.from_matrix(pose[:3, :3].T @ other[:3, :3])
        if turn.magnitude() >= np.deg2rad(.1):
            return False
    return True
