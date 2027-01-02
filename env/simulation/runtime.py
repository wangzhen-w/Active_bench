"""Run Isaac Lab scenes, restore episode states, and advance physics/rendering.

This module owns the simulation lifecycle. It does not load robot assets or
choose motion paths; the environment supplies the stage and motion supplies targets.
"""

from contextlib import contextmanager
import math
import traceback


def create_application(settings=None):
    # cuRobo 0.9 needs Warp >=1.13, while Isaac 5.1 still imports names moved
    # in Warp 1.13. Restore those import paths for the pinned versions only;
    # the implementation remains the installed NVIDIA Warp implementation.
    import importlib
    import sys
    import warnings
    import warp
    for name in ('context', 'types', 'torch', 'utils'):
        module = importlib.import_module(f'warp._src.{name}')
        setattr(warp, name, module)
        sys.modules[f'warp.{name}'] = module
    warp.utils.warn = warnings.warn
    # omni.warp 1.8 reads the old logging flag during extension registration.
    warp.config.quiet = False
    warp.config.verbose = False
    from isaaclab.app import AppLauncher

    # Fast shutdown exits with code 0 even after a Python exception.
    launcher = AppLauncher({'headless': True, 'enable_cameras': True,
                            'experience': 'isaacsim.exp.base.python.kit',
                            'fast_shutdown': False, **(settings or {})})
    import omni.usd

    if omni.usd.get_context().get_stage() is None:
        omni.usd.get_context().new_stage()
    return launcher.app


@contextmanager
def application(renderer_gpu=0):
    """Own one standalone Kit process. Use only at the command-line entry point."""
    # Finish the current RGB and instance renders before reading the live camera pose.
    app = create_application({"experience": "isaacsim.exp.base.zero_delay.kit",
                              "multi_gpu": False, "disable_viewport_updates": True,
                              "kit_args": f"--/renderer/activeGpu={renderer_gpu}", "fast_shutdown": True})
    try:
        yield
    except BaseException:
        # Fast Kit shutdown exits during close(). Preserve Python errors in the shell.
        import omni.kit.app
        traceback.print_exc()
        omni.kit.app.get_app().post_uncancellable_quit(1)
        raise
    finally:
        app.close()


SOLVER_POSITION_ITERATION_COUNT = 32
SOLVER_VELOCITY_ITERATION_COUNT = 4


def apply_rate_limit(settings):
    """Apply Kit's wall-clock limiter at startup and after simulation initialization."""
    import carb

    kit = carb.settings.get_settings()
    kit.set_int("/app/runLoops/main/rateLimitFrequency", settings.rate_limit_frequency)
    kit.set_bool("/app/runLoops/main/rateLimitEnabled", settings.rate_limit_enabled)


def apply_render_preset(settings):
    """Camera-only runs have no SimulationContext to load Isaac Lab's RTX preset."""
    import tomllib
    from pathlib import Path

    import carb
    from flatdict import FlatDict
    from isaaclab import ISAACLAB_EXT_DIR

    kit = carb.settings.get_settings()
    mode = kit.get("/isaaclab/rendering/rendering_mode") or settings.rendering_mode
    if mode not in ("performance", "balanced", "quality"):
        raise ValueError(f"Unknown Isaac Lab rendering mode {mode!r}.")
    path = Path(ISAACLAB_EXT_DIR).parents[1] / "apps" / "rendering_modes" / f"{mode}.kit"
    with path.open("rb") as stream:
        preset = FlatDict(tomllib.load(stream), delimiter="/")
    for key, value in preset.items():
        kit.set("/" + key, value)


def configure_robot_dynamics(robot):
    """Set benchmark solver defaults and gravity; drives come from the robot USD."""
    from pxr import PhysxSchema, Usd, UsdPhysics

    for prim in Usd.PrimRange(robot):
        if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
            api = PhysxSchema.PhysxArticulationAPI.Apply(prim)
            api.CreateSolverPositionIterationCountAttr(SOLVER_POSITION_ITERATION_COUNT)
            api.CreateSolverVelocityIterationCountAttr(SOLVER_VELOCITY_ITERATION_COUNT)
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            PhysxSchema.PhysxRigidBodyAPI.Apply(prim).CreateDisableGravityAttr(False)


def _scene_config(stage):
    """Bind Lab assets to the assembled USD, retaining its poses and drive settings."""
    from isaaclab.actuators import ImplicitActuatorCfg
    from isaaclab.assets import ArticulationCfg, RigidObject, RigidObjectCfg
    from isaaclab.scene import InteractiveSceneCfg
    from pxr import Usd, UsdGeom, UsdPhysics

    class KinematicFixture(RigidObject):
        # Lab 2.3 resets every rigid object's velocity. PhysX rejects even a
        # zero velocity write on kinematic fixtures. Their pose sets the state.
        def write_root_velocity_to_sim(self, root_velocity, env_ids=None):
            if root_velocity.any():
                raise ValueError("A kinematic fixture cannot be given a reset velocity.")

    cfg = InteractiveSceneCfg(num_envs=1, env_spacing=0., replicate_physics=False,
                              filter_collisions=False)
    robots = [prim for prim in stage.Traverse() if prim.GetRelationship("activeBench:fixedBase")]
    robot_paths = [prim.GetPath() for prim in robots]
    cache = UsdGeom.XformCache()
    for prim in stage.Traverse():
        path = prim.GetPath()
        if prim in robots:
            root_path, = prim.GetRelationship("activeBench:fixedBase").GetTargets()
            pose = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(root_path))
            positions, velocities = {}, {}
            for joint in Usd.PrimRange(prim):
                angular = joint.IsA(UsdPhysics.RevoluteJoint)
                if not angular and not joint.IsA(UsdPhysics.PrismaticJoint):
                    continue
                kind, scale = ("angular", math.pi / 180) if angular else ("linear", 1.)
                position = joint.GetAttribute(f"state:{kind}:physics:position").Get()
                if position is None:
                    position = UsdPhysics.DriveAPI.Get(joint, kind).GetTargetPositionAttr().Get()
                positions[joint.GetName()] = (position or 0.) * scale
                velocities[joint.GetName()] = (joint.GetAttribute(f"state:{kind}:physics:velocity").Get() or 0.) * scale
            rotation = pose.ExtractRotationQuat().GetNormalized()
            asset = ArticulationCfg(
                prim_path=str(path), spawn=None,
                init_state=ArticulationCfg.InitialStateCfg(
                    pos=tuple(pose.ExtractTranslation()), rot=(rotation.GetReal(), *rotation.GetImaginary()),
                    joint_pos=positions, joint_vel=velocities),
                actuators={"joints": ImplicitActuatorCfg(joint_names_expr=[".*"], stiffness=None, damping=None)},
            )
        elif prim.HasAPI(UsdPhysics.RigidBodyAPI) and not any(path.HasPrefix(root) for root in robot_paths):
            pose = cache.GetLocalToWorldTransform(prim)
            rotation = pose.ExtractRotationQuat().GetNormalized()
            body = UsdPhysics.RigidBodyAPI(prim)
            asset = RigidObjectCfg(
                class_type=KinematicFixture if body.GetKinematicEnabledAttr().Get() else RigidObject,
                prim_path=str(path), spawn=None,
                init_state=RigidObjectCfg.InitialStateCfg(
                    pos=tuple(pose.ExtractTranslation()), rot=(rotation.GetReal(), *rotation.GetImaginary()),
                    lin_vel=tuple(body.GetVelocityAttr().Get()),
                    ang_vel=tuple(math.radians(value) for value in body.GetAngularVelocityAttr().Get())),
            )
        else:
            continue
        setattr(cfg, str(path), asset)
    return cfg


class SimulationRuntime:
    """Advance physical states; extra render updates never advance physics."""

    def __init__(self, settings, context, scene):
        self.settings = settings
        self.control_dt = settings.dt * settings.decimation
        self.rendering_dt = settings.dt * settings.render_interval
        self.render_fps = 1.0 / self.rendering_dt
        self.context = context
        self.scene = scene
        self.physics_steps = 0
        self._time_origin = context.current_time
        self._joint_compensators = []
        self._visual_updates = []
        self._initial_state = None

    @classmethod
    def create(cls, settings, *, device="cpu"):
        import omni.usd
        from isaaclab.scene import InteractiveScene
        from isaaclab.sim import PhysxCfg, RenderCfg, SimulationCfg, SimulationContext
        from pxr import PhysxSchema, UsdGeom, UsdPhysics

        stage = omni.usd.get_context().get_stage()
        if not stage:
            raise ValueError("Compose and open a stage before creating its physics runtime.")
        if not math.isclose(UsdGeom.GetStageMetersPerUnit(stage), 1.0):
            raise ValueError("The benchmark physics runtime requires metre-based stages.")
        previous = SimulationContext.instance()
        if previous is not None and not previous.is_stopped():
            raise RuntimeError("Stop the current simulation before creating another runtime.")
        for prim in stage.Traverse():
            if prim.GetRelationship("activeBench:fixedBase"):
                configure_robot_dynamics(prim)
        scenes = [prim for prim in stage.Traverse() if prim.IsA(UsdPhysics.Scene)]
        if len(scenes) > 1:
            raise ValueError("A benchmark environment must have exactly one physics scene.")
        path = str(scenes[0].GetPath()) if scenes else "/World/PhysicsScene"
        if previous is not None:
            SimulationContext.clear_instance()
        context = SimulationContext(SimulationCfg(
            physics_prim_path=path, dt=settings.dt, render_interval=settings.render_interval,
            gravity=settings.gravity, device=device,
            physx=PhysxCfg(solver_type=1, enable_ccd=True),
            render=RenderCfg(rendering_mode=settings.rendering_mode, antialiasing_mode=settings.antialiasing),
        ))
        # Isaac Lab 2.3.0 does not expose this Isaac Sim 5.1 PhysX setting in its config.
        PhysxSchema.PhysxSceneAPI(stage.GetPrimAtPath(path)).CreateEnableExternalForcesEveryIterationAttr(True)
        scene = InteractiveScene(_scene_config(stage))
        # SimulationContext derives a rate limit from rendering_dt during setup.
        apply_rate_limit(settings)
        return cls(settings, context, scene)

    def initialize(self):
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        self.context.reset()
        self._initial_state = self.scene.get_state()
        # Use authored defaults, excluding motion during the simulator's setup steps.
        for kind, assets in (("articulation", self.scene.articulations), ("rigid_object", self.scene.rigid_objects)):
            for path, asset in assets.items():
                state = self._initial_state[kind][path]
                state["root_pose"] = asset.data.default_root_state[:, :7].clone()
                state["root_velocity"] = asset.data.default_root_state[:, 7:].clone()
                if kind == "articulation":
                    state["joint_position"] = asset.data.default_joint_pos.clone()
                    state["joint_velocity"] = asset.data.default_joint_vel.clone()
        self._joint_compensators = [
            JointCompensation(stage.GetPrimAtPath(path), arm)
            for path, arm in self.scene.articulations.items()
            if stage.GetPrimAtPath(path).GetAttribute("activeBench:gravityCompensation").Get()
        ]
        self.reset()
        # Physics/timeline initialization can overwrite Kit's main-loop settings.
        apply_rate_limit(self.settings)

    def reset(self, state=None):
        """Restore a scene snapshot, or the authored episode start, through Isaac Lab."""
        if self._initial_state is None:
            raise RuntimeError("Initialize the simulation before resetting its state.")
        self.scene.reset()
        self.scene.reset_to(self._initial_state if state is None else state)
        self.context.forward()
        self.scene.update(0.)
        self._time_origin = self.context.current_time
        self.physics_steps = 0

    @property
    def current_time(self):
        return self.context.current_time - self._time_origin

    def add_visual_update(self, update):
        """Refresh geometry from the last completed physics step before each exposure."""
        self._visual_updates.append(update)

    def render(self):
        for update in self._visual_updates:
            update()
        self.context.render()

    def step(self, *, render=True, on_render=None):
        """Take one control step and optionally capture each scheduled render."""
        if not self.context.is_playing():
            raise RuntimeError("Start the simulation before stepping it.")
        rendered = False
        for _ in range(self.settings.decimation):
            self.scene.write_data_to_sim()
            try:
                for controller in self._joint_compensators:
                    controller.apply()
                self.context.step(render=False)
            finally:
                # Wait for step() to fetch the result before changing drive targets.
                for controller in self._joint_compensators:
                    controller.restore()
            self.scene.update(self.settings.dt)
            self.physics_steps += 1
            if render and self.physics_steps % self.settings.render_interval == 0:
                self.render()
                rendered = True
                if on_render is not None:
                    on_render(self.current_time)
        return rendered

    def stop(self):
        self._visual_updates.clear()
        self.context.clear_all_callbacks()
        self.context.clear_instance()
        self.context.stop()
        self._joint_compensators = []


class JointCompensation:
    """Add feedforward torque through the existing, force-limited implicit drive."""

    def __init__(self, robot, articulation):
        from pxr import Usd, UsdPhysics
        import torch

        self.view = articulation.root_physx_view
        if not self.view.shared_metatype.fixed_base:
            raise ValueError(f"{robot.GetPath()}: joint compensation requires a fixed base.")
        self.indices = torch.arange(self.view.count, device=articulation.device, dtype=torch.long)
        names = self.view.shared_metatype.dof_names
        self.joints = []
        for prim in Usd.PrimRange(robot):
            if not prim.IsA(UsdPhysics.RevoluteJoint):
                continue
            drive = UsdPhysics.DriveAPI.Get(prim, "angular")
            if not drive:
                continue
            if drive.GetTypeAttr().Get() != "force":
                raise ValueError(f"{prim.GetPath()}: compensation requires a force drive.")
            self.joints.append(names.index(prim.GetName()))
        self.coriolis = bool(robot.GetAttribute("activeBench:coriolisCompensation").Get())
        self.targets = None
        self.compensated_targets = None

    def apply(self):
        import torch

        # Read live stiffness so switching a joint to effort control (Kp=0)
        # also disables its position-drive compensation.
        torque = self.view.get_gravity_compensation_forces().clone()
        stiffness = self.view.get_dof_stiffnesses().to(torque.device)
        if self.coriolis:
            torque += self.view.get_coriolis_and_centrifugal_compensation_forces()
        offset = torch.zeros_like(torque)
        joints = self.joints
        offset[:, joints] = torch.where(stiffness[:, joints] > 0,
                                         torque[:, joints] / stiffness[:, joints], 0.)
        self.targets = self.view.get_dof_position_targets().clone()
        # Kp * (q_target + tau_ff/Kp - q) adds tau_ff inside the drive's
        # existing total effort limit; a separate effort would bypass it.
        self.compensated_targets = self.targets + offset
        self.view.set_dof_position_targets(self.compensated_targets, self.indices)

    def restore(self):
        import torch

        # Remove only our temporary offset; preserve any newer command.
        if self.targets is not None:
            current = self.view.get_dof_position_targets().clone()
            restored = torch.where(current == self.compensated_targets, self.targets, current)
            self.view.set_dof_position_targets(restored, self.indices)
            self.targets = None
            self.compensated_targets = None
