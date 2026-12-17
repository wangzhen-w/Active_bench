"""Render the unmodified reset observations, then take illustrative views with the same lens."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
import yaml

from env.simulation.runtime import application
from env.task_env import TaskEnv
from tasks.core.base_task import body_pose, local_frame
from tasks.registry import list_tasks


def body(env, name):
    return env._sim.scene.rigid_objects["/World/" + name]


def position(env, name, frame, xyz_mm, rotation=None):
    """Pose a demonstration fixture on the live stage. This is never a policy action."""
    item = body(env, name)
    pose = item.data.root_link_pose_w.clone()
    pose[0, :3] = pose.new_tensor(frame[:3, 3] + frame[:3, :3] @ np.asarray(xyz_mm) * .001)
    if rotation is not None:
        q = Rotation.from_matrix(frame[:3, :3] @ rotation).as_quat()
        pose[0, 3:] = pose.new_tensor(q[[3, 0, 1, 2]])
    item.write_root_link_pose_to_sim(pose)
    item.write_root_velocity_to_sim(pose.new_zeros((1, 6)))


def arrange(env, event):
    """Show a state that cannot be seen on reset. Keep the same objects and their variants."""
    sim = env._sim
    if event == "drawer":
        frame = body_pose(body(env, "Chest/Frame"))
        for name in ("Chest/Drawer", "TinA", "TinB", "TinC"):
            old = np.linalg.solve(frame, body_pose(body(env, name)))
            position(env, name, frame, old[:3, 3]*1000 + (0, -120, 0))
    elif event == "case":
        pivot = local_frame(env._task.objects["Case"], "Pivot")[:3, 3]*1000
        turn = Rotation.from_euler("y", 101., degrees=True).as_matrix()
        position(env, "Lid", body_pose(body(env, "Case")), pivot-turn@pivot, turn)
    elif event == "gate":
        deck = body_pose(body(env, "Run"))
        gate = np.linalg.solve(deck, body_pose(body(env, "Gate")))
        position(env, "Gate", deck, gate[:3, 3]*1000+(0, 23., 0))
        for _ in range(round(5/sim.settings.dt)):
            sim.step(render=False)
            ball = np.linalg.solve(body_pose(body(env, "Run")), body_pose(body(env, "Marble")))
            # The louvres are skewed. At ball height the sight line intersects x = +3 mm.
            if .001 < ball[0, 3] < .004:
                print("Window position (mm)", ball[:3, 3]*1000, flush=True)
                return
        raise RuntimeError("Marble did not cross the inspection window.")
    elif event == "poise":
        position(env, "Scale/Poise", body_pose(body(env, "Scale/Beam")), (103, 0, -17))
        for _ in range(round(1.35/sim.settings.dt)):
            sim.step(render=False)
        return
    else:
        raise ValueError(event)
    for _ in range(40):
        sim.step(render=False)


def view_pose(env, shot):
    """Camera axes in USD are +X right, +Y up, -Z forward. Inputs use product-local mm."""
    frame = body_pose(body(env, shot["anchor"]))
    z = np.asarray(shot["offset"], dtype=float)
    eye = np.asarray(shot["target"]) + z
    z /= np.linalg.norm(z)
    x = np.cross(shot.get("up", [0, 0, 1]), z)
    if np.linalg.norm(x) < 1e-6:
        raise ValueError(f"Provide an up direction for {shot}")
    x /= np.linalg.norm(x)
    pose = np.eye(4)
    pose[:3, :3] = np.stack((x, np.cross(z, x), z), axis=1)
    pose[:3, 3] = eye * .001
    return frame @ pose


def aim(env, pose):
    from pxr import Gf, Usd, UsdGeom

    stage = env._stage
    lens = env._env.cameras.get_camera(stage, "cam_head")
    # Isolate posing to the disposable session layer after all native observations have been saved.
    with Usd.EditContext(stage, stage.GetSessionLayer()):
        xf = UsdGeom.Xformable(lens.GetPrim())
        xf.MakeMatrixXform().Set(Gf.Matrix4d(pose.T.tolist()))
        xf.SetResetXformStack(True)
        actual = np.asarray(xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())).T
        np.testing.assert_allclose(actual, pose, atol=1e-7)
    for _ in range(20):
        env._sim.render()
    return env._cameras.sensors["cam_head"].get_rgb()


def save(folder, name, rgb):
    image = np.asarray(rgb)
    if image.shape != (480, 640, 3) or image.dtype != np.uint8:
        raise ValueError((image.shape, image.dtype))
    Image.fromarray(image).save(folder / f"{name}.png")


def render(output, name, spec):
    path = output / name
    path.mkdir(parents=True, exist_ok=True)
    with TaskEnv(name) as env:
        seed = spec["seed"]
        assert seed in env.config.evaluation_seeds
        obs, info = env.reset(seed=seed)
        assert not info and env.observation_space.contains(obs)
        record = dict(task=name, seed=seed, title=spec["title"], instruction=obs["instruction"],
                      kind=env.config.cue.kind, scene=env.scene, cameras={}, shots=[])
        for channel, data in obs["vision"].items():
            save(path, channel, data["rgb"])
            pose = env._cameras.poses[channel]() @ np.diag([1., -1., -1., 1.])
            record["cameras"][channel] = {"intrinsics": data["intrinsics"].tolist(),
                                          "world_from_lens_usd": pose.tolist()}
        state = None
        for i, shot in enumerate(spec["shots"], 1):
            if shot.get("event"):
                state = shot["event"]
                if i > 1:
                    # Leave the previous close-up before the fixture moves, clearing temporal history.
                    aim(env, np.asarray(record["cameras"]["cam_head"]["world_from_lens_usd"]))
                arrange(env, state)
            pose = view_pose(env, shot)
            save(path, f"cue_{i}", aim(env, pose))
            record["shots"].append(dict(file=f"cue_{i}.png", caption=shot["caption"],
                                        state=state, world_from_lens_usd=pose.tolist()))
        (path / "views.json").write_text(json.dumps(record, indent=2, ensure_ascii=False, allow_nan=False)+"\n")
        print("Rendered", name, seed, len(record["shots"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("tasks", nargs="*")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    views = yaml.safe_load(Path(__file__).with_name("task_views.yaml").read_text())
    with application(args.renderer_gpu):
        for task in args.tasks or list_tasks():
            render(args.output, task, views[task])
