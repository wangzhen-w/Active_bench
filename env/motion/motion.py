"""Shared TCP planning, joint trajectories, and Isaac execution for robot tasks.

TCP goals are 4x4 NumPy column-vector matrices in world coordinates (metres).
cuRobo plans collision-free arm trajectories for the end link. Task code chooses
grasp/placement goals and action order; this module sends the resulting commands.
"""

from dataclasses import dataclass
import math

import numpy as np


def smoothstep(value):
    """Smooth progress from zero to one, with zero endpoint velocity."""
    value = np.clip(value, 0., 1.)
    return value * value * (3 - 2 * value)


@dataclass(frozen=True)
class JointTrajectory:
    """One joint-position command per control step, excluding the starting pose."""

    joint_names: tuple[str, ...]
    positions: np.ndarray
    control_dt: float
    velocities: np.ndarray | None = None

    @property
    def duration(self):
        return len(self.positions) * self.control_dt


def _positive(value, name):
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be finite and positive.')
    return float(value)


def _world_pose(value):
    pose = np.asarray(value, dtype=float)
    if (pose.shape != (4, 4) or not np.all(np.isfinite(pose))
            or not np.allclose(pose[3], (0, 0, 0, 1))
            or not np.allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=1e-6)
            or not np.isclose(np.linalg.det(pose[:3, :3]), 1, atol=1e-6)):
        raise ValueError('TCP goal must be a rigid 4x4 world transform.')
    return pose


class RobotMotion:
    """One interface for X5, Piper and Franka, configured by their loaded USD.

    Create after assembly in a running Isaac application. Planning does not
    step physics; initialize(simulation) connects execution after initialization.
    A custom step callback must advance exactly one simulation control step;
    it can also capture observations or log task progress.

    Speed/acceleration/jerk are task motion limits (rad/s, rad/s², rad/s³).
    planner_options forwards native MotionPlannerCfg.create options; the default
    uses cuRobo's search settings, with no shared-GPU memory restrictions.

        motion = RobotMotion(robot_prim)
        motion.initialize(simulation)
        motion.move_tcp(approach_world)
        motion.move_linear(grasp_world)
        motion.set_gripper(0.0)  # 0 = closed, 1 = fully open
    """

    def __init__(self, robot, *, control_dt=.004, joint_speed=.7,
                 joint_acceleration=5., joint_jerk=100.,
                 position_tolerance=.001, orientation_tolerance=.04,
                 planner_options=None):
        from .planning.robot_model import CuroboModel

        self.model = CuroboModel(robot)
        self.control_dt = _positive(control_dt, 'control_dt')
        self.joint_speed = _positive(joint_speed, 'joint_speed')
        self.joint_acceleration = _positive(joint_acceleration, 'joint_acceleration')
        self.joint_jerk = _positive(joint_jerk, 'joint_jerk')
        self.position_tolerance = _positive(position_tolerance, 'position_tolerance')
        self.orientation_tolerance = _positive(orientation_tolerance, 'orientation_tolerance')
        self.articulation = None
        self._step = None
        self.planner_options = dict(planner_options or {})
        self._planner = None

    def initialize(self, simulation, *, step=None):
        """Bind the Isaac Lab articulation after simulation.initialize()."""
        arm = simulation.scene.articulations[self.model.robot_path]
        self.model.physics_view = simulation.context.physics_sim_view
        return self.bind(arm, simulation, step=step)

    def bind(self, articulation, simulation, *, step=None):
        """Bind an already initialized articulation and its shared simulation clock."""
        self.control_dt = _positive(simulation.control_dt, 'control_dt')
        if self._planner is not None and not math.isclose(self._planner.control_dt, self.control_dt):
            raise ValueError('Bind the simulation before constructing a planner with a different control_dt.')
        self.arm_indices = np.asarray([articulation.joint_names.index(n) for n in self.model.arm_names])
        self.gripper_names = tuple(n for n in self.model.gripper_names if n in articulation.joint_names)
        self.gripper_indices = np.asarray([articulation.joint_names.index(n) for n in self.gripper_names], dtype=int)
        self.articulation = articulation
        self._step = simulation.step if step is None else step
        self._simulation = simulation
        return self

    @property
    def planner(self):
        from .planning.curobo_planner import CuroboPlanner

        if self._planner is None:
            self._planner = CuroboPlanner(
                self.model, control_dt=self.control_dt, joint_speed=self.joint_speed,
                joint_acceleration=self.joint_acceleration, joint_jerk=self.joint_jerk,
                position_tolerance=self.position_tolerance,
                orientation_tolerance=self.orientation_tolerance, options=self.planner_options)
        return self._planner

    def _refresh_planning(self):
        self.planner.refresh(None if self.articulation is None else self.gripper_positions())

    def _bound(self):
        if self.articulation is None:
            raise RuntimeError('Initialize or bind the robot before executing motion.')

    @property
    def targets(self):
        """Full articulation targets in simulator DOF order, for observations/logging."""
        self._bound()
        return self.articulation.data.joint_pos_target[0].detach().cpu().numpy().copy()

    def joint_positions(self):
        if self.articulation is None:
            return self.model.home.copy()
        return self.articulation.data.joint_pos[0].detach().cpu().numpy()[self.arm_indices].copy()

    def gripper_positions(self):
        self._bound()
        return self.articulation.data.joint_pos[0].detach().cpu().numpy()[self.gripper_indices].copy()

    def tcp_pose(self, joints=None):
        """Read the live world TCP pose, or compute FK for the supplied joint angles."""
        if joints is not None or self.articulation is None:
            q = self.joint_positions() if joints is None else joints
            return self.model.root_world @ self.model.tcp(q)
        return self.link_pose(self.model.tcp_body.rsplit('/', 1)[-1]) @ self.model.tool

    def link_pose(self, body_name):
        """Read a live articulation link frame, independent of the gripper TCP."""
        from .planning.robot_model import pose_matrix

        self._bound()
        index = self.articulation.body_names.index(body_name)
        value = self.articulation.data.body_link_pose_w[0, index].detach().cpu().numpy()
        return pose_matrix(value[:3], value[3:7])

    def _values(self, values, names):
        values = np.asarray(values, dtype=float)
        if values.shape[-1:] != (len(names),) or not np.all(np.isfinite(values)):
            raise ValueError(f'Expected finite joint values in order {names}.')
        limits = np.asarray([self.model.by_name[n]['limit'] for n in names])
        if np.any(values < limits[:, 0] - 1e-6) or np.any(values > limits[:, 1] + 1e-6):
            raise ValueError('Joint target exceeds the robot limits.')
        return np.clip(values, limits[:, 0], limits[:, 1])

    def solve_tcp(self, target_world, seed=None):
        """Return arm angles for a world TCP goal, using end-link IK."""
        from .planning.robot_model import pose_error

        target = _world_pose(target_world)
        seed = np.asarray(self.joint_positions() if seed is None else seed, dtype=float)
        if seed.shape != (len(self.model.arm_names),) or not np.all(np.isfinite(seed)):
            raise ValueError('An IK seed must contain one finite angle per arm joint.')
        # An IK seed is a search starting point, not a command; the solver bounds it.
        self._refresh_planning()
        seed = np.clip(seed, self.model.lower, self.model.upper)
        local_target = np.linalg.inv(self.model.root_world) @ target
        q = self.planner.solve(self.model.planning_target(local_target), seed)
        error = pose_error(self.model.tcp(q), local_target)
        position, rotation = np.linalg.norm(error[:3]), np.linalg.norm(error[3:])
        if position > self.position_tolerance or rotation > self.orientation_tolerance:
            raise ValueError(f'Unreachable TCP: position error {position:.5f} m, rotation error {rotation:.4f} rad.')
        return q

    def _planning_start(self, start):
        if start is not None:
            return self._values(start, self.model.arm_names)
        # Measured states can have small solver residuals beyond a hard stop.
        # Project only the planning start; actual joint states remain untouched.
        return np.clip(self.joint_positions(), self.model.lower, self.model.upper)

    def _gripper_trajectory(self, start, goal, duration):
        names = self.gripper_names
        start, goal = self._values(start, names), self._values(goal, names)
        if start.ndim != 1 or goal.ndim != 1:
            raise ValueError('A joint pose must be a one-dimensional array.')
        speeds = np.asarray([self.model.by_name[n]['max_velocity'] for n in names])
        # The smoothstep profile reaches 1.5 times its average speed.
        requested = 0. if duration is None else _positive(duration, 'duration')
        duration = max(requested, float(np.max(1.5 * np.abs(goal - start) / speeds)))
        count = max(1, math.ceil(duration / self.control_dt))
        t = np.arange(1, count + 1, dtype=float)[:, None] / count
        return JointTrajectory(names, start + (goal - start) * smoothstep(t), self.control_dt)

    def _trajectory(self, state):
        """Convert cuRobo's sampled result to simulator commands; skip t=0."""
        dof = len(self.model.arm_names)
        positions = state.position.detach().cpu().numpy().reshape(-1, dof).copy()
        velocities = state.velocity.detach().cpu().numpy().reshape(-1, dof).copy()
        return JointTrajectory(self.model.arm_names, positions[1:], self.control_dt, velocities[1:])

    def plan_joints(self, goal, *, start=None, duration=2.):
        """Ask cuRobo for a collision-free joint trajectory."""
        names = self.model.arm_names
        goal = self._values(goal, names)
        start = self._planning_start(start)
        self._refresh_planning()
        return self._trajectory(self.planner.plan_joints(start, goal, duration=_positive(duration, 'duration')))

    def plan_tcp(self, target_world, *, start=None, duration=2.):
        start = self._planning_start(start)
        target = np.linalg.inv(self.model.root_world) @ _world_pose(target_world)
        self._refresh_planning()
        return self._trajectory(self.planner.plan_pose(start, self.model.planning_target(target),
                                                      duration=_positive(duration, 'duration')))

    def plan_linear(self, target_world, *, start=None, speed=.045, angular_speed=.5,
                    spacing=.003, angular_spacing=.05):
        """Give cuRobo a straight TCP reference and let it validate the full path."""
        from scipy.spatial.transform import Rotation, Slerp

        speed, angular_speed = _positive(speed, 'speed'), _positive(angular_speed, 'angular_speed')
        spacing = _positive(spacing, 'spacing')
        angular_spacing = _positive(angular_spacing, 'angular_spacing')
        previous = self._planning_start(start)
        initial = self.tcp_pose() if start is None else self.tcp_pose(previous)
        target = _world_pose(target_world)
        distance = float(np.linalg.norm(target[:3, 3] - initial[:3, 3]))
        angle = float(Rotation.from_matrix(initial[:3, :3].T @ target[:3, :3]).magnitude())
        count = max(1, math.ceil(distance / spacing), math.ceil(angle / angular_spacing))
        rotation = Slerp([0, 1], Rotation.from_matrix(np.stack([initial[:3, :3], target[:3, :3]])))
        self._refresh_planning()
        maximum = self.planner.backend.config.spline_layout.reference_intervals
        if count > maximum:
            raise ValueError(f'This straight reference needs {count} points; configured cuRobo supports {maximum}.')
        targets = []
        inverse = np.linalg.inv(self.model.root_world)
        for alpha in np.arange(1, count + 1) / count:
            waypoint = target.copy()
            waypoint[:3, 3] = initial[:3, 3] + alpha * (target[:3, 3] - initial[:3, 3])
            waypoint[:3, :3] = rotation(alpha).as_matrix()
            targets.append(self.model.planning_target(inverse @ waypoint))
        return self._trajectory(self.planner.plan_waypoints(
            previous, np.stack(targets), speed=speed, angular_speed=angular_speed))

    def command(self, positions, velocities):
        """Set one full drive target in articulation order without advancing the shared clock."""
        import torch

        self.articulation.set_joint_position_target(
            torch.as_tensor(positions[None], dtype=torch.float32, device=self.articulation.device))
        self.articulation.set_joint_velocity_target(
            torch.as_tensor(velocities[None], dtype=torch.float32, device=self.articulation.device))

    def execute(self, trajectory, *, settle=0.):
        """Send position-drive targets and advance the shared simulation clock."""
        self._bound()
        if not math.isclose(trajectory.control_dt, self.control_dt):
            raise ValueError('Trajectory control_dt does not match the bound simulation.')
        names = trajectory.joint_names
        if not names or len(set(names)) != len(names) or any(n not in self.articulation.joint_names for n in names):
            raise ValueError('Trajectory joints must belong to the bound robot.')
        positions = self._values(trajectory.positions, names)
        if positions.ndim != 2 or not len(positions):
            raise ValueError('A trajectory must contain at least one joint pose.')
        if not math.isfinite(settle) or settle < 0:
            raise ValueError('settle must be finite and nonnegative.')
        indices = [self.articulation.joint_names.index(n) for n in names]
        velocities = np.zeros_like(positions) if trajectory.velocities is None else np.asarray(trajectory.velocities)
        if velocities.shape != positions.shape or not np.all(np.isfinite(velocities)):
            raise ValueError('Trajectory velocities must match its positions.')
        targets, velocity_targets = self.targets, np.zeros_like(self.targets)
        for q, velocity in zip(positions, velocities):
            targets[indices] = q
            velocity_targets[indices] = velocity
            self.command(targets, velocity_targets)
            self._step()
        velocity_targets[indices] = 0
        self.command(targets, velocity_targets)
        self.hold(settle)

    def hold(self, seconds):
        self._bound()
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError('seconds must be finite and nonnegative.')
        for _ in range(math.ceil(seconds / self.control_dt)):
            self._step()

    def move_joints(self, goal, *, duration=2., settle=0.):
        self.execute(self.plan_joints(goal, duration=duration), settle=settle)

    def move_tcp(self, target_world, *, duration=2., settle=0.):
        self.execute(self.plan_tcp(target_world, duration=duration), settle=settle)

    def move_linear(self, target_world, *, speed=.045, angular_speed=.5, settle=0.):
        self.execute(self.plan_linear(target_world, speed=speed, angular_speed=angular_speed), settle=settle)

    def gripper_targets(self, opening):
        """Map a normalized opening to the coupled prismatic joint coordinates."""
        if not math.isfinite(opening) or not 0 <= opening <= 1:
            raise ValueError('Gripper opening must be between 0 (closed) and 1 (open).')
        if not self.gripper_names:
            raise ValueError('This robot has no installed gripper.')
        limits = np.asarray([self.model.by_name[n]['limit'] for n in self.gripper_names])
        if np.any(limits[:, 0] > 0) or np.any(limits[:, 1] < 0):
            raise ValueError('Gripper joint limits must include the closed position at zero.')
        endpoints = limits[np.arange(len(limits)), np.argmax(np.abs(limits), axis=1)]
        return opening * endpoints

    def set_gripper(self, opening, *, duration=None, settle=0.):
        """Ramp finger targets within asset velocity limits; duration can slow the move."""
        self._bound()
        goal = self.gripper_targets(opening)
        start = self.targets[self.gripper_indices]
        self.execute(self._gripper_trajectory(start, goal, duration), settle=settle)

    def reset(self, joints=None, *, gripper=None):
        """Set an episode's initial state; normal motion uses drive commands only."""
        import torch

        self._bound()
        q = self.targets
        q[self.arm_indices] = self._values(self.model.home if joints is None else joints,
                                           self.model.arm_names)
        if gripper is not None:
            q[self.gripper_indices] = self.gripper_targets(gripper)
        position = torch.as_tensor(q[None], dtype=torch.float32, device=self.articulation.device)
        self.articulation.reset()
        self.articulation.write_joint_state_to_sim(position, torch.zeros_like(position))
        self.command(q, np.zeros_like(q))
        self.articulation.write_data_to_sim()
        self._simulation.context.forward()
