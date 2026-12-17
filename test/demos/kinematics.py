"""Sub-millimetre waypoint refinement on the benchmark's assembled cuRobo chains.

The demonstrations use a table-relative frame in mm. Joint commands are in radians.
The differentiable serial chain is built from the same joint frames and tool as
CuroboModel. It can also be sampled offline, without a scene cooker or CUDA.
"""

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


ARMS = {"L": "left_arm", "R": "right_arm", "C": "camera_arm"}
DOWN = np.diag([-1.0, 1.0, -1.0])
TABLE_HEIGHT = 765.0


def table(frame):
    pose = frame.copy()
    pose[:3, 3] *= 1000
    pose[2, 3] -= TABLE_HEIGHT
    return pose


def vertical(yaw):
    return Rotation.from_euler("z", yaw, degrees=True).as_matrix() @ DOWN


def pose(xyz, rot):
    goal = np.eye(4)
    goal[:3, :3] = rot
    goal[:3, 3] = xyz
    return goal


class Chain:
    def __init__(self, model, tool=None):
        self.home = model.home.copy()
        self.low = model.lower.copy()
        self.high = model.upper.copy()
        self.rate = np.array([model.by_name[n]["max_velocity"] for n in model.arm_names])
        a = model.root_world @ model.roots[model.chain[0]["parent"]]
        axes, fixed = [], []
        for joint in model.chain:
            a = a @ joint["a"]
            if joint["kind"] == "revolute":
                fixed.append(a)
                axes.append(joint["axis"])
                a = np.eye(4)
            a = a @ joint["b"]
        self.axes = np.array(axes)
        self.fixed = np.array(fixed)
        self.fixed[:, :3, 3] *= 1000
        self.fixed[0, 2, 3] -= TABLE_HEIGHT
        self.offset = a @ (model.tcp_in_planning_link if tool is None else tool)
        self.offset[:3, 3] *= 1000

    def frames(self, q):
        rot = Rotation.from_rotvec(self.axes * q[:, None]).as_matrix()
        tf = np.broadcast_to(np.eye(4), (len(q), 4, 4)).copy()
        tf[:, :3, :3] = rot
        links = self.fixed @ tf
        for i in range(1, len(links)):
            links[i] = links[i - 1] @ links[i]
        return links

    def fk(self, q):
        return self.frames(np.asarray(q))[-1] @ self.offset

    def refine(self, target, start):
        # World-frame residual in mm. The angular scale corresponds to the wrist length.
        q = np.clip(start, self.low, self.high)
        for _ in range(20):
            frames = self.frames(q)
            tcp = frames[-1] @ self.offset
            d = target[:3, 3] - tcp[:3, 3]
            w = Rotation.from_matrix(target[:3, :3] @ tcp[:3, :3].T).as_rotvec()
            if d @ d < 1e-8 and w @ w < 1e-12:
                return q
            z = (frames[:, :3, :3] @ self.axes[:, :, None]).squeeze(-1)
            j = np.column_stack((np.cross(z, tcp[:3, 3] - frames[:, :3, 3]), 150 * z)).T
            delta = np.linalg.solve(j.T @ j + 0.01 * np.eye(len(q)), j.T @ np.r_[d, 150 * w])
            q = np.clip(q + delta / max(1.0, np.max(np.abs(delta)) / 0.38), self.low, self.high)
        return None

    def solve(self, xyz, yaw=0, seed=None, rot=None, *, continuous=False):
        target = pose(xyz, vertical(yaw) if rot is None else rot)
        if seed is not None and (continuous or seed[1] > 0.2):
            q = self.refine(target, seed)
            if q is not None:
                return q
        phi = np.arctan2(xyz[1] - self.fixed[0, 1, 3], xyz[0] - self.fixed[0, 0, 3])
        guess = [phi, 2.16, 1.92, -1.31, 0.0, phi - np.deg2rad(yaw)]
        for start in (guess, [phi, 1.5, 1.25, -1.1, 0.0, 0.0], [phi, 1.8, 1.2, 1.0, 0.0, 1.8]):
            q = self.refine(target, start)
            if q is not None:
                return q

        def diff(q):
            tcp = self.fk(q)
            return np.r_[tcp[:3, 3] - xyz, 100 * (tcp[:3, :3] - target[:3, :3]).ravel()]

        fit = least_squares(
            diff,
            np.clip(guess, self.low, self.high),
            bounds=(self.low, self.high),
            max_nfev=100,
            ftol=1e-12,
            xtol=1e-12,
        )
        if np.linalg.norm(fit.fun) < 0.002:
            return fit.x
        raise ValueError(
            f"Unreachable TCP {np.round(xyz, 3)} at yaw {yaw:.2f} "
            f"(best fit {np.round(self.fk(fit.x)[:3, 3], 3)}, q {np.round(fit.x, 4)})"
        )


def chains(env, stage, arms):
    from pxr import UsdGeom

    models = {k: arms[v].model for k, v in ARMS.items()}
    cam = models["C"]
    lens = env.cameras.get_camera(stage, "cam_head").GetPrim()
    local = UsdGeom.XformCache().ComputeRelativeTransform(lens, stage.GetPrimAtPath(cam.tcp_body))[0]
    return {k: Chain(m, np.asarray(local).T if k == "C" else None) for k, m in models.items()}


def offline_chains():
    from pxr import Usd
    from env.environment import Environment

    env = Environment()
    stage = env.compose(Usd.Stage.CreateInMemory())
    arms = {v: env.create_motion(stage.GetDefaultPrim(), v) for v in ARMS.values()}
    return chains(env, stage, arms)
