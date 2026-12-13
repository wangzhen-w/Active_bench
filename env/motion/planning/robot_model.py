"""Convert assembled USD robots and scene colliders to NVIDIA cuRobo models.

This file owns joint metadata, TCP offsets, collision geometry and native FK.
Robot dimensions and joint limits come from USD, including mounted hardware.
Generated URDF/meshes/spheres are derived caches, not another source of settings.
Matrices use NumPy column vectors, metres and radians unless stated otherwise.
"""

from contextlib import contextmanager
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from pxr import Usd, UsdGeom, UsdPhysics
from scipy.spatial.transform import Rotation
from scipy.linalg import polar
import trimesh
import yaml


def robot_frame(robot, role):
    """Resolve a coordinate-frame relationship such as tcp or planningLink."""
    relation = robot.GetRelationship(f'activeBench:{role}')
    targets = relation.GetForwardedTargets() if relation else []
    if len(targets) != 1 or not targets[0].HasPrefix(robot.GetPath()):
        raise ValueError(f'{robot.GetPath()}: {role} must target one frame on the robot.')
    frame = UsdGeom.Xformable(robot.GetStage().GetPrimAtPath(targets[0]))
    if not frame or not frame.GetPrim().IsActive():
        raise ValueError(f'{robot.GetPath()}: missing {role} frame at {targets[0]}.')
    if role == 'planningLink' and not frame.GetPrim().HasAPI(UsdPhysics.RigidBodyAPI):
        raise ValueError(f'{robot.GetPath()}: planningLink must target a rigid robot link.')
    return frame


def pose_matrix(position=(0, 0, 0), quaternion=(1, 0, 0, 0)):
    matrix = np.eye(4)
    q = np.asarray(quaternion, dtype=float)
    matrix[:3, :3] = Rotation.from_quat(q[[1, 2, 3, 0]]).as_matrix()
    matrix[:3, 3] = position
    return matrix


def local_joint_frame(joint, side):
    q = getattr(joint, f"GetLocalRot{side}Attr")().Get()
    p = getattr(joint, f"GetLocalPos{side}Attr")().Get()
    return pose_matrix(p, (q.GetReal(), *q.GetImaginary()))


def pose_error(actual, target):
    return np.r_[actual[:3, 3] - target[:3, 3],
                 Rotation.from_matrix(target[:3, :3].T @ actual[:3, :3]).as_rotvec()]


class CuroboModel:
    """Build after assembly; recreate if the base or attached hardware changes."""

    def __init__(self, robot):
        stage = robot.GetStage()
        self.robot = robot
        self.robot_path = str(robot.GetPath())
        root_world = np.asarray(UsdGeom.Xformable(robot).ComputeLocalToWorldTransform(0)).T
        self.root_world = root_world
        inverse_root = np.linalg.inv(root_world)
        records = []
        self.by_name = {}
        self.defaults = {}
        self.joint_prims = {}
        for prim in Usd.PrimRange(robot):
            if not prim.IsA(UsdPhysics.Joint):
                continue
            joint = UsdPhysics.Joint(prim)
            parents, children = joint.GetBody0Rel().GetTargets(), joint.GetBody1Rel().GetTargets()
            if len(parents) != 1 or len(children) != 1:
                continue
            if not parents[0].HasPrefix(robot.GetPath()) or not children[0].HasPrefix(robot.GetPath()):
                continue
            kind = "revolute" if prim.IsA(UsdPhysics.RevoluteJoint) else "prismatic" if prim.IsA(UsdPhysics.PrismaticJoint) else "fixed"
            name = prim.GetName()
            axis_name = prim.GetAttribute("physics:axis").Get() if kind != "fixed" else "Z"
            axis = np.eye(3)["XYZ".index(axis_name)]
            limit = None
            initial = 0.0
            max_velocity = float('inf')
            effort = 0.0
            if kind != "fixed":
                factor = np.pi / 180 if kind == "revolute" else 1.0
                limit = np.asarray([prim.GetAttribute("physics:lowerLimit").Get(), prim.GetAttribute("physics:upperLimit").Get()]) * factor
                drive = UsdPhysics.DriveAPI.Get(prim, "angular" if kind == "revolute" else "linear")
                value = drive.GetTargetPositionAttr().Get() if drive else None
                initial = (value or 0.0) * factor
                effort = float(drive.GetMaxForceAttr().Get()) if drive else 0.0
                velocity = prim.GetAttribute('physxJoint:maxJointVelocity').Get()
                if velocity is not None:
                    max_velocity = float(velocity) * factor
                    if max_velocity <= 0 or np.isnan(max_velocity):
                        raise ValueError(f'{prim.GetPath()}: maxJointVelocity must be positive.')
            record = dict(name=name, parent=str(parents[0]), child=str(children[0]), kind=kind, axis=axis,
                          a=local_joint_frame(joint, 0), b=np.linalg.inv(local_joint_frame(joint, 1)),
                          limit=limit, max_velocity=max_velocity, effort=effort)
            assert name not in self.by_name, name
            records.append(record)
            self.by_name[name] = record
            self.defaults[name] = initial
            self.joint_prims[name] = joint
        children = {r["child"] for r in records}
        roots = {r["parent"] for r in records} - children
        self.roots = {p: inverse_root @ np.asarray(UsdGeom.Xformable(stage.GetPrimAtPath(p)).ComputeLocalToWorldTransform(0)).T for p in roots}
        self.records = []
        reached = set(roots)
        while records:
            ready = [r for r in records if r["parent"] in reached]
            if not ready:
                raise ValueError("Disconnected or cyclic robot joint graph")
            self.records.extend(ready)
            for r in ready:
                reached.add(r["child"])
                records.remove(r)
        tcp_frame = robot_frame(robot, 'tcp')
        planning_frame = robot_frame(robot, 'planningLink')
        self.tcp_path = str(tcp_frame.GetPath())
        self.planning_link_path = str(planning_frame.GetPath())
        if self.planning_link_path not in reached:
            raise ValueError(f'{self.planning_link_path} is not in the robot joint graph.')
        bodies = sorted(reached, key=len, reverse=True)
        self.tcp_body = next(p for p in bodies if self.tcp_path == p or self.tcp_path.startswith(p + "/"))
        body_world = np.asarray(UsdGeom.Xformable(stage.GetPrimAtPath(self.tcp_body)).ComputeLocalToWorldTransform(0)).T
        tcp_world = np.asarray(tcp_frame.ComputeLocalToWorldTransform(0)).T
        self.tool = np.linalg.inv(body_world) @ tcp_world
        planning_world = np.asarray(planning_frame.ComputeLocalToWorldTransform(0)).T
        self.tcp_in_planning_link = np.linalg.inv(planning_world) @ tcp_world
        chain = []
        child = self.planning_link_path
        by_child = {r["child"]: r for r in self.records}
        while child in by_child:
            record = by_child[child]
            chain.append(record)
            child = record["parent"]
        self.chain = list(reversed(chain))
        self.arm_names = tuple(r['name'] for r in self.chain if r['kind'] == 'revolute')
        if not self.arm_names:
            raise ValueError(f'{self.planning_link_path}: no arm joints lead to the planning link.')
        self.lower = np.asarray([self.by_name[n]['limit'][0] for n in self.arm_names])
        self.upper = np.asarray([self.by_name[n]['limit'][1] for n in self.arm_names])
        self.home = np.asarray([self.defaults[n] for n in self.arm_names])
        self.gripper_names = tuple(r['name'] for r in self.records if r['kind'] == 'prismatic')
        self._config = self._fk = None
        self.physics_view = None
        self.obstacle_views = {}

    @property
    def config(self):
        if self._config is None:
            self._config, self.body_names = build_robot_config(self)
        return self._config

    def _state(self, q, extra=None):
        import torch
        from curobo.types import JointState
        values = dict(zip(self.arm_names, q)) | {n: self.defaults[n] for n in self.gripper_names} | (extra or {})
        return JointState.from_position(torch.as_tensor([list(values.values())], device='cuda', dtype=torch.float32),
                                        joint_names=list(values))

    def planning_pose(self, q):
        """Forward kinematics of the planning link in robot-root coordinates."""
        return self.poses(q)[self.planning_link_path]

    def tcp(self, q):
        """Grasp pose for task feedback, in robot-root coordinates."""
        return self.planning_pose(q) @ self.tcp_in_planning_link

    def planning_target(self, tcp_target):
        """Convert a robot-root TCP goal to a robot-root end-link goal."""
        return tcp_target @ np.linalg.inv(self.tcp_in_planning_link)

    def poses(self, q, extra=None):
        from copy import deepcopy
        from curobo.kinematics import Kinematics as CuroboKinematics, KinematicsCfg

        if self._fk is None:
            cfg = deepcopy(self.config)
            cfg['robot_cfg']['kinematics']['lock_joints'] = {}
            cfg['robot_cfg']['kinematics']['cspace'] = None
            self._fk = CuroboKinematics(KinematicsCfg.from_robot_yaml_file(
                cfg, tool_frames=list(self.body_names.values())))
        state = self._fk.compute_kinematics(self._state(q, extra).reorder(self._fk.joint_names))
        poses = state.tool_poses.to_dict()
        return {path: poses[name].get_matrix().detach().cpu().numpy().reshape(4, 4)
                for path, name in self.body_names.items()}

    def obstacles(self):
        """Export enabled scene colliders, in the same base coordinates as the robot."""
        from curobo.scene import Mesh, Scene

        cache = UsdGeom.XformCache()
        inverse = np.linalg.inv(self.root_world)
        obstacles = []
        body_poses = {}
        for prim in collision_prims(self.robot.GetStage().GetPseudoRoot()):
            path = prim.GetPath()
            if path.HasPrefix(self.robot.GetPath()):
                continue
            mesh = trimesh.util.concatenate(collision_meshes(prim))
            world = np.asarray(cache.GetLocalToWorldTransform(prim)).T
            body = prim
            while body and not body.IsPseudoRoot() and not body.HasAPI(UsdPhysics.RigidBodyAPI):
                body = body.GetParent()
            if self.physics_view is not None and body and body.HasAPI(UsdPhysics.RigidBodyAPI):
                key = str(body.GetPath())
                if key not in body_poses:
                    if key not in self.obstacle_views:
                        view = self.physics_view.create_rigid_body_view(key)
                        if view.count != 1:
                            raise ValueError(f'No unique live physics body for planning obstacle {key}.')
                        self.obstacle_views[key] = view
                    value = self.obstacle_views[key].get_transforms()[0].detach().cpu().numpy()
                    body_poses[key] = pose_matrix(value[:3], value[[6, 3, 4, 5]])
                authored = np.asarray(cache.GetLocalToWorldTransform(body)).T
                world = body_poses[key] @ np.linalg.inv(authored) @ world
            matrix = inverse @ world
            # USD mounts may contain scale/shear; bake that into geometry and keep
            # a rigid pose so cuRobo can update moving obstacles without stale meshes.
            rotation, stretch = polar(matrix[:3, :3])
            if np.linalg.det(rotation) < 0:
                rotation[:, 0] *= -1
                stretch[0] *= -1
            geometry_transform = np.eye(4)
            geometry_transform[:3, :3] = stretch
            mesh.apply_transform(geometry_transform)
            quaternion = Rotation.from_matrix(rotation).as_quat()[[3, 0, 1, 2]]
            pose = np.r_[matrix[:3, 3], quaternion].tolist()
            obstacles.append(Mesh(name=str(path), pose=pose,
                                  vertices=mesh.vertices.tolist(), faces=mesh.faces.tolist()))
        return Scene(mesh=obstacles)


def collision_prims(root):
    stage = root.GetStage()
    # PhysX cooking may author cache attributes and resync a mesh prim.
    paths = [str(p.GetPath()) for p in Usd.PrimRange(root, Usd.TraverseInstanceProxies())
             if p.HasAPI(UsdPhysics.CollisionAPI) and UsdPhysics.CollisionAPI(p).GetCollisionEnabledAttr().Get()]
    for path in paths:
        yield stage.GetPrimAtPath(path)


def collision_meshes(prim):
    """Read PhysX's convex pieces, or construct the USD primitive locally."""
    if prim.IsA(UsdGeom.Mesh):
        approximation = UsdPhysics.MeshCollisionAPI(prim).GetApproximationAttr().Get()
        if approximation in ('convexHull', 'convexDecomposition'):
            from omni.physx import get_physx_cooking_interface
            from omni.physx.bindings._physx import PhysxCollisionRepresentationResult
            from pxr import UsdUtils, PhysicsSchemaTools
            cache = UsdUtils.StageCache.Get()
            stage_id = cache.GetId(prim.GetStage())
            if not stage_id.IsValid():
                stage_id = cache.Insert(prim.GetStage())
            result = []
            # Keep the stage registered for the lifetime of its physics/model.
            get_physx_cooking_interface().request_convex_collision_representation(
                stage_id=stage_id.ToLongInt(), collision_prim_id=PhysicsSchemaTools.sdfPathToInt(prim.GetPath()),
                run_asynchronously=False, on_result=lambda status, parts: result.append((status, parts)))
            if not result or result[0][0] != PhysxCollisionRepresentationResult.RESULT_VALID:
                raise ValueError(f'{prim.GetPath()}: PhysX could not provide its collision geometry.')
            return [trimesh.convex.convex_hull(np.asarray([tuple(v) for v in part.vertices]))
                    for part in result[0][1]]
        usd = UsdGeom.Mesh(prim)
        indices = np.asarray(usd.GetFaceVertexIndicesAttr().Get())
        faces, offset = [], 0
        for count in usd.GetFaceVertexCountsAttr().Get():
            face = indices[offset:offset + count]
            faces.extend((face[0], face[i], face[i + 1]) for i in range(1, count - 1))
            offset += count
        mesh = trimesh.Trimesh(np.asarray(usd.GetPointsAttr().Get()), faces, process=False)
        if usd.GetOrientationAttr().Get() == UsdGeom.Tokens.leftHanded:
            mesh.invert()
        return [mesh]
    if prim.IsA(UsdGeom.Cube):
        return [trimesh.creation.box(extents=[UsdGeom.Cube(prim).GetSizeAttr().Get()] * 3)]
    if prim.IsA(UsdGeom.Sphere):
        return [trimesh.creation.icosphere(subdivisions=3, radius=UsdGeom.Sphere(prim).GetRadiusAttr().Get())]
    builders = {"Cylinder": trimesh.creation.cylinder, "Capsule": trimesh.creation.capsule,
                "Cone": trimesh.creation.cone}
    if prim.GetTypeName() in builders:
        mesh = builders[prim.GetTypeName()](radius=prim.GetAttribute('radius').Get(),
                                            height=prim.GetAttribute('height').Get())
        axis = np.eye(3)['XYZ'.index(prim.GetAttribute('axis').Get())]
        mesh.apply_transform(trimesh.geometry.align_vectors([0, 0, 1], axis))
        return [mesh]
    raise ValueError(f'{prim.GetPath()}: unsupported planning collider {prim.GetTypeName()}.')


def _origin(parent, matrix):
    ET.SubElement(parent, 'origin', xyz=' '.join(map(str, matrix[:3, 3].round(9))),
                  rpy=' '.join(map(str, Rotation.from_matrix(matrix[:3, :3]).as_euler('xyz').round(9))))


@contextmanager
def _fitting_randomness():
    """Reproduce collision models without advancing a task's random streams."""
    import torch
    state = np.random.get_state()
    with torch.random.fork_rng(devices=[torch.cuda.current_device()]):
        np.random.seed(42)
        torch.random.default_generator.manual_seed(42)
        torch.cuda.manual_seed(42)
        try:
            yield
        finally:
            np.random.set_state(state)


@_fitting_randomness()
def build_robot_config(kin):
    """Use cuRobo's sphere fitter on the current assembly's PhysX geometry."""
    from curobo.sphere_fit import fit_spheres_to_mesh, SphereFitType

    stage, cache = kin.robot.GetStage(), UsdGeom.XformCache()
    bodies = list(kin.roots) + [r['child'] for r in kin.records]
    names = {p: p.rsplit('/', 1)[-1] for p in bodies}
    if len(set(names.values())) != len(names):
        raise ValueError('Robot rigid-body names must be unique for planning.')
    meshes = {}
    for prim in collision_prims(kin.robot):
        body = next((p for p in sorted(bodies, key=len, reverse=True)
                     if prim.GetPath().HasPrefix(p)), None)
        if body is None:
            raise ValueError(f'{prim.GetPath()}: collider has no robot body.')
        relative = cache.GetLocalToWorldTransform(prim) * cache.GetLocalToWorldTransform(stage.GetPrimAtPath(body)).GetInverse()
        for mesh in collision_meshes(prim):
            mesh.apply_transform(np.asarray(relative).T)
            mesh.vertices = mesh.vertices.round(9)
            meshes.setdefault(names[body], []).append(mesh)
    parts = {name: sorted(items, key=lambda m: hashlib.sha256(m.export(file_type='stl')).digest())
             for name, items in meshes.items()}
    meshes = {name: trimesh.util.concatenate(items) for name, items in parts.items()}

    urdf = ET.Element('robot', name='active_bench')
    ET.SubElement(urdf, 'link', name='active_bench_root')
    for path, name in names.items():
        link = ET.SubElement(urdf, 'link', name=name)
        if name in meshes:
            for role in ('visual', 'collision'):
                geometry = ET.SubElement(ET.SubElement(link, role), 'geometry')
                ET.SubElement(geometry, 'mesh', filename=f'{name}.stl')
    for path, transform in kin.roots.items():
        joint = ET.SubElement(urdf, 'joint', name=f'root_{names[path]}', type='fixed')
        ET.SubElement(joint, 'parent', link='active_bench_root')
        ET.SubElement(joint, 'child', link=names[path])
        _origin(joint, transform)
    mimics = set()
    for record in kin.records:
        # USD has an origin on both bodies; a fixed URDF helper preserves body1.
        helper = f"joint_frame_{record['name']}"
        ET.SubElement(urdf, 'link', name=helper)
        joint = ET.SubElement(urdf, 'joint', name=record['name'], type=record['kind'])
        ET.SubElement(joint, 'parent', link=names[record['parent']])
        ET.SubElement(joint, 'child', link=helper)
        _origin(joint, record['a'])
        if record['kind'] != 'fixed':
            effort = record['effort']
            usd_joint = kin.joint_prims[record['name']].GetPrim()
            for relation in usd_joint.GetRelationships():
                if relation.GetName().startswith('physxMimicJoint:') and relation.GetName().endswith(':referenceJoint'):
                    reference, = relation.GetTargets()
                    prefix = relation.GetName().rsplit(':', 1)[0]
                    gearing = usd_joint.GetAttribute(prefix + ':gearing').Get()
                    offset = usd_joint.GetAttribute(prefix + ':offset').Get()
                    factor = np.pi / 180 if record['kind'] == 'revolute' else 1.
                    ET.SubElement(joint, 'mimic', joint=reference.name, multiplier=str(-gearing), offset=str(-offset * factor))
                    mimics.add(record['name'])
                    # The follower has no motor; URDF's positive limit belongs to its driver.
                    effort = kin.by_name[reference.name]['effort']
            ET.SubElement(joint, 'axis', xyz=' '.join(map(str, record['axis'])))
            ET.SubElement(joint, 'limit', lower=str(record['limit'][0]), upper=str(record['limit'][1]),
                          velocity=str(record['max_velocity']), effort=str(effort))
        fixed = ET.SubElement(urdf, 'joint', name=f"body_{record['name']}", type='fixed')
        ET.SubElement(fixed, 'parent', link=helper)
        ET.SubElement(fixed, 'child', link=names[record['child']])
        _origin(fixed, record['b'])

    data = ET.tostring(urdf)
    digest = hashlib.sha256(b'active-bench-curobo-v8\0' + data)
    encoded = {name: mesh.export(file_type='stl') for name, mesh in meshes.items()}
    for name, contents in sorted(encoded.items()):
        digest.update(name.encode() + contents)
    directory = Path.home() / '.cache/active_bench/curobo' / digest.hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    urdf_path = directory / 'robot.urdf'
    urdf_path.write_bytes(data)
    for name, contents in encoded.items():
        (directory / f'{name}.stl').write_bytes(contents)
    sphere_path = directory / 'spheres.yaml'
    if sphere_path.exists():
        spheres = yaml.safe_load(sphere_path.read_text())
    else:
        # v0.9's clip operation adds a 20 mm buffer. Request 2 mm net clearance.
        clips = {names[p]: ((0, 0, 1), float(meshes[names[p]].bounds[0, 2]) + .002 - .020)
                 for p in kin.roots if names[p] in meshes}
        spheres = {}
        for name, items in parts.items():
            spheres[name] = []
            for mesh in items:
                thin = min(mesh.extents) < .1 * max(mesh.extents)
                count = max(32, int(np.ceil(mesh.area / (np.pi * .006 ** 2) * 2))) if thin else None
                fitted = fit_spheres_to_mesh(
                    mesh, num_spheres=count, sphere_density=4.,
                    fit_type=SphereFitType.SURFACE if thin else SphereFitType.VOXEL,
                    surface_radius=.006, clip_plane=clips.get(name))
                spheres[name].extend({'center': center, 'radius': radius} for center, radius in zip(
                    fitted.centers.cpu().tolist(), fitted.radii.cpu().tolist()))
        if not spheres or any(not spheres.get(name) for name in meshes):
            raise ValueError('cuRobo did not fit every robot collision body.')
        temporary = directory / 'spheres.tmp'
        temporary.write_text(yaml.safe_dump(spheres))
        temporary.replace(sphere_path)

    # Match PhysX joint collision exclusions, including explicitly filtered pairs.
    # Do not automatically ignore pairs just because a sampled posture collides.
    ignore = {name: set() for name in spheres}
    groups = {p: {p} for p in bodies}
    for record in kin.records:
        if record['kind'] == 'fixed':
            merged = groups[record['parent']] | groups[record['child']]
            for path in merged:
                groups[path] = merged
    for record in kin.records:
        parent, child = names[record['parent']], names[record['child']]
        joint = kin.joint_prims[record['name']]
        if not joint.GetCollisionEnabledAttr().Get() and parent in ignore and child in ignore:
            # Fixed adapters form one rigid assembly with the parent link.
            for a in groups[record['parent']]:
                for b in groups[record['child']]:
                    if names[a] in ignore and names[b] in ignore:
                        ignore[names[a]].add(names[b])
        # Opposing coupled fingers are allowed to touch when fully closed.
        # Keep their collisions against the arm, camera and world enabled.
        if record['name'] in mimics:
            for relation in joint.GetPrim().GetRelationships():
                if relation.GetName().startswith('physxMimicJoint:') and relation.GetName().endswith(':referenceJoint'):
                    reference, = relation.GetTargets()
                    driver = kin.by_name[reference.name]
                    if record['kind'] == 'prismatic' and driver['parent'] == record['parent']:
                        ignore[child].add(names[driver['child']])
    for path, name in names.items():
        rel = stage.GetPrimAtPath(path).GetRelationship('physics:filteredPairs')
        for target in rel.GetTargets() if rel else []:
            if str(target) in names and name in ignore:
                ignore[name].add(names[str(target)])
    cfg = dict(format_version=2.0, urdf_path=str(urdf_path), asset_root_path=str(directory),
               base_link='active_bench_root', tool_frames=[names[kin.planning_link_path]],
               collision_spheres=spheres, collision_link_names=list(spheres),
               collision_sphere_buffer=0.002,
               self_collision_ignore={n: sorted(v) for n, v in ignore.items()},
               # The extra world clearance must not shrink mechanical joint gaps.
               self_collision_buffer={n: -0.002 for n in spheres},
               lock_joints={n: kin.defaults[n] for n in kin.gripper_names if n not in mimics},
               cspace=dict(joint_names=list(kin.arm_names), default_joint_position=kin.home.tolist(),
                           cspace_distance_weight=[1.] * len(kin.arm_names),
                           null_space_weight=[1.] * len(kin.arm_names)))
    return {'robot_cfg': {'kinematics': cfg}}, names
