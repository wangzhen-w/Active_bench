"""Verify the robot assets' shared TCP convention and assembled grasp targets."""

import unittest

import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdPhysics

from env.robot_manager import camera_assembly
from env.robot_manager.robot_manager import ARM_JOINTS, ROOT, _set_joint_positions
from env.motion_manager.planning.robot_model import CuroboModel, robot_frame


OFFSETS = {'x5': (.145, 0, 0), 'piper': (0, 0, .145), 'franka_panda': (0, 0, .1034)}


def expected_rotation(model):
    # Columns describe TCP X, Y, Z in the planning link's coordinates.
    return np.array([[0., 0., 1.], [0., 1., 0.], [-1., 0., 0.]]) if model == 'x5' else np.eye(3)


def make_robot(model, gripper=True):
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    world = UsdGeom.Xform.Define(stage, '/World').GetPrim()
    stage.SetDefaultPrim(world)
    xform = UsdGeom.Xform.Define(stage, '/World/Arm')
    robot = xform.GetPrim()
    robot.GetReferences().AddReference(str(ROOT / 'assets' / 'robot' / model / 'robot.usda'))
    variant = robot.GetVariantSet('gripper')
    if variant.GetVariantNames():
        variant.SetVariantSelection('enabled' if gripper else 'disabled')
    xform.ClearXformOpOrder()
    xform.AddTranslateOp().Set((1.2, -.7, 2.3))
    xform.AddRotateXYZOp().Set((23, -37, 51))
    world.CreateRelationship('activeBench:cameraMount:wrist').SetTargets(
        robot.GetRelationship('activeBench:mount:wrist').GetTargets())
    return stage, world, robot


def relative_tcp(robot):
    tcp = robot_frame(robot, 'tcp').ComputeLocalToWorldTransform(0)
    link = robot_frame(robot, 'planningLink').ComputeLocalToWorldTransform(0)
    return np.asarray(tcp * link.GetInverse()).T


class ToolFrameTests(unittest.TestCase):
    def test_offsets_and_finger_axes(self):
        for model, offset in OFFSETS.items():
            with self.subTest(model=model):
                stage, _, robot = make_robot(model)
                pose = relative_tcp(robot)
                np.testing.assert_allclose(pose[:3, 3], offset, atol=2e-7)
                np.testing.assert_allclose(pose[:3, :3], expected_rotation(model), atol=2e-7)
                tcp_inverse = robot_frame(robot, 'tcp').ComputeLocalToWorldTransform(0).GetInverse()
                fingers = [p for p in Usd.PrimRange(robot) if p.IsA(UsdPhysics.PrismaticJoint)]
                self.assertEqual(len(fingers), 2)
                for prim in fingers:
                    joint = UsdPhysics.PrismaticJoint(prim)
                    body = stage.GetPrimAtPath(joint.GetBody0Rel().GetTargets()[0])
                    joint_frame = Gf.Matrix4d(1).SetRotate(Gf.Quatd(joint.GetLocalRot0Attr().Get()))
                    joint_frame *= UsdGeom.Xformable(body).ComputeLocalToWorldTransform(0)
                    axis = Gf.Vec3d(*np.eye(3)['XYZ'.index(joint.GetAxisAttr().Get())])
                    opening = (joint_frame * tcp_inverse).TransformDir(axis)
                    np.testing.assert_allclose(np.abs(opening), (0, 1, 0), atol=2e-7)

    def test_goal_conversion_after_moving_arm(self):
        goal = Gf.Matrix4d(1).SetRotate(Gf.Rotation(Gf.Vec3d(2, -1, 3), 47))
        goal.SetTranslateOnly((.6, -.4, 1.1))
        goal_column = np.asarray(goal).T
        for model, offset in OFFSETS.items():
            stage, _, robot = make_robot(model)
            for fraction in (.3, .65):
                with self.subTest(model=model, joint_fraction=fraction):
                    positions = {}
                    for name in ARM_JOINTS[model]:
                        joint = UsdPhysics.RevoluteJoint(stage.GetPrimAtPath(robot.GetPath().AppendPath(f'joints/{name}')))
                        low, high = joint.GetLowerLimitAttr().Get(), joint.GetUpperLimitAttr().Get()
                        positions[name] = np.deg2rad(low + fraction * (high - low))
                    _set_joint_positions(robot, positions)
                    model_data = CuroboModel(robot)
                    actual = model_data.root_world @ model_data.planning_target(
                        np.linalg.inv(model_data.root_world) @ goal_column)
                    expected_rot = goal_column[:3, :3] @ expected_rotation(model).T
                    expected_pos = goal_column[:3, 3] - expected_rot @ np.asarray(offset)
                    np.testing.assert_allclose(actual[:3, :3], expected_rot, atol=2e-7)
                    np.testing.assert_allclose(actual[:3, 3], expected_pos, atol=2e-7)

    def test_piper_camera_changes_keep_tcp(self):
        stage, world, robot = make_robot('piper')
        for model in ('d405', 'd435', None):
            with self.subTest(camera=model):
                camera_assembly.assemble_camera_housings(world, {'wrist': model} if model else {})
                np.testing.assert_allclose(relative_tcp(robot)[:3, 3], (0, 0, .145), atol=2e-7)

    def test_piper_spacer_moves_tcp_with_gripper(self):
        stage, _, robot = make_robot('piper')
        frame = stage.GetPrimAtPath(robot.GetRelationship('activeBench:mount:wrist').GetTargets()[0])
        for spacer in (.006, .006, 0.):
            with self.subTest(spacer=spacer):
                camera_assembly.offset_tool(frame, (0, 0, spacer), [])
                np.testing.assert_allclose(relative_tcp(robot)[:3, 3], (0, 0, .145 + spacer), atol=2e-7)

    def test_piper_without_gripper_uses_end_link(self):
        stage, _, robot = make_robot('piper', gripper=False)
        self.assertEqual(robot_frame(robot, 'tcp').GetPath(), robot_frame(robot, 'planningLink').GetPath())
        goal = Gf.Matrix4d(1).SetRotate(Gf.Rotation(Gf.Vec3d(1, 2, 3), 29))
        goal.SetTranslateOnly((-.3, .8, 1.4))
        model = CuroboModel(robot)
        np.testing.assert_allclose(model.planning_target(np.asarray(goal).T), np.asarray(goal).T, atol=1e-12)

    def test_tcp_marker_cannot_be_selected_as_planning_link(self):
        stage, _, robot = make_robot('x5')
        robot.GetRelationship('activeBench:planningLink').SetTargets(
            robot.GetRelationship('activeBench:tcp').GetTargets())
        with self.assertRaisesRegex(ValueError, 'planningLink must target a rigid robot link'):
            CuroboModel(robot)


if __name__ == '__main__':
    unittest.main()
