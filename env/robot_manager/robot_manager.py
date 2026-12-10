"""Instantiate robot assets and expose their attachment frames to the environment."""

import math
import re
from contextlib import contextmanager
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
ROBOT_ASSETS = ROOT / "assets" / "robot"
DEFAULT_ROBOT_CONFIG = ROOT / "env_cfg" / "robot" / "default.yaml"
ROBOT_FIELDS = {"type", "position", "yaw", "joint_positions", "gripper", "pedestal", "camera_mounts"}
ARM_JOINTS = {
    "x5": tuple(f"joint{i}" for i in range(1, 7)),
    "piper": tuple(f"joint{i}" for i in range(1, 7)),
    "franka_panda": tuple(f"panda_joint{i}" for i in range(1, 8)),
}


@contextmanager
def _edit_robots(world):
    """Replace this loader's robot composition in the stage's root layer."""
    from pxr import Usd

    stage = world.GetStage()
    layer = stage.GetRootLayer()
    with Usd.EditContext(stage, layer):
        spec = layer.GetPrimAtPath(world.GetPath())
        if spec and "robots" in spec.variantSets:
            del spec.variantSets["robots"]
        robots = world.GetVariantSets().AddVariantSet("robots")
        robots.AddVariant("mounted")
        robots.SetVariantSelection("mounted")
        with robots.GetVariantEditContext():
            yield


def _identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value) is not None


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _fix_base(stage, robot):
    from pxr import Gf, UsdGeom, UsdPhysics

    base_rel = robot.GetRelationship("activeBench:fixedBase")
    if not base_rel:
        return
    targets = base_rel.GetTargets()
    if len(targets) != 1 or not targets[0].HasPrefix(robot.GetPath()):
        raise ValueError(f"{base_rel.GetPath()} must target one rigid base link on the robot.")
    base = stage.GetPrimAtPath(targets[0])
    if not base or not base.HasAPI(UsdPhysics.RigidBodyAPI):
        raise ValueError(f"{base_rel.GetPath()} must target a rigid body.")
    pose = UsdGeom.Xformable(base).ComputeLocalToWorldTransform(0)
    joint = UsdPhysics.FixedJoint.Define(stage, robot.GetPath().AppendChild("WorldFixedJoint"))
    joint.CreateBody1Rel().SetTargets(targets)
    joint.CreateLocalPos0Attr().Set(Gf.Vec3f(pose.ExtractTranslation()))
    joint.CreateLocalRot0Attr().Set(Gf.Quatf(pose.ExtractRotationQuat()))


def _set_joint_positions(robot, positions):
    """Set initial geometry, physical joint states, and position-drive targets."""
    from pxr import Gf, PhysxSchema, Sdf, Usd, UsdGeom, UsdPhysics

    stage = robot.GetStage()
    joints = {p.GetName(): UsdPhysics.Joint(p) for p in Usd.PrimRange(robot) if p.IsA(UsdPhysics.Joint)}
    children = {}
    for joint in joints.values():
        parents, bodies = joint.GetBody0Rel().GetTargets(), joint.GetBody1Rel().GetTargets()
        if parents and bodies:
            children.setdefault(parents[0], []).append(bodies[0])
    for name, radians in positions.items():
        joint = joints.get(name)
        if not joint or not joint.GetPrim().IsA(UsdPhysics.RevoluteJoint):
            raise ValueError(f"{robot.GetPath()}: {name!r} must name a revolute joint.")
        revolute = UsdPhysics.RevoluteJoint(joint.GetPrim())
        degrees = math.degrees(radians)
        if not revolute.GetLowerLimitAttr().Get() <= degrees <= revolute.GetUpperLimitAttr().Get():
            raise ValueError(f"{robot.GetPath()}: {name} initial position exceeds its joint limits.")
        drive = UsdPhysics.DriveAPI.Get(joint.GetPrim(), "angular")
        target = drive.GetTargetPositionAttr()
        if not target:
            raise ValueError(f"{joint.GetPath()}: an angular drive is required for an initial position.")
        parent, = joint.GetBody0Rel().GetTargets()
        body, = joint.GetBody1Rel().GetTargets()
        cache = UsdGeom.XformCache()
        frame = Gf.Matrix4d(1).SetRotate(Gf.Quatd(joint.GetLocalRot0Attr().Get()))
        frame.SetTranslateOnly(Gf.Vec3d(joint.GetLocalPos0Attr().Get()))
        frame *= cache.GetLocalToWorldTransform(stage.GetPrimAtPath(parent))
        axis = {"X": Gf.Vec3d.XAxis(), "Y": Gf.Vec3d.YAxis(), "Z": Gf.Vec3d.ZAxis()}[revolute.GetAxisAttr().Get()]
        pivot = frame.ExtractTranslation()
        rotation = Gf.Matrix4d(1).SetRotate(Gf.Rotation(frame.TransformDir(axis), degrees - target.Get()))
        delta = Gf.Matrix4d(1).SetTranslate(-pivot) * rotation * Gf.Matrix4d(1).SetTranslate(pivot)
        pending, descendants = [body], set()
        while pending:
            path = pending.pop()
            if path in descendants:
                raise ValueError(f"{robot.GetPath()}: cyclic joint graph.")
            descendants.add(path)
            pending.extend(children.get(path, []))
        poses = {path: cache.GetLocalToWorldTransform(stage.GetPrimAtPath(path)) * delta for path in descendants}
        for path in sorted(descendants, key=lambda p: p.pathElementCount):
            prim = stage.GetPrimAtPath(path)
            parent_pose = UsdGeom.Xformable(prim.GetParent()).ComputeLocalToWorldTransform(0)
            prim.CreateAttribute("xformOp:transform:initialPose", Sdf.ValueTypeNames.Matrix4d, custom=False).Set(
                poses[path] * parent_pose.GetInverse())
            UsdGeom.Xformable(prim).CreateXformOpOrderAttr().Set(["xformOp:transform:initialPose"])
        target.Set(degrees)
        state = PhysxSchema.JointStateAPI.Apply(joint.GetPrim(), "angular")
        state.CreatePositionAttr(degrees)
        state.CreateVelocityAttr(0.0)


def _surface_triangles(prim):
    """Return local triangles for the static support primitives used by scene assets."""
    import numpy as np
    from pxr import UsdGeom

    if prim.IsA(UsdGeom.Mesh):
        mesh = UsdGeom.Mesh(prim)
        points = np.asarray(mesh.GetPointsAttr().Get(), dtype=float)
        indices = mesh.GetFaceVertexIndicesAttr().Get()
        triangles, offset = [], 0
        for count in mesh.GetFaceVertexCountsAttr().Get():
            face = indices[offset:offset + count]
            triangles.extend((face[0], face[i], face[i + 1]) for i in range(1, count - 1))
            offset += count
        return points[np.asarray(triangles)]
    if prim.IsA(UsdGeom.Cube):
        half = UsdGeom.Cube(prim).GetSizeAttr().Get() / 2
        points = np.asarray([(x, y, z) for z in (-half, half) for y in (-half, half) for x in (-half, half)])
        return points[np.asarray([(0, 1, 3), (0, 3, 2), (4, 5, 7), (4, 7, 6)])]
    if prim.IsA(UsdGeom.Cylinder):
        cylinder = UsdGeom.Cylinder(prim)
        radius, half = cylinder.GetRadiusAttr().Get(), cylinder.GetHeightAttr().Get() / 2
        angles = np.linspace(0, 2 * np.pi, 129)
        triangles = np.asarray([[(0, 0, z), (radius * np.cos(a), radius * np.sin(a), z),
                                 (radius * np.cos(b), radius * np.sin(b), z)]
                                for z in (-half, half) for a, b in zip(angles[:-1], angles[1:])])
        axis = cylinder.GetAxisAttr().Get()
        return triangles[..., {"X": [2, 0, 1], "Y": [0, 2, 1], "Z": [0, 1, 2]}[axis]]
    return np.empty((0, 3, 3))


def _support_height(world, samples, base_z):
    """Find a continuous support surface below the whole pedestal, retaining table holes."""
    import numpy as np
    from pxr import Usd, UsdGeom, UsdPhysics

    levels = np.full(len(samples), -np.inf)
    cache = UsdGeom.BBoxCache(0, ["default", "render"], False, True)
    xforms = UsdGeom.XformCache()
    parent_inverse = xforms.GetLocalToWorldTransform(world).GetInverse()
    for prim in Usd.PrimRange(world):
        collision = UsdPhysics.CollisionAPI(prim)
        if not prim.HasAPI(UsdPhysics.CollisionAPI) or not collision.GetCollisionEnabledAttr().Get():
            continue
        ancestor = prim
        while ancestor and ancestor != world:
            if ancestor.HasAPI(UsdPhysics.RigidBodyAPI) or ancestor.HasAPI(UsdPhysics.ArticulationRootAPI):
                break
            ancestor = ancestor.GetParent()
        if ancestor != world:
            continue
        bounds = cache.ComputeRelativeBound(prim, world).ComputeAlignedRange()
        lower, upper = np.asarray(bounds.GetMin()), np.asarray(bounds.GetMax())
        if lower[2] > base_z + 1e-5 or np.any(samples.max(axis=0) < lower[:2]) or np.any(samples.min(axis=0) > upper[:2]):
            continue
        triangles = _surface_triangles(prim)
        if not len(triangles):
            continue
        transform = np.asarray(xforms.GetLocalToWorldTransform(prim) * parent_inverse)
        triangles = triangles @ transform[:3, :3] + transform[3, :3]
        origin, u, v = triangles[:, 0], triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
        determinant = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        valid = np.abs(determinant) > 1e-12
        origin, u, v, determinant = origin[valid], u[valid], v[valid], determinant[valid]
        for i, sample in enumerate(samples):
            delta = sample - origin[:, :2]
            a = (delta[:, 0] * v[:, 1] - delta[:, 1] * v[:, 0]) / determinant
            b = (u[:, 0] * delta[:, 1] - u[:, 1] * delta[:, 0]) / determinant
            z = origin[:, 2] + a * u[:, 2] + b * v[:, 2]
            hit = (a >= -1e-7) & (b >= -1e-7) & (a + b <= 1 + 1e-7) & (z <= base_z + 1e-5)
            if np.any(hit):
                levels[i] = max(levels[i], float(z[hit].max()))
    if not np.all(np.isfinite(levels)) or np.ptp(levels) > 1e-4:
        raise ValueError("The robot pedestal must fit on one level surface; check position near table edges or holes.")
    return float(levels.max())


def _create_pedestal(world, robot):
    """Generate a static block from the base footprint, its elevation, and the loaded support surface."""
    import numpy as np
    from pxr import Usd, UsdGeom, UsdPhysics, UsdShade

    stage = world.GetStage()
    base_path, = robot.GetRelationship("activeBench:fixedBase").GetTargets()
    base = stage.GetPrimAtPath(base_path)
    bounds = UsdGeom.BBoxCache(0, ["default", "render"]).ComputeRelativeBound(base, world).ComputeAlignedRange()
    size, center = bounds.GetSize(), bounds.GetMidpoint()
    # At least 10 mm of mounting margin on each side, rounded up to whole centimetres.
    width = math.ceil((max(size[0], size[1]) + .02) * 100) / 100
    samples = np.asarray([(center[0] + x * width / 2, center[1] + y * width / 2)
                          for x in (-1, 0, 1) for y in (-1, 0, 1)])
    bottom = _support_height(world, samples, bounds.GetMin()[2])
    height = bounds.GetMin()[2] - bottom
    if height <= 1e-5:
        return
    scope = world.GetPath().AppendChild("RobotPedestals")
    UsdGeom.Scope.Define(stage, scope)
    block = UsdGeom.Cube.Define(stage, scope.AppendChild(robot.GetName()))
    block.CreateSizeAttr(1)
    block.AddTranslateOp().Set((center[0], center[1], bottom + height / 2))
    block.AddScaleOp().Set((width, width, height))
    UsdPhysics.CollisionAPI.Apply(block.GetPrim())
    binding = UsdShade.MaterialBindingAPI.Apply(block.GetPrim())
    for prim in Usd.PrimRange(base):
        if (prim.IsA(UsdGeom.Gprim)
                and UsdGeom.Imageable(prim).ComputeVisibility() != "invisible"
                and UsdGeom.Imageable(prim).ComputePurpose() in ("default", "render")):
            material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
            if material:
                binding.Bind(material)
                break
    else:
        block.CreateDisplayColorAttr([(.4, .4, .4)])
    contact = UsdShade.Material.Define(stage, scope.AppendChild("Contact"))
    physics = UsdPhysics.MaterialAPI.Apply(contact.GetPrim())
    physics.CreateStaticFrictionAttr(.8)
    physics.CreateDynamicFrictionAttr(.8)
    physics.CreateRestitutionAttr(0)
    binding.Bind(contact, materialPurpose="physics")
    robot.CreateRelationship("activeBench:pedestal").SetTargets([block.GetPath()])


class RobotManager:
    def __init__(self, config=DEFAULT_ROBOT_CONFIG):
        self.instances = {}
        if config is None:
            return
        with Path(config).open() as stream:
            profile = yaml.safe_load(stream)
        if not isinstance(profile, dict) or not isinstance(profile.get("robots"), dict):
            raise ValueError(f"{config}: robots must map instance names to robot settings.")
        if set(profile) != {"robots"}:
            raise ValueError(f"{config}: only the top-level field 'robots' is supported.")
        channels = set()
        for name, spec in profile["robots"].items():
            if not _identifier(name) or not isinstance(spec, dict) or not _identifier(spec.get("type")):
                raise ValueError(f"{config}: expected a robot instance name and type, got {name!r}: {spec!r}.")
            unknown = set(spec) - ROBOT_FIELDS
            if unknown:
                raise ValueError(f"{name}: unknown robot fields {sorted(map(str, unknown))}; "
                                 f"supported fields: {', '.join(sorted(ROBOT_FIELDS))}.")
            model = spec["type"]
            asset = ROBOT_ASSETS / model / "robot.usda"
            if not asset.is_file():
                raise ValueError(f"{name}: unknown robot {model!r}, missing {asset}.")
            position = spec.get("position", [0, 0, 0])
            yaw = spec.get("yaw", 0)
            if not isinstance(position, list) or len(position) != 3 or not all(map(_finite, position)) or not _finite(yaw):
                raise ValueError(f"{name}: expected three finite position coordinates and a finite yaw.")
            mounts = spec.get("camera_mounts", {})
            if not isinstance(mounts, dict) or not all(_identifier(slot) and _identifier(channel)
                                                       for slot, channel in mounts.items()):
                raise ValueError(f"{name}: camera_mounts must map slot names to camera channels.")
            for channel in mounts.values():
                if channel in channels:
                    raise ValueError(f"{name}: camera channel {channel!r} is already assigned to a mount.")
                channels.add(channel)
            gripper, pedestal = spec.get("gripper", True), spec.get("pedestal", False)
            if not isinstance(gripper, bool):
                raise ValueError(f"{name}.gripper must be true or false.")
            if not isinstance(pedestal, bool):
                raise ValueError(f"{name}.pedestal must be true or false.")
            joints = {}
            if "joint_positions" in spec:
                values = spec["joint_positions"]
                names = ARM_JOINTS.get(model)
                if names is None:
                    raise ValueError(f"{name}: no arm joint order is defined for {model!r}.")
                if not isinstance(values, list) or len(values) != len(names) or not all(map(_finite, values)):
                    raise ValueError(f"{name}.joint_positions must be an array of {len(names)} finite angles "
                                     f"in radians, ordered as {', '.join(names)}.")
                joints = dict(zip(names, values))
            self.instances[name] = (asset, position, yaw, mounts, gripper, pedestal, joints)

    def create(self, world):
        """Replace the robots from the previous composition and publish the selected mount targets."""
        from pxr import UsdGeom

        stage = world.GetStage()
        if not self.instances and "robots" not in world.GetVariantSets().GetNames():
            return
        with _edit_robots(world):
            for name, (asset, position, yaw, mounts, gripper, pedestal, joints) in self.instances.items():
                path = world.GetPath().AppendChild(name)
                existing = stage.GetPrimAtPath(path)
                if existing and existing.IsDefined():
                    raise ValueError(f"{path} already exists in the scene. Select a distinct robot instance name "
                                     "or omit this robot from the robot profile.")
                robot = UsdGeom.Xform.Define(stage, path)
                prim = robot.GetPrim()
                prim.GetReferences().AddReference(str(asset))
                variant = prim.GetVariantSet("gripper")
                selection = "enabled" if gripper else "disabled"
                if selection in variant.GetVariantNames():
                    variant.SetVariantSelection(selection)
                elif not gripper or variant.GetVariantNames():
                    raise ValueError(f"{name}: {asset.parent.name} does not support gripper: "
                                     f"{str(gripper).lower()}; removing the gripper currently requires a Piper asset.")
                robot.ClearXformOpOrder()
                robot.AddTranslateOp(opSuffix="placement").Set(tuple(position))
                robot.AddRotateZOp(opSuffix="placement").Set(yaw)
                if joints:
                    _set_joint_positions(prim, joints)
                _fix_base(stage, prim)
                if pedestal:
                    _create_pedestal(world, prim)
                for slot, channel in mounts.items():
                    rel = prim.GetRelationship(f"activeBench:mount:{slot}")
                    targets = rel.GetForwardedTargets() if rel else []
                    if len(targets) != 1 or not targets[0].HasPrefix(path):
                        raise ValueError(f"{asset}: {slot!r} must target one frame on {path}.")
                    frame = UsdGeom.Xformable(stage.GetPrimAtPath(targets[0]))
                    if not frame or not frame.GetPrim().IsDefined() or not frame.GetPrim().IsActive():
                        raise ValueError(f"{path}: missing attachment frame for {slot!r}.")
                    binding = world.CreateRelationship(f"activeBench:cameraMount:{channel}")
                    if binding.GetTargets():
                        raise ValueError(f"{binding.GetPath()} already has a mount in the scene.")
                    binding.SetTargets(targets)
