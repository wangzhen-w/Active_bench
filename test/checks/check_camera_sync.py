"""Check head and wrist RGB and instance images against ray casts into the USB meshes."""

import argparse

import numpy as np
import trimesh

from env.motion.motion import smoothstep
from env.robot.config import profile_path
from env.simulation.runtime import application
from env.task_env import TaskEnv
from scripts.episode_plan import add_robot_options
from tasks.core.base_task import body_pose


def drive_mesh(stage):
    from pxr import Usd, UsdGeom, UsdPhysics

    meshes, lid_faces = [], []
    drive = stage.GetPrimAtPath("/World/USBDrive")
    cache = UsdGeom.XformCache()
    # The lanyard lip, mould line and indicator surround occlude the bulk lid.
    # Include every visible mesh in the drive frame, with its own instance ID.
    for prim in Usd.PrimRange(drive):
        if not prim.IsA(UsdGeom.Mesh) or prim.HasAPI(UsdPhysics.CollisionAPI):
            continue
        geometry = UsdGeom.Mesh(prim)
        if geometry.ComputeVisibility() == UsdGeom.Tokens.invisible:
            continue
        vertices = np.asarray(geometry.GetPointsAttr().Get())
        faces = np.asarray(geometry.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        solid = trimesh.Trimesh(vertices, faces, process=False)
        solid.apply_transform(np.asarray(cache.ComputeRelativeTransform(prim, drive)[0]).T)
        meshes.append(solid)
        lid_faces.extend([prim.GetPath() == "/World/USBDrive/Visuals/Lid"] * len(faces))
    return trimesh.util.concatenate(meshes), np.asarray(lid_faces)


def centroid(mask):
    y, x = np.nonzero(mask)
    return np.array([x.mean(), y.mean()])


def measure(env, obs, name, mesh, lid_faces):
    view = obs["vision"][name]
    frame = env._cameras.annotators[name].get_data()
    labels = frame["info"]["idToLabels"]
    lid_id, = [int(i) for i, path in labels.items() if path == "/World/USBDrive/Visuals/Lid"]
    observed = frame["data"].squeeze() == lid_id
    y, x = np.nonzero(observed)
    assert len(x) > 100

    # Ray casts account for the lanyard hole and occlusion by the trim.
    height, width = observed.shape
    assert 10 <= x.min() and x.max() < width - 10
    assert 10 <= y.min() and y.max() < height - 10
    yy, xx = np.mgrid[y.min()-10:y.max()+11, x.min()-10:x.max()+11]
    pixels = np.column_stack((xx.ravel() + .5, yy.ravel() + .5, np.ones(yy.size)))
    drive_from_camera = np.linalg.solve(body_pose(env._task._drive), env._cameras.poses[name]())
    rays = pixels @ np.linalg.inv(view["intrinsics"]).T @ drive_from_camera[:3, :3].T
    origins = np.tile(drive_from_camera[:3, 3], (len(rays), 1))
    hits = mesh.ray.intersects_first(origins, rays)
    lid = ((hits >= 0) & lid_faces[hits]).reshape(yy.shape)
    actual = observed[yy, xx]
    iou = np.count_nonzero(lid & actual) / np.count_nonzero(lid | actual)

    r, g, b = view["rgb"][yy, xx].astype(float).transpose(2, 0, 1)
    # The oak grain is also warm in daylight. Only the moulding is saturated.
    orange = (r > 205) & (g - b > 35) & (r > 2 * b)
    assert orange.sum() > 100
    return iou, np.linalg.norm(centroid(lid) - centroid(actual)), np.linalg.norm(centroid(lid) - centroid(orange))


def check(env):
    # Keep the whole angled lid and its ten-pixel margin in both views.
    obs, _ = env.reset(seed=21)
    mesh, labels = drive_mesh(env._stage)
    action = {name: np.clip(q, env.action_space[name].low, env.action_space[name].high)
              for name, q in obs["state"].items()}
    piper = env.robot_profile.robots["left_arm"].type == "piper"
    if piper or env.robot_profile.fixed_camera is not None:
        # At home the fingers can hide the USB lid from the wrist or the fixed head.
        # Turn the arm outwards to give both cameras a clear view during the sweep.
        start = action["left_arm"]
        goal = np.array([.32 if piper else .38, 0., 0., 0., .40 if piper else 0., 0., .68])
        for frame in range(1, 26):
            action["left_arm"] = start + (goal - start) * smoothstep(frame / 22)
            obs, reward, terminated, truncated, info = env.step(action)
            assert not (reward or terminated or truncated or info)
    results = {name: [measure(env, obs, name, mesh, labels)] for name in ("cam_head", "cam_left_wrist")}
    for _ in range(6):
        if "camera_arm" in action:
            action["camera_arm"][0] += .013
        action["left_arm"][0] -= .008
        obs, reward, terminated, truncated, info = env.step(action)
        assert not (reward or terminated or truncated or info)
        for name in results:
            results[name].append(measure(env, obs, name, mesh, labels))
    for name, samples in results.items():
        iou, mask_error, rgb_error = np.array(samples).T
        print(f"{name}: min IoU {iou.min():.3f}, max centroid error in instance IDs {mask_error.max():.2f} px"
              f" and RGB {rgb_error.max():.2f} px", flush=True)
        assert iou.min() > .94 and mask_error.max() < .5 and rgb_error.max() < 1.8


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    add_robot_options(parser)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu), TaskEnv(
        "insert_usb", robot_config=profile_path(args.rig, args.robot), measure_visibility=True
    ) as env:
        check(env)
