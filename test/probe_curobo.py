"""GPU integration checks against USD FK and obstacle-aware cuRobo planning."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
parser = argparse.ArgumentParser()
parser.add_argument('--robot', choices=['x5', 'piper', 'franka_panda'], default='x5')
parser.add_argument('--camera', action='store_true')
parser.add_argument('--fk-only', action='store_true')
parser.add_argument('--detour', action='store_true')
parser.add_argument('--fit-metrics', action='store_true', help='Measure cached collision spheres without refitting.')
parser.add_argument('--gpu', type=int, default=0)
parser.add_argument('--low-memory', action='store_true', help='Use test-only limits for a shared GPU.')
parser.add_argument('--warmup', action='store_true', help='Precompile test queries before checking goals.')
parser.add_argument('--no-gripper', action='store_true')
parser.add_argument('--spacer', type=float, default=0., help='Additional wrist tool offset in metres.')
args = parser.parse_args()
from test.isaac_test_runtime import start
app = start(args.gpu)
import numpy as np
from pxr import UsdGeom
from env.motion_manager.planning.robot_model import CuroboModel
from env.motion_manager.motion_manager import RobotMotion
from env.robot_manager.robot_manager import _set_joint_positions
from env.motion_manager.planning.robot_model import robot_frame
from env.robot_manager.camera_assembly import assemble_camera_housings
from test.test_tool_frames import make_robot
from test.curobo_test_config import planner_options
homes = {'x5': [0, .8, .8, 0, .2, 0], 'piper': [0, .6, -.4, 0, .6, 0],
         'franka_panda': [0, -.4, 0, -2.2, 0, 1.8, .8]}
stage, world, robot = make_robot(args.robot, gripper=not args.no_gripper)
if args.camera:
    assemble_camera_housings(world, {'wrist': 'd405'})
if args.spacer:
    from env.robot_manager.camera_assembly import offset_tool
    frame = stage.GetPrimAtPath(robot.GetRelationship('activeBench:mount:wrist').GetTargets()[0])
    offset_tool(frame, (0, 0, args.spacer), [])
kin = CuroboModel(robot)
q = np.asarray(homes[args.robot])
_set_joint_positions(robot, dict(zip(kin.arm_names, q)))
motion = RobotMotion(robot, control_dt=.008, planner_options=planner_options(args.low_memory))
kin = motion.model
print('BUILD', args.robot, 'camera', args.camera, flush=True)
for fraction in (0., .25, .5, 1.):
    desired = q + fraction * np.array([.08, .05, .04, .03, .04, .03, .02][:len(q)])
    _set_joint_positions(robot, dict(zip(kin.arm_names, desired)))
    expected = np.asarray(robot_frame(robot, 'tcp').ComputeLocalToWorldTransform(0)).T
    actual = motion.tcp_pose(desired)
    np.testing.assert_allclose(actual, expected, atol=3e-6)
print('FK_PASS', args.robot, flush=True)
if args.fit_metrics:
    from dataclasses import asdict
    import json
    import trimesh
    from curobo._src.geom.sphere_fit.metrics import compute_sphere_fit_metrics

    config = kin.config['robot_cfg']['kinematics']
    for name, spheres in config['collision_spheres'].items():
        mesh = trimesh.load(Path(config['asset_root_path']) / f'{name}.stl', force='mesh')
        metrics = compute_sphere_fit_metrics(
            mesh, np.asarray([s['center'] for s in spheres]), np.asarray([s['radius'] for s in spheres]))
        print('FIT_METRICS', name, json.dumps(asdict(metrics)), flush=True)
import tempfile
import yaml
from curobo.robot_builder import RobotDebugger
with tempfile.NamedTemporaryFile(suffix='.yaml', mode='w') as config:
    yaml.safe_dump(kin.config, config)
    config.flush()
    debugger = RobotDebugger(config.name)
    print('SELF_COLLISION_DIAGNOSTIC', debugger.check_collision_at_config(q), flush=True)
if args.fk_only:
    raise SystemExit(0)
_set_joint_positions(robot, dict(zip(kin.arm_names, q)))
target = motion.tcp_pose(desired)
if args.warmup:
    motion.planner.backend.warmup(enable_graph=True, num_warmup_iterations=2)
solution = motion.solve_tcp(target, seed=q)
assert np.linalg.norm(motion.tcp_pose(solution)[:3, 3] - target[:3, 3]) < .002
print('IK_PASS', args.robot, flush=True)
trajectory = motion.plan_tcp(target, start=q, duration=.8)
reached = motion.tcp_pose(trajectory.positions[-1])
assert np.linalg.norm(reached[:3, 3] - target[:3, 3]) < .002
assert trajectory.velocities is not None and len(trajectory.positions) > 2
assert trajectory.duration >= .8 - trajectory.control_dt
assert motion.planner.backend.__class__.__module__.startswith('curobo.')
limits = motion.planner.backend.kinematics.config.kinematics_config.joint_limits
np.testing.assert_allclose(limits.velocity[1].cpu().numpy(),
                           [min(motion.joint_speed, kin.by_name[n]['max_velocity']) for n in limits.joint_names])
print('PLAN_PASS', args.robot, trajectory.duration, flush=True)
longer = motion.plan_tcp(target, start=q, duration=1.6)
assert longer.duration >= 1.6 - longer.control_dt, longer.duration
print('REQUEST_DURATION_PASS', args.robot, longer.duration, flush=True)
linear = target.copy()
linear[:3, 3] += target[:3, :3] @ [0, 0, -.006]
from scipy.spatial.transform import Rotation
for speed in (.03, .015):
    line = motion.plan_linear(linear, start=trajectory.positions[-1], speed=speed)
    poses = np.stack([motion.tcp_pose(q) for q in np.vstack([trajectory.positions[-1], line.positions])])
    linear_speed = np.linalg.norm(np.diff(poses[:, :3, 3], axis=0), axis=1) / line.control_dt
    angular_speed = Rotation.from_matrix(
        poses[:-1, :3, :3].transpose(0, 2, 1) @ poses[1:, :3, :3]).magnitude() / line.control_dt
    assert np.linalg.norm(poses[-1, :3, 3] - linear[:3, 3]) < .002
    assert linear_speed.max() <= speed * 1.01, (speed, linear_speed.max())
    assert angular_speed.max() <= .5 * 1.01, angular_speed.max()
    print('LINEAR_PASS', args.robot, line.duration, 'speed', float(linear_speed.max()), flush=True)
from pxr import UsdPhysics
from env.motion_manager.planning.curobo_planner import PlanningError
if args.detour:
    from copy import deepcopy
    import torch
    from curobo.collision_checking import RobotCollisionChecker, RobotCollisionCheckerCfg
    left, right = q.copy(), q.copy()
    left[0] -= .6
    right[0] += .6
    middle = motion.tcp_pose(q)
    blocker = UsdGeom.Cube.Define(stage, '/World/Detour')
    blocker.CreateSizeAttr(.06)
    blocker.AddTranslateOp().Set(tuple(middle[:3, 3]))
    UsdPhysics.CollisionAPI.Apply(blocker.GetPrim())
    motion.planner.refresh()
    checker = RobotCollisionChecker(RobotCollisionCheckerCfg.load_from_config(
        robot_config=deepcopy(motion.planner.robot_config),
        scene_collision_checker=motion.planner.backend.scene_collision_checker,
        collision_activation_distance=0.))
    def valid(points):
        values = torch.as_tensor(np.asarray(points)[None], device='cuda', dtype=torch.float32)
        return checker.validate(values).detach().cpu().numpy()[0]
    assert valid([left, right]).all(), 'Detour endpoints must be collision-free.'
    assert not valid(np.linspace(left, right, 101)).all(), 'Straight interpolation must hit the obstacle.'
    detour = motion.plan_joints(right, start=left, duration=2.)
    assert valid(detour.positions).all(), 'The planned detour must avoid the obstacle.'
    print('DETOUR_PASS', args.robot, len(detour.positions), flush=True)
    stage.RemovePrim('/World/Detour')
    motion.planner.refresh()
    for sample in np.random.default_rng(42).uniform(kin.lower, kin.upper, (128, len(q))):
        if debugger.check_collision_at_config(sample)['has_collision']:
            try:
                motion.plan_joints(sample, start=q)
            except PlanningError:
                print('SELF_COLLISION_REJECT_PASS', args.robot, flush=True)
                break
            raise AssertionError('A self-colliding joint goal must be rejected.')
    else:
        raise AssertionError('The self-collision check did not detect any folded robot pose.')
obstacle = UsdGeom.Cube.Define(stage, '/World/BlockedGoal')
obstacle.CreateSizeAttr(.3)
obstacle.AddTranslateOp().Set(tuple(target[:3, 3]))
UsdPhysics.CollisionAPI.Apply(obstacle.GetPrim())
try:
    motion.plan_tcp(target, start=q)
except PlanningError:
    print('BLOCKED_GOAL_PASS', args.robot, flush=True)
else:
    raise AssertionError('A goal enclosed by a solid obstacle must be rejected.')
obstacle.GetSizeAttr().Set(.005)
obstacle.GetOrderedXformOps()[0].Set(tuple(target[:3, 3] + .1 * target[:3, 2]))
# The old 30 cm box at this new position would still enclose the goal.
updated = motion.plan_tcp(target, start=q, duration=.8)
assert np.linalg.norm(motion.tcp_pose(updated.positions[-1])[:3, 3] - target[:3, 3]) < .002
print('OBSTACLE_REFRESH_PASS', args.robot, flush=True)
print('CUROBO_PROBE_PASS', args.robot, flush=True)
