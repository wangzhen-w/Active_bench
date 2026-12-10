"""Exercise Lab scene states, three robot bindings, and configured RGB/RGBD sensors."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
parser = argparse.ArgumentParser()
parser.add_argument('--gpu', type=int, default=0)
parser.add_argument('--device', choices=['cpu', 'cuda:0'], default='cpu')
args = parser.parse_args()
from test.isaac_test_runtime import start

app = start(args.gpu)

import numpy as np
import carb
import omni.usd
from pxr import UsdGeom, UsdLux, UsdPhysics
import yaml
from isaaclab.assets import Articulation
from isaaclab.scene import InteractiveScene
from isaaclab.sim import SimulationContext
from env.camera_manager import CameraManager
from env.environment import Environment

homes = {'x5': [0, .8, .8, 0, .2, 0], 'piper': [0, .6, -.4, 0, .6, 0],
         'franka_panda': [0, -.4, 0, -2.2, 0, 1.8, .8]}
with tempfile.TemporaryDirectory(prefix='active-bench-lab-') as directory:
    directory = Path(directory)
    robots = directory / 'robots.yaml'
    robots.write_text(yaml.safe_dump({'robots': {
        name: {'type': name, 'position': [2 * i, 0, 1], 'yaw': 25 + 20 * i,
               'joint_positions': home, 'camera_mounts': {'wrist': name}}
        for i, (name, home) in enumerate(homes.items())}}))
    camera_profile = directory / 'cameras.yaml'
    channels = {name: {'type': 'd405', 'resolution': [96, 64]} for name in homes}
    channels.update({name: {'type': 'd405', 'pose': {'position': [10, 0, 2]},
                            'resolution': [96, 64], 'fov': [75, 45], 'outputs': outputs}
                     for name, outputs in [('rgb', ['rgb']), ('rgbd', ['rgb', 'depth'])]})
    camera_profile.write_text(yaml.safe_dump({'cameras': channels}))
    environment = Environment(robot_config=robots, cameras=CameraManager(camera_profile))
    environment.render_settings['rtx:shadows:enabled'] = False
    stage = omni.usd.get_context().get_stage()
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    world = UsdGeom.Xform.Define(stage, '/World').GetPrim()
    stage.SetDefaultPrim(world)
    environment.robot_manager.create(world)
    environment.mount_cameras(stage)
    target = UsdGeom.Cube.Define(stage, '/World/CameraTarget')
    target.CreateSizeAttr(.2)
    target.AddTranslateOp().Set((10, 0, 0))
    target.CreateDisplayColorAttr([(.7, .15, .05)])
    block = UsdGeom.Cube.Define(stage, '/World/Movable')
    block.CreateSizeAttr(.2)
    block.AddTranslateOp().Set((20, 0, 1))
    UsdPhysics.RigidBodyAPI.Apply(block.GetPrim())
    UsdPhysics.CollisionAPI.Apply(block.GetPrim())
    UsdPhysics.MassAPI.Apply(block.GetPrim()).CreateMassAttr(1.)
    UsdLux.DomeLight.Define(stage, '/World/Light').CreateIntensityAttr(1000.)
    environment.configure_runtime()
    simulation = environment.create_simulation(device=args.device)
    assert isinstance(simulation.context, SimulationContext)
    assert isinstance(simulation.scene, InteractiveScene)
    simulation.initialize()
    assert carb.settings.get_settings().get('/rtx/shadows/enabled') is False
    motions = {name: environment.create_motion(world, name, simulation=simulation) for name in homes}
    for name, motion in motions.items():
        assert isinstance(motion.articulation, Articulation)
        np.testing.assert_allclose(motion.joint_positions(), homes[name], atol=1e-6)
        motion.reset(np.array(homes[name]) + .02, gripper=.5)
    saved = simulation.scene.get_state()
    sensors = [environment.create_sensor(name) for name in ('rgb', 'rgbd')]
    try:
        for sensor in sensors:
            sensor.initialize()
        for _ in range(160):
            simulation.step()
        for sensor in sensors:
            color = sensor.get_rgb()
            assert color.shape == (64, 96, 3) and np.ptp(color) > 0
        depth = sensors[1].get_depth()
        assert depth.shape == (64, 96) and abs(float(depth[32, 48]) - 1.9) < .03
        assert simulation.scene.rigid_objects['/World/Movable'].data.root_pos_w[0, 2].item() < .5
        model = motions['x5'].model
        obstacle = next(mesh for mesh in model.obstacles().mesh if mesh.name == '/World/Movable')
        world_position = (model.root_world @ np.r_[obstacle.pose[:3], 1])[:3]
        np.testing.assert_allclose(world_position,
                                   simulation.scene.rigid_objects['/World/Movable'].data.root_pos_w[0].cpu().numpy(),
                                   atol=1e-6)
        for _ in range(2):
            simulation.reset()
            assert simulation.physics_steps == 0 and simulation.current_time == 0
            for name, motion in motions.items():
                np.testing.assert_allclose(motion.joint_positions(), homes[name], atol=1e-6)
                np.testing.assert_allclose(motion.targets[motion.arm_indices], homes[name], atol=1e-6)
            np.testing.assert_allclose(
                simulation.scene.rigid_objects['/World/Movable'].data.root_pos_w[0].cpu().numpy(),
                [20, 0, 1], atol=1e-6)
            simulation.reset(saved)
            for name, motion in motions.items():
                np.testing.assert_allclose(motion.joint_positions(), np.array(homes[name]) + .02, atol=1e-6)
            simulation.step(render=False)
        print('ISAAC_LAB_PASS:', args.device,
              'three robot states, repeated scene reset, live obstacle, rigid object reset, RGB and depth', flush=True)
    finally:
        simulation.stop()
        environment.camera_manager.close_sensors(sensors)
