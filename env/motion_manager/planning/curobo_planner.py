"""Thin adapter to NVIDIA cuRobo; IK, search and trajectory optimization live there."""

from copy import deepcopy
import hashlib

import numpy as np
import torch
from curobo.kinematics import Kinematics, KinematicsCfg
from curobo.motion_planner import MotionPlanner, MotionPlannerCfg
from curobo.types import GoalToolPose, JointState, Pose
from curobo._src.types.robot import RobotCfg
from curobo._src.state.state_joint_ops import scale_joint_state_by_dt, scale_joint_state_time
from curobo._src.trajectory.trajectory_interpolation import (
    TrajInterpolationType, get_batch_interpolated_trajectory,
)


class PlanningError(ValueError):
    """cuRobo found no feasible solution; no motion has been executed."""


class CuroboPlanner:
    def __init__(self, model, *, control_dt, joint_speed, joint_acceleration,
                 joint_jerk, position_tolerance, orientation_tolerance, options=None):
        if not torch.cuda.is_available():
            raise RuntimeError('cuRobo requires CUDA; install the pinned third_party/curobo dependency.')
        self.model = model
        self.control_dt = control_dt
        self.robot_config = deepcopy(model.config)
        cfg = self.robot_config['robot_cfg']['kinematics']
        # These are motion-request limits, not manufacturer model properties.
        cfg['cspace'].update(max_acceleration=joint_acceleration, max_jerk=joint_jerk)
        self.velocity_limits = {n: min(joint_speed, model.by_name[n]['max_velocity'])
                                for n in model.arm_names}
        self.locked = dict(cfg['lock_joints'])
        robot_config = RobotCfg.create(deepcopy(self.robot_config))
        self._limit_speeds(robot_config.kinematics)
        scene = model.obstacles()
        self._mesh_geometry = self._geometry_keys(scene)
        self.backend = MotionPlanner(MotionPlannerCfg.create(
            robot=robot_config, scene_model=scene,
            collision_cache={'mesh': max(8, len(scene.mesh or []) + 8), 'cuboid': 8},
            position_tolerance=position_tolerance, orientation_tolerance=orientation_tolerance,
            interpolation_dt=control_dt,
            # Native uniform timing checks joint limits. Per-request duration
            # and TCP speed are applied to the accepted spline below.
            enable_timeopt=False,
            # Native cuRobo options, supplied by the caller. Machine-specific
            # memory/search overrides belong in test profiles, not this adapter.
            **(options or {}),
        ))
        self.link = self.backend.tool_frames[0]
        self.position_tolerance, self.orientation_tolerance = position_tolerance, orientation_tolerance

    def _limit_speeds(self, config):
        # Set physical rad/s limits directly: cuRobo 0.9 applies its YAML
        # velocity_scale in both the loader and KinematicsParams construction.
        limits = config.kinematics_config.joint_limits
        maximum = limits.velocity.new_tensor([self.velocity_limits[n] for n in limits.joint_names])
        limits.velocity.copy_(torch.stack((-maximum, maximum)))

    @staticmethod
    def _geometry_keys(scene):
        return {mesh.name: hashlib.sha256(
            np.rint(np.asarray(mesh.vertices) * 1e8).astype(np.int64).tobytes()
            + np.asarray(mesh.faces, dtype=np.int32).tobytes()
        ).digest() for mesh in scene.mesh or []}

    def state(self, joints):
        state = JointState.from_position(torch.as_tensor(np.asarray(joints)[None], device='cuda', dtype=torch.float32),
                                         joint_names=list(self.model.arm_names))
        return state.reorder(self.backend.joint_names)

    def goal(self, matrix):
        pose = Pose.from_matrix(torch.as_tensor(matrix, device='cuda', dtype=torch.float32))
        return GoalToolPose.from_poses({self.link: pose}, ordered_tool_frames=self.backend.tool_frames)

    def refresh(self, gripper=None):
        """Refresh obstacle poses and the existing model's locked finger positions."""
        if gripper is not None:
            locked = {n: float(q) for n, q in zip(self.model.gripper_names, gripper) if n in self.locked}
            if locked != self.locked:
                self.robot_config['robot_cfg']['kinematics']['lock_joints'] = locked
                updated = KinematicsCfg.from_robot_yaml_file(self.robot_config)
                self._limit_speeds(updated)
                torch.cuda.synchronize()
                self.backend.kinematics.update_kinematics_config(updated.kinematics_config)
                self.locked = locked
        scene = self.model.obstacles()
        geometry = self._geometry_keys(scene)
        if geometry != self._mesh_geometry:
            # Native update_world reuses geometry by name, even after resizing
            # or replacing a USD object. Preserve fixed buffers, rebuild BVHs.
            torch.cuda.synchronize()
            self.backend.scene_collision_checker.data.meshes.clear(clear_warp_cache=True)
            self._mesh_geometry = geometry
        self.backend.update_world(scene)
        self.backend.reset_seed()

    def solve(self, target, previous):
        result = self.backend.ik_solver.solve_pose(self.goal(target), current_state=self.state(previous), return_seeds=1)
        if not bool(result.success.any()):
            raise PlanningError('cuRobo IK failed: the goal is unreachable or in collision.')
        state = result.js_solution.reorder(list(self.model.arm_names))
        return state.position.reshape(-1, len(self.model.arm_names))[0].detach().cpu().numpy().copy()

    def _trajectory(self, result, *, duration=0., speed=None, angular_speed=None):
        if result is None or not bool(result.success.any()):
            checks = {} if result is None else {
                name: bool(value.all()) for name, value in result.debug_info.get('validation', {}).items()}
            raise PlanningError(f'cuRobo found no feasible trajectory. Validation: {checks}.')
        native = result.js_solution[0].reorder(self.backend.joint_names)
        seconds = float(native.dt.reshape(-1)[0]) * (native.position.shape[-2] - 1)
        scale = max(1., duration / seconds)
        if speed is not None:
            dense = result.get_interpolated_plan()[0].reorder(self.backend.joint_names)
            kinematics = Kinematics(self.backend.kinematics.config, compute_jacobian=True, compute_spheres=False)
            jacobians = kinematics.compute_kinematics(dense).tool_jacobians
            twist = (jacobians @ dense.velocity[..., None, :, None]).squeeze(-1)
            angular = torch.linalg.vector_norm(twist[..., 3:], dim=-1)
            offset = np.linalg.norm(self.model.tcp_in_planning_link[:3, 3])
            # Bound TCP speed by link speed plus the tool offset's rotation.
            linear = torch.linalg.vector_norm(twist[..., :3], dim=-1) + offset * angular
            scale = max(scale, 1.001 * float(linear.max()) / speed,
                        1.001 * float(angular.max()) / angular_speed)
        # Resample the original cuRobo spline at a slower clock. Its geometry
        # stays unchanged; native interpolation supplies positions and derivatives.
        native = scale_joint_state_by_dt(native, native.dt, native.dt * scale)
        index = torch.zeros(1, device=native.device, dtype=torch.int32)
        trajectory, _ = get_batch_interpolated_trajectory(
            native, native.dt.new_full((1,), self.control_dt),
            kind=TrajInterpolationType.BSPLINE_KNOTS_CUDA,
            current_state=JointState.from_position(native.position[:, 0].contiguous()),
            goal_state=JointState.from_position(native.position[:, -1].contiguous()),
            start_idx=index, goal_idx=index, use_implicit_goal_state=torch.ones_like(index, dtype=torch.uint8),
        )
        trajectory = trajectory.reorder(list(self.model.arm_names))
        dt = float(trajectory.dt.reshape(-1)[0])
        if not 0 < dt <= self.control_dt * (1 + 1e-5):
            raise RuntimeError('cuRobo returned an invalid execution timestep.')
        # cuRobo samples the exact endpoint with dt <= the requested period.
        # Its native time scaling slows those samples to our fixed control clock.
        return scale_joint_state_time(trajectory, torch.full_like(trajectory.dt, self.control_dt))

    def plan_joints(self, start, goal, *, duration):
        result = self.backend.plan_cspace(current_state=self.state(start), goal_state=self.state(goal))
        return self._trajectory(result, duration=duration)

    def plan_pose(self, start, target, *, duration):
        result = self.backend.plan_pose(self.goal(target), self.state(start))
        return self._trajectory(result, duration=duration)

    def plan_waypoints(self, start, targets, *, speed, angular_speed):
        poses = Pose.from_matrix(torch.as_tensor(targets, device='cuda', dtype=torch.float32))
        waypoints = GoalToolPose(self.backend.tool_frames,
                                poses.position.reshape(1, -1, 1, 1, 3).contiguous(),
                                poses.quaternion.reshape(1, -1, 1, 1, 4).contiguous())
        result = self.backend.plan_pose_waypoints(
            waypoints, self.state(start), path_tolerance=(.001, .01),
            final_tolerance=(self.position_tolerance, self.orientation_tolerance))
        return self._trajectory(result, speed=speed, angular_speed=angular_speed)
