"""Small physics-only fixtures using benchmark gravity, timestep and contact reporting."""

from contextlib import contextmanager
import json
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation
import torch
import yaml

from env.paths import ASSETS
from env.scene.composition import compose_scene
from env.simulation.config import SimulationSettings
from env.simulation.runtime import SimulationRuntime
from tasks.core.base_task import ObjectConfig, place_object, report_contacts
from tasks.core.contact_sensors import Contacts, ContactState
from tasks.registry import load_task
from test.layouts.bank import seeds_for


def scene(ctx):
    ctx.new_stage()
    stage = ctx.get_stage()
    compose_scene(stage)
    return stage


@contextmanager
def physics():
    import carb

    sim = SimulationRuntime.create(SimulationSettings())
    try:
        sim.initialize()
        carb.settings.get_settings().set_bool("/physics/disableContactProcessing", False)
        yield sim
    finally:
        sim.stop()


def add(stage, name, asset, x, y, z=0., yaw=0.):
    spec = ObjectConfig(asset=asset, position=(x*.001, y*.001, .76504 + z*.001), yaw=yaw)
    prim = place_object(stage, name, spec)
    report_contacts(prim)
    return prim


def check_mass(body, asset, key):
    data = yaml.safe_load((ASSETS / "object" / asset / "properties.yaml").read_text())
    expected = data["bodies"][str(key)]
    mass = body.data.default_mass.item() * 1000
    com = body.root_physx_view.get_coms()[0, :3].cpu().numpy() * 1000
    inertia = body.data.default_inertia.cpu().numpy().reshape(3, 3)
    np.testing.assert_allclose(mass, expected["mass_g"], rtol=1e-6)
    np.testing.assert_allclose(com, expected["com_mm"], atol=.00002)
    np.testing.assert_allclose(inertia, expected["inertia_at_com_kg_m2"], atol=inertia.max()*3e-6)


def pose(x=0., y=0., z=0., *, yaw=0., tilt=0.):
    frame = np.eye(4)
    frame[:3, 3] = np.array([x, y, z]) / 1000
    frame[:3, :3] = Rotation.from_euler("zx", [yaw, tilt], degrees=True).as_matrix()
    return frame


class Body:
    def __init__(self, matrix):
        self.data = SimpleNamespace(root_lin_vel_w=torch.zeros(1, 3), root_ang_vel_w=torch.zeros(1, 3))
        self.set(matrix)

    def set(self, matrix):
        x, y, z, w = Rotation.from_matrix(matrix[:3, :3]).as_quat()
        self.data.root_link_pose_w = torch.tensor([[*matrix[:3, 3], w, x, y, z]])


class Episode:
    """Load the sampled USD and present explicit states to the scorer, independent of physics tests."""

    def __init__(self, name, seed=0):
        from pxr import Usd, UsdGeom, UsdPhysics

        self.task = task = load_task(name)
        self.stage = stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=seed)
        cache = UsdGeom.XformCache()
        self.start = {str(p.GetPath()).removeprefix("/World/"): np.array(cache.GetLocalToWorldTransform(p)).T
                      for p in stage.Traverse() if p.HasAPI(UsdPhysics.RigidBodyAPI)}
        self.bodies = {k: Body(v) for k, v in self.start.items()}
        self.sim = SimpleNamespace(physics_steps=0, settings=SimpleNamespace(decimation=1, dt=.004),
                                   scene=SimpleNamespace(articulations={},
                                                         rigid_objects={"/World/"+k: b for k, b in self.bodies.items()}))
        self.fingers, self.loads = {}, {}

        def bind(view, sim, path, *supports):
            name = path.removeprefix("/World/")

            def read(threshold):
                n = self.fingers.get(name, 0)
                contact = np.zeros((len(supports), 3))
                for i, support in enumerate(supports):
                    contact[i, 2] = self.loads.get((name, support.removeprefix("/World/")), 0.)
                return ContactState(contact, n > 0, n == 2, not n)

            view.read = read

        with patch.object(Contacts, "__init__", bind):
            task.reset(self.sim)
        assert not self.tick().success

    def tick(self, n=1):
        for _ in range(n):
            self.sim.physics_steps += 1
            result = self.task.evaluate()
        json.dumps(result.metrics, allow_nan=False)
        return result

    def hold(self, name, height=56):
        self.bodies[name].set(self.start[name] @ pose(z=height))
        self.fingers[name] = 2
        self.tick()
        self.fingers.clear()

    def wait(self):
        return self.tick(2+round(self.task.config.success.stable_s / self.sim.settings.dt))


def ram(stage, name, pos, size=None, angle=0.):
    """A contact pad or a non-colliding guide carriage."""
    from pxr import Gf, PhysxSchema, UsdGeom, UsdPhysics

    obj = UsdGeom.Xform.Define(stage, "/World/"+name)
    obj.AddTranslateOp().Set(Gf.Vec3d(*pos))
    obj.AddRotateYOp().Set(angle)
    prim = obj.GetPrim()
    UsdPhysics.RigidBodyAPI.Apply(prim)
    engine = PhysxSchema.PhysxRigidBodyAPI.Apply(prim)
    engine.CreateSolverPositionIterationCountAttr(48)
    engine.CreateSolverVelocityIterationCountAttr(4)
    mass = UsdPhysics.MassAPI.Apply(prim)
    mass.CreateMassAttr(.055)
    if size is None:
        mass.CreateDiagonalInertiaAttr(Gf.Vec3f(.00001))
    else:
        pad = UsdGeom.Cube.Define(stage, obj.GetPath().AppendChild("Pad"))
        pad.CreateSizeAttr(1.)
        pad.AddScaleOp().Set(Gf.Vec3f(*size))
        UsdPhysics.CollisionAPI.Apply(pad.GetPrim())
        PhysxSchema.PhysxCollisionAPI.Apply(pad.GetPrim()).CreateContactOffsetAttr(.0008)
    return obj


def slide(stage, body, parent, axis, anchor, kp, kd, force, rotation=0):
    from pxr import Gf, UsdPhysics

    joint = UsdPhysics.PrismaticJoint.Define(stage, body.GetPath().AppendChild("Drive"))
    if parent:
        joint.CreateBody0Rel().SetTargets([parent.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*anchor))
    joint.CreateBody1Rel().SetTargets([body.GetPath()])
    if rotation:
        q = Gf.Quatf(np.cos(rotation/2), 0, 0, np.sin(rotation/2))
        joint.CreateLocalRot0Attr(q)
        joint.CreateLocalRot1Attr(q)
    joint.CreateAxisAttr(axis)
    motor = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "linear")
    motor.CreateTypeAttr("force")
    motor.CreateMaxForceAttr(force)
    motor.CreateStiffnessAttr(kp)
    motor.CreateDampingAttr(kd)
    return motor.CreateTargetPositionAttr(0.)


def check_view_change(test, name, targets):
    """Verify whole cues outside all initial frusta and inside the named physical head view.

    This is a geometric framing check. Resolve occlusion, legibility and glare in native RGB.
    """
    from pxr import Gf, Usd, UsdGeom

    from env.environment import Environment
    from test.demos.kinematics import TABLE_HEIGHT, offline_chains
    from test.demos.views import load_views

    task = load_task(name)
    env = Environment()
    scene = env.compose(Usd.Stage.CreateInMemory(), limits=task.config.scene_limits)
    cameras = ("cam_head", "cam_left_wrist", "cam_right_wrist")
    home = {key: env.cameras.get_camera(scene, key).GetCamera(0).frustum for key in cameras}
    views = load_views(name)
    arm = offline_chains()["C"]
    aimed = {}
    for view in targets:
        matrix = arm.fk(views[view]["q"][-1])
        matrix[2, 3] += TABLE_HEIGHT
        matrix[:3, 3] *= .001
        frustum = Gf.Frustum(home["cam_head"])
        frustum.SetPositionAndRotationFromMatrix(Gf.Matrix4d(matrix.T.tolist()))
        aimed[view] = frustum
    for seed in seeds_for(name):
        stage = Usd.Stage.CreateInMemory()
        task.setup(stage, seed=seed)
        bounds = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
        for view, paths_in_view in targets.items():
            paths = paths_in_view(task) if callable(paths_in_view) else paths_in_view
            for path in paths:
                with test.subTest(seed=seed, view=view, target=path):
                    box = bounds.ComputeWorldBound(stage.GetPrimAtPath("/World/"+path))
                    for camera, frustum in home.items():
                        test.assertFalse(frustum.Intersects(box), camera)
                    extents = box.ComputeAlignedBox()
                    for i in range(8):
                        test.assertTrue(aimed[view].Intersects(extents.GetCorner(i)))
