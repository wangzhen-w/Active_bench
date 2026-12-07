"""Access grasp frames and convert TCP goals to robot-link goals for planners."""


def robot_frame(robot, role):
    """Resolve an activeBench frame relationship such as tcp or planningLink."""
    from pxr import UsdGeom

    relation = robot.GetRelationship(f'activeBench:{role}')
    targets = relation.GetForwardedTargets() if relation else []
    if len(targets) != 1 or not targets[0].HasPrefix(robot.GetPath()):
        raise ValueError(f'{robot.GetPath()}: {role} must target one frame on the robot.')
    frame = UsdGeom.Xformable(robot.GetStage().GetPrimAtPath(targets[0]))
    if not frame or not frame.GetPrim().IsActive():
        raise ValueError(f'{robot.GetPath()}: missing {role} frame at {targets[0]}.')
    return frame


def tcp_to_planning_pose(robot, tcp_target_world, time=0):
    """Convert a world TCP goal to the configured planning link's world pose.

    Input and output are USD/Gf row-vector Matrix4d transforms in metres.
    The assembled scene supplies the fixed tool transform, including spacers.
    A planner configured to target the TCP itself must use the TCP goal directly.
    """
    tcp_world = robot_frame(robot, 'tcp').ComputeLocalToWorldTransform(time)
    link_world = robot_frame(robot, 'planningLink').ComputeLocalToWorldTransform(time)
    tcp_in_link = tcp_world * link_world.GetInverse()
    return tcp_in_link.GetInverse() * tcp_target_world
