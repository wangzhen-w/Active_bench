"""Check moving camera RGB and instance images against ray casts into the USB meshes."""

import argparse

import numpy as np
import trimesh

from env.simulation.runtime import application
from env.task_env import TaskEnv
from tasks.core.base_task import body_pose


def drive_mesh(stage):
    from pxr import UsdGeom

    meshes, lid_faces = [], []
    for prim in stage.GetPrimAtPath("/World/USBDrive/Visuals").GetChildren():
        geometry = UsdGeom.Mesh(prim)
        vertices = np.asarray(geometry.GetPointsAttr().Get())
        faces = np.asarray(geometry.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
        meshes.append(trimesh.Trimesh(vertices, faces, process=False))
        lid_faces.extend([prim.GetName() == "Lid"] * len(faces))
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
    orange = (r > 205) & (g - b > 35)
    assert orange.sum() > 100
    return iou, np.linalg.norm(centroid(lid) - centroid(actual)), np.linalg.norm(centroid(lid) - centroid(orange))


def check(env):
    obs, _ = env.reset(seed=0)
    mesh, labels = drive_mesh(env._stage)
    action = {name: np.clip(q, env.action_space[name].low, env.action_space[name].high)
              for name, q in obs["state"].items()}
    results = {name: [measure(env, obs, name, mesh, labels)] for name in ("cam_head", "cam_left_wrist")}
    for _ in range(6):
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
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu), TaskEnv("insert_usb", measure_visibility=True) as env:
        check(env)
