"""Exercise the shared motion API on all three robots in live Isaac physics."""

import argparse
import json
from pathlib import Path
import sys
import tempfile
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
parser = argparse.ArgumentParser()
parser.add_argument('--gpu', type=int, default=0)
parser.add_argument('--robot', choices=['x5', 'piper', 'franka_panda'])
parser.add_argument('--low-memory', action='store_true', help='Use test-only limits for a shared GPU.')
args = parser.parse_args()
if args.robot is None:
    # Native CUDA compilation caches outlive planner objects; isolate models so
    # this check also runs on a GPU shared with training jobs.
    import subprocess
    for model in ('x5', 'piper', 'franka_panda'):
        command = [sys.executable, str(Path(__file__).resolve()), '--gpu', str(args.gpu), '--robot', model]
        if args.low_memory:
            command.append('--low-memory')
        subprocess.run(command, check=True)
    print('MOTION_PROBE_PASS', flush=True)
    raise SystemExit(0)
work = Path(tempfile.mkdtemp(prefix='active-bench-motion-physics-'))
print('MOTION_PROBE_WORK', work, flush=True)
from test.isaac_test_runtime import start

app = start(args.gpu)
failed = False
try:
    import numpy as np
    import omni.usd
    import yaml
    from pxr import UsdGeom, UsdLux
    from scipy.spatial.transform import Rotation
    from env.environment import Environment
    from env.robot_manager.camera_assembly import assemble_camera_housings
    from env.simulation_manager import SimulationRuntime, SimulationSettings
    from env.camera_manager.rgbd_camera import RGBDCamera
    from env.camera_manager.rgb_camera import RGBCamera
    from test.curobo_test_config import planner_options

    stage = omni.usd.get_context().get_stage()
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    world = UsdGeom.Xform.Define(stage, '/World').GetPrim()
    stage.SetDefaultPrim(world)
    homes = {'x5': [0, .8, .8, 0, .2, 0], 'piper': [0, .6, -.4, 0, .6, 0],
             'franka_panda': [0, -.4, 0, -2.2, 0, 1.8, .8]}
    profile = work / 'robots.yaml'
    profile.write_text(yaml.safe_dump({'robots': {
        name: {'type': name, 'position': [2 * i, 0, 1], 'yaw': 25 + 20 * i,
               'joint_positions': home, 'camera_mounts': {'wrist': name}}
        for i, (name, home) in enumerate(homes.items())}}))
    environment = Environment(robot_config=profile)
    manager = environment.robot_manager
    manager.create(world)
    assemble_camera_housings(world, {name: 'd405' for name in homes})
    motions = {name: environment.create_motion(world, name, planner_options=planner_options(args.low_memory))
               for name in homes}
    cube = UsdGeom.Cube.Define(stage, '/World/CameraTarget')
    cube.CreateSizeAttr(.2)
    cube.AddTranslateOp().Set((10., 0., 0.))
    UsdLux.DomeLight.Define(stage, '/World/Light').CreateIntensityAttr(1000.)
    camera = RGBDCamera('/World/TestCamera', resolution=(64, 48))
    color_camera = RGBCamera('/World/ColorCamera', resolution=(64, 48))
    for sensor in (camera, color_camera):
        sensor.set_world_pose(position=np.array([10., 0., 2.]),
                              orientation=np.array([1., 0., 0., 0.]), camera_axes='usd')
        sensor.set_opencv_pinhole_properties(cx=32., cy=24., fx=60., fy=43., pinhole=[0.] * 12)
        sensor.set_focal_length(.02)
        sensor.set_horizontal_aperture(.02 * 64 / 60)
        sensor.set_vertical_aperture(.02 * 48 / 43)
        np.testing.assert_allclose(sensor.get_intrinsics_matrix(), [[60, 0, 32], [0, 43, 24], [0, 0, 1]])
        assert abs(sensor.get_vertical_fov() - 2 * np.arctan(24 / 43)) < 1e-6
    simulation = SimulationRuntime.create(SimulationSettings(decimation=2))
    simulation.initialize()
    for sensor in (camera, color_camera):
        sensor.initialize()
        sensor.set_resolution((128, 96))
        np.testing.assert_allclose(sensor.get_intrinsics_matrix(), [[120, 0, 64], [0, 86, 48], [0, 0, 1]])
        sensor.set_resolution((64, 48))
    for _ in range(80):
        simulation.step(render=True)
    rgb, depth = camera.get_rgb(), camera.get_depth()
    color = color_camera.get_rgb()
    assert color.shape == rgb.shape == (48, 64, 3) and np.ptp(rgb) > 0 and np.ptp(color) > 0
    assert depth.shape == (48, 64) and abs(float(depth[24, 32]) - 1.9) < .03
    print('RGB_RGBD_RENDER_PASS', rgb.shape, depth.shape, flush=True)
    for motion in motions.values():
        motion.initialize(simulation, step=lambda: simulation.step(render=False))
        motion.reset(gripper=.5)
    next(iter(motions.values())).hold(.5)

    for name, motion in motions.items():
        if name != args.robot:
            continue
        print('MOTION_BUILD', name, flush=True)
        q = motion.joint_positions()
        target = motion.tcp_pose(q + np.array([.08, .05, .04, .03, .04, .03, .02][:len(q)]))
        print('MOTION_WARMUP', name, flush=True)
        motion.planner.backend.warmup(enable_graph=True, num_warmup_iterations=2)
        print('MOTION_EXECUTE', name, flush=True)
        motion.move_tcp(target, duration=.8, settle=.5)
        actual = motion.tcp_pose()
        error = float(np.linalg.norm(actual[:3, 3] - target[:3, 3]))
        angle = float(Rotation.from_matrix(target[:3, :3].T @ actual[:3, :3]).magnitude())
        assert error < .003 and angle < .02, (name, 'TCP', error, angle)
        linear = actual.copy()
        linear[:3, 3] += linear[:3, :3] @ np.array([0., 0., -.006])
        motion.move_linear(linear, speed=.03, settle=.4)
        linear_error = float(np.linalg.norm(motion.tcp_pose()[:3, 3] - linear[:3, 3]))
        assert linear_error < .003, (name, 'linear', linear_error)
        motion.set_gripper(0., settle=.3)
        closed = motion.gripper_positions()
        assert np.max(np.abs(closed)) < .001, (name, 'close', closed)
        motion.set_gripper(1., settle=.3)
        opened = motion.gripper_positions()
        expected = motion.targets[motion.gripper_indices]
        assert np.max(np.abs(opened - expected)) < .001, (name, 'open', opened, expected)
        print('MOTION_CASE_PASS', name, json.dumps({
            'tcp_error_m': error, 'rotation_error_rad': angle,
            'linear_error_m': linear_error, 'gripper_open': opened.tolist(),
            'control_dt': motion.control_dt}), flush=True)
        # Each case is finished; release its CUDA graphs before the next model.
        import gc
        import torch
        motion.planner.backend.destroy()
        motion._planner = None
        gc.collect()
        torch.cuda.empty_cache()
    simulation.stop()
    camera.detach_output_annotators()
    color_camera.detach_output_annotators()
    print('MOTION_ROBOT_PASS', args.robot, flush=True)
except BaseException:
    failed = True
    traceback.print_exc()
finally:
    app._app.post_quit(1 if failed else 0)
    app.close()
if failed:
    raise SystemExit(1)
