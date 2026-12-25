"""Scripted, privileged demonstrations. Only motor commands are sent to the simulator."""

import json
from collections import deque

import numpy as np
from scipy.spatial.transform import Rotation

from env.motion.motion import smoothstep
from tasks.core.base_task import body_pose
from test.demos.kinematics import ARMS, chains, pose, table, vertical
from test.demos.views import load_views, move


def serial(item):
    if isinstance(item, np.ndarray):
        return item.tolist()
    if isinstance(item, np.generic):
        return item.item()
    raise TypeError(type(item))


class EpisodeEnded(Exception):
    pass


class Pilot:
    """Drive the active episode in table-relative millimetres, degrees and seconds."""

    vertical = staticmethod(vertical)

    @staticmethod
    def rotation(axis, degrees):
        return Rotation.from_euler(axis, degrees, degrees=True).as_matrix()

    def __init__(self, env, obs, record=None, verbose=True):
        self.env = env
        self.dt = env.dt
        self.obs = obs
        self.chains = chains(env._env, env._stage, env._arms)
        self.record = record
        self.verbose = verbose
        self.last = {k: arm.model.home.copy() for k, arm in env._arms.items()}
        for side in ("L", "R"):
            self.last[ARMS[side]] = np.r_[self.last[ARMS[side]], 0.0]
        self.history = []
        self.notes = []
        self.info = None
        self.views = load_views(env.task_name, env._task.seed, self.chains["C"])
        self.view_starts = []
        self.tracking = deque()
        self.capture()

    def capture(self):
        if self.record:
            self.record(self.obs, self)

    def rgb(self, camera):
        """Read the same onboard frame in filming and physics-only rehearsals."""
        obs = self.obs if "vision" in self.obs else self.env.snapshot()
        return obs["vision"][camera]["rgb"]

    def pose(self, name):
        name = name if name.startswith("/") else "/World/" + name
        return table(body_pose(self.env._sim.scene.rigid_objects[name]))

    def tcp(self, side):
        return table(self.env._arms[ARMS[side]].tcp_pose())

    def fingers(self, side):
        return self.env._arms[ARMS[side]].gripper_positions() * 1000

    def current(self, side):
        return self.last[ARMS[side]]

    def mark(self, tag):
        n = len(self.history)
        self.notes.append((n, tag))
        if self.record:
            self.record.mark(self, n)
        if self.verbose:

            def fmt(p):
                angles = Rotation.from_matrix(p[:3, :3]).as_euler("xyz", degrees=True)
                return np.round(np.r_[p[:3, 3], angles], 3).tolist()

            bodies = {k.removeprefix("/World/"): fmt(self.pose(k)) for k in self.env._sim.scene.rigid_objects}
            hands = {k: fmt(self.tcp(k)) + list(self.fingers(k).round(3)) for k in ("L", "R")}
            print(
                "MARK",
                n,
                tag,
                json.dumps(
                    dict(hands=hands, poses=bodies, metrics=self.env._task.outcome.metrics),
                    default=serial,
                    ensure_ascii=False,
                ),
                flush=True,
            )

    def look(self, tag):
        """Run a named head movement, optionally tracking during the following hand motion."""
        self.view_starts.append((len(self.history), tag))
        move(self, self.views[tag])

    def step(self, **updates):
        if self.tracking and "C" not in updates:
            updates["C"] = self.tracking.popleft()
        target = self.last.copy()
        for side, value in updates.items():
            target[ARMS[side]] = np.asarray(value, dtype=float).copy()
        self.last = target
        self.history.append(np.concatenate([target[k] for k in ARMS.values()]))
        self.obs, _, done, truncated, info = self.env.step(target)
        self.capture()
        if done or truncated:
            self.info = info
            self.mark("terminated")
            raise EpisodeEnded

    def hold(self, seconds, tag=""):
        for _ in range(round(seconds / self.dt)):
            self.step()
        if tag:
            self.mark(tag)

    def joint(self, side, goal, t=1.0, wait=0.12, tag=""):
        self.interpolate({side: np.asarray(goal, dtype=float)}, t=t, wait=wait, tag=tag)

    def interpolate(self, goals, *, t, wait, tag):
        starts = {k: self.current(k) for k in goals}
        for side, goal in goals.items():
            speed = self.chains[side].rate
            if side != "C":
                speed = np.r_[speed, 0.053 / 0.044]
            delta = abs(goal - starts[side])
            t = max(t, 1.52 * np.max(delta / speed), 0.82 * np.max(delta[:6]))
        n = max(1, int(np.ceil(t / self.dt - 1e-6)))
        for u in smoothstep(np.arange(1, n + 1) / n):
            self.step(**{k: starts[k] + (v - starts[k]) * u for k, v in goals.items()})
        self.hold(wait, tag)

    def home(self, side, t=2.0, wait=0.1, tag=""):
        q = self.chains[side].home
        self.joint(side, q if side == "C" else np.r_[q, 0.0], t=t, wait=wait, tag=tag or side + " home")

    def grip(self, side, gap, t=0.4, wait=0.16, tag=""):
        self.joint(side, np.r_[self.current(side)[:6], gap / 88], t, wait, tag or f"{side} grip {gap:.2f}")

    def move(self, side, xyz, yaw=0, gap=None, t=1.0, wait=0.12, linear=False, rot=None, tag=""):
        chain = self.chains[side]
        a = self.current(side)
        start = chain.fk(a[:6])
        goal = pose(xyz, vertical(yaw) if rot is None else rot)
        width = a[6] if gap is None else gap / 88
        q = chain.solve(xyz, yaw, a[:6], rot)
        tag = tag or f"{side} move {np.round(xyz, 1).tolist()}"
        if not linear:
            self.joint(side, np.r_[q, width], t, wait, tag)
            return
        rotation = Rotation.from_matrix(start[:3, :3].T @ goal[:3, :3]).as_rotvec()
        t = max(t, abs(width - a[6]) * 1.27, np.max(abs(q - a[:6])) * 0.82)
        n = max(1, int(np.ceil(t / self.dt - 1e-6)))
        prev = a[:6]
        points = []
        for u in smoothstep(np.arange(1, n + 1) / n):
            loc = start[:3, 3] + (goal[:3, 3] - start[:3, 3]) * u
            ori = start[:3, :3] @ Rotation.from_rotvec(rotation * u).as_matrix()
            solved = chain.solve(loc, yaw, prev, ori, continuous=True)
            if np.max(abs(solved - prev)) > 0.28:
                raise ValueError(f"IK branch change at {loc} in {tag}")
            points.append(np.r_[solved, a[6] + (width - a[6]) * u])
            prev = solved
        for target in points:
            self.step(**{side: target})
        self.hold(wait, tag)

    def pair(self, left, right, *, t, tag, wait=.12):
        """Translate both TCPs on a common clock, preserving grip and orientation."""
        ends = {"L": np.asarray(left), "R": np.asarray(right)}
        start = {k: self.chains[k].fk(self.current(k)[:6]) for k in ends}
        n = max(1, round(t / self.dt))
        for u in smoothstep(np.arange(1, n + 1) / n):
            goals = {}
            for k, end in ends.items():
                xyz = (1-u)*start[k][:3, 3] + u*end
                previous = self.current(k)
                q = self.chains[k].solve(xyz, seed=previous[:6], rot=start[k][:3, :3], continuous=True)
                if np.any(abs(q-previous[:6]) > self.dt*self.chains[k].rate):
                    raise ValueError(f"Joint speed limit for {k} at {xyz} in {tag}")
                goals[k] = np.r_[q, previous[6]]
            self.step(**goals)
        self.hold(wait, tag)

    def fixture(self, name, frame):
        """Transform a fixture's local reference in metres to a table pose in millimetres."""
        local = frame.copy()
        local[:3, 3] *= 1000
        return self.pose(name) @ local

    def pick(self, side, item, offset, rot, opening, pinch, high, *, lift_view=None):
        """Approach from above and close the opposing pads before starting the lift."""
        xyz = self.pose(item)[:3, 3] + offset
        above = (*xyz[:2], high)
        self.move(side, above, rot=rot, gap=opening, t=2.52, wait=0.16, tag="approach " + item)
        self.move(side, xyz, rot=rot, linear=True, t=1.0, wait=0.2, tag="descend " + item)
        self.grip(side, pinch, t=0.4, wait=0.16, tag="grasp " + item)
        if lift_view:
            self.look(lift_view)
        self.move(side, above, rot=rot, linear=True, t=1.12, wait=0.16, tag="lift " + item)

    def transfer(self, item, station, frame, *, height, opening, pinch, high, drop, side="L", tilt=0., yaw=0.0,
                 spindle=False, lift_view=None):
        """Account for small shifts of the payload in the fingers before lowering it."""
        rot = self.rotation("y", tilt) @ vertical(0)
        self.pick(side, item, (0, 0, height), rot, opening, pinch, high, lift_view=lift_view)
        rot = self.rotation("z", yaw) @ rot
        seat = self.fixture(station, frame)[:3, 3]
        above = np.array([*seat[:2], high])
        self.move(side, above, rot=rot, t=2.04 if yaw else 1.52, linear=True, wait=0.2, tag="carry " + item)
        target = above + seat - self.pose(item)[:3, 3]
        if spindle:
            # Centre the bore over the tapered nose, then guide it down the straight section.
            self.move(side, target + (0, 0, 21), rot=rot, t=0.76, linear=True, tag="engage spindle")
        target[2] += drop
        self.move(side, target, rot=rot, t=0.84 if spindle else 1.12, linear=True, wait=0.16, tag="seat " + item)
        self.grip(side, opening, t=0.36, wait=0.24, tag="release " + item)
        self.move(side, above, rot=rot, t=0.96, linear=True, tag="clear " + item)
        self.home(side, t=2.44)

    def guide(self, side, item, destination, delta, t, tag):
        """Use a measured grasp to align the load, including any sag under its weight."""
        goal = destination.copy()
        goal[:3, 3] += goal[:3, :3] @ delta
        command = self.chains[side].fk(self.current(side)[:6])
        adjusted = goal @ np.linalg.solve(self.pose(item), command)
        self.move(side, adjusted[:3, 3], rot=adjusted[:3, :3], linear=True, t=t, wait=0.16, tag=tag)

    def slide(
        self,
        arm,
        name,
        centre,
        direction,
        travel,
        width,
        yaw,
        *,
        clearance=3.0,
        extra=0.0,
        height=43.0,
        tilt=0.0,
        lean=0.0,
        gap_time=0.6,
        duration=1.2,
        approach=2.48,
    ):
        """Straddle the handle with clearance and push with the inside of one finger.

        'extra' is the estimated deflection of the loaded arm, jaw and passive guide.
        Roll around the rail so the pushing face remains square to the direction of travel.
        """
        centre = np.asarray(centre)
        direction = np.asarray(direction)
        gap = width + 2 * clearance
        rot = Rotation.from_rotvec(np.deg2rad(tilt) * direction).as_matrix() @ vertical(yaw)
        if lean:
            # Lean along a horizontal rail while advancing at constant TCP height.
            transverse = np.cross([0., 0., 1.], direction)
            rot = Rotation.from_rotvec(np.deg2rad(lean) * transverse).as_matrix() @ rot
        up = np.array([0.0, 0.0, height])
        dest = centre + travel * direction
        feed = dest + np.sign(travel) * (clearance + extra) * direction
        self.move(arm, centre + up, yaw, gap=gap, rot=rot, t=approach, tag=name + " approach")
        self.move(arm, centre, yaw, rot=rot, t=gap_time, linear=True, tag=name + " align")
        self.move(arm, feed, yaw, rot=rot, t=duration, linear=True, tag=name + " push")
        self.move(arm, dest, yaw, rot=rot, t=0.28, wait=0.04, linear=True, tag=name + " release")
        self.move(arm, dest + up, yaw, rot=rot, t=gap_time, linear=True, tag=name + " clear")

    def swing(self, side, hinge, delta, seconds, tag, *, swivel=False, axis="y"):
        """Follow the hinge with the grip centre. The lid tab can turn between the pads."""
        chain = self.chains[side]
        current = self.current(side)
        q = current[:6]
        start = chain.fk(q)
        pad = start[:3, 3] + 5.0 * start[:3, 2]
        steps = round(seconds / self.dt)
        for u in smoothstep(np.arange(1, steps + 1) / steps):
            turn = self.rotation(axis, delta * u)
            rot = start[:3, :3] if swivel else turn @ start[:3, :3]
            xyz = hinge + turn @ (pad - hinge) - 5.0 * rot[:, 2]
            q = chain.solve(xyz, seed=q, rot=rot, continuous=True)
            self.step(**{side: np.r_[q, current[6]]})
        self.hold(0.2, tag)
