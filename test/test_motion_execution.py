"""Execution timing and drive commands, independent of the GPU planner."""

import math
from types import SimpleNamespace
import unittest

import numpy as np
import torch

from env.motion_manager.motion_manager import JointTrajectory, RobotMotion
from env.simulation_manager import SimulationSettings


class Articulation:
    joint_names = ['right_finger', 'arm', 'left_finger']
    device = 'cpu'

    def __init__(self):
        positions = torch.tensor([[0., .25, 0.]], dtype=torch.float64)
        self.data = SimpleNamespace(joint_pos=positions, joint_pos_target=positions.clone(),
                                    joint_vel_target=torch.zeros_like(positions))
        self.commands = []

    @property
    def positions(self):
        return self.data.joint_pos[0].numpy()

    @property
    def target(self):
        return self.data.joint_pos_target[0].numpy()

    @property
    def velocity_target(self):
        return self.data.joint_vel_target[0].numpy()

    def set_joint_position_target(self, positions):
        self.data.joint_pos_target.copy_(positions)
        self.commands.append(self.target.copy())

    def set_joint_velocity_target(self, velocities):
        self.data.joint_vel_target.copy_(velocities)


class Simulation:
    settings = SimulationSettings()

    def __init__(self, articulation):
        self.arm = articulation
        self.steps = 0

    def step(self):
        self.steps += 1
        self.arm.data.joint_pos.copy_(self.arm.data.joint_pos_target)


class MotionExecutionTests(unittest.TestCase):
    def setUp(self):
        self.arm = Articulation()
        self.simulation = Simulation(self.arm)
        self.motion = RobotMotion.__new__(RobotMotion)
        self.motion._planner = None
        self.motion.model = SimpleNamespace(
            arm_names=('arm',), lower=np.array([-1.]), upper=np.array([1.]),
            gripper_names=('left_finger', 'right_finger'),
            by_name={
                'arm': {'limit': (-1., 1.), 'max_velocity': 1.},
                'left_finger': {'limit': (0., .04), 'max_velocity': .05},
                'right_finger': {'limit': (-.04, 0.), 'max_velocity': .05},
            })
        self.motion.bind(self.arm, self.simulation)
        self.trajectory = JointTrajectory(('arm',), np.array([[.3], [.35]]), .004,
                                          np.array([[.1], [.1]]))

    def test_move_helpers_do_not_add_waits(self):
        for name, planner in [('move_joints', 'plan_joints'), ('move_tcp', 'plan_tcp'),
                              ('move_linear', 'plan_linear')]:
            with self.subTest(name=name):
                setattr(self.motion, planner, lambda *args, **kwargs: self.trajectory)
                before = self.simulation.steps
                getattr(self.motion, name)(np.array([.35]))
                self.assertEqual(self.simulation.steps - before, len(self.trajectory.positions))

    def test_execute_stops_velocity_target_without_an_extra_step(self):
        self.motion.execute(self.trajectory)
        self.assertEqual(self.simulation.steps, 2)
        np.testing.assert_allclose(self.arm.positions, [0., .35, 0.])
        np.testing.assert_array_equal(self.arm.velocity_target, 0.)

    def test_settling_is_explicit(self):
        self.motion.execute(self.trajectory, settle=.012)
        self.assertEqual(self.simulation.steps, 2 + 3)
        np.testing.assert_array_equal(self.arm.velocity_target, 0.)

    def test_default_gripper_duration_uses_asset_speed(self):
        self.motion.set_gripper(1.)
        minimum_duration = 1.5 * .04 / .05
        self.assertEqual(self.simulation.steps, math.ceil(minimum_duration / .004))
        commands = np.vstack([np.array([0., .25, 0.]), self.arm.commands])
        finger_speeds = np.abs(np.diff(commands[:, [0, 2]], axis=0)) / .004
        self.assertLessEqual(float(finger_speeds.max()), .05 + 1e-6)
        np.testing.assert_allclose(self.arm.positions, [-.04, .25, .04])

    def test_gripper_duration_can_extend_but_not_exceed_speed_limit(self):
        self.motion.set_gripper(1., duration=2., settle=.012)
        self.assertEqual(self.simulation.steps, 500 + 3)
        before = self.simulation.steps
        self.motion.set_gripper(0., duration=.01)
        self.assertGreaterEqual((self.simulation.steps - before) * .004, 1.5 * .04 / .05)
        np.testing.assert_allclose(self.arm.positions, [0., .25, 0.])

    def test_out_of_limit_goal_is_rejected_before_execution(self):
        invalid = JointTrajectory(('arm',), np.array([[.3], [2.]]), .004)
        with self.assertRaisesRegex(ValueError, 'limits'):
            self.motion.execute(invalid)
        self.assertEqual(self.simulation.steps, 0)
        self.assertFalse(self.arm.commands)

    def test_measured_limit_residual_only_adjusts_planning_start(self):
        # A small PhysX hard-stop residual is not an invalid requested goal.
        self.arm.positions[1] = -1.000004
        np.testing.assert_array_equal(self.motion._planning_start(None), [-1.])
        np.testing.assert_array_equal(self.motion.joint_positions(), [-1.000004])
        with self.assertRaisesRegex(ValueError, 'limits'):
            self.motion._planning_start(self.motion.joint_positions())


if __name__ == '__main__':
    unittest.main()
