"""One Gymnasium environment per Isaac Sim process."""

from contextlib import ExitStack
import string
import warnings

import gymnasium as gym
from gymnasium import spaces
import numpy as np
from scipy.spatial.transform import Rotation

from env.camera.observation import CameraObservations, vision_space
from env.environment import Environment
from env.motion.control import action_space, commands, joint_state
from env.robot.config import DEFAULT_ROBOT_CONFIG
from env.seed import validate_seed
from tasks.registry import load_task
from tasks.rounds import resolve_layout


def _check_initial_observation(space, value, path="observation"):
    if isinstance(space, spaces.Dict) and isinstance(value, dict):
        if value.keys() != space.spaces.keys():
            raise RuntimeError(f"Invalid fields in {path}, got {sorted(value)}, expected {sorted(space.spaces)}")
        for name, field in space.spaces.items():
            _check_initial_observation(field, value[name], f"{path}.{name}")
        return
    if isinstance(value, np.ndarray):
        # A depth reading at infinity is valid when there is no surface along a ray.
        if not path.endswith(".depth") and not np.isfinite(value).all():
            raise RuntimeError(f"Non-finite initial data in {path}")
        received = f"shape {value.shape}, dtype {value.dtype}"
    else:
        received = repr(value)
    if not space.contains(value):
        raise RuntimeError(f"Invalid initial {path}, got {received}, expected {space}")


class TaskEnv(gym.Env):
    """One action and observation per rendered frame. Owns the current Isaac stage."""

    _viewfinder = None

    def __init__(self, task_name: str, *, robot_config=DEFAULT_ROBOT_CONFIG, fixed_camera=False,
                 measure_visibility=False, scene_mode="clean"):
        import carb
        import omni.usd

        if not carb.settings.get_settings().get("/app/hydraEngine/waitIdle"):
            warnings.warn("Asynchronous rendering can return images one frame behind the camera pose. "
                          "Start Isaac with env.simulation.runtime.application() or isaacsim.exp.base.zero_delay.kit.",
                          RuntimeWarning, stacklevel=2)
        if scene_mode not in ("clean", "random"):
            raise ValueError(f"Unknown scene mode {scene_mode!r}")
        self.scene_mode = scene_mode
        task = load_task(task_name)
        self.task_name, self.config = task_name, task.config
        self._task_type = type(task)
        if measure_visibility and not self.config.cue.paths:
            raise ValueError(f"{task_name} does not define mesh visibility diagnostics")
        self._cue = self.config.cue if measure_visibility else None
        self._env = Environment(robot_config=robot_config)
        self.robot_profile = self._env.robots.profile
        # A locked camera arm still has state and command slots. A stand has neither.
        self.fixed_camera = fixed_camera or self.robot_profile.fixed_camera is not None
        settings = self._env.simulation_settings
        self.dt = settings.dt * settings.render_interval
        self._ticks, remainder = divmod(settings.render_interval, settings.decimation)
        if remainder or not np.isclose(self.dt * self._env.observation_hz, 1.):
            raise ValueError("Each camera frame must span one render interval and a whole number of control steps")
        self._ctx = omni.usd.get_context()
        self._sim = self._cameras = self._task = None
        self._runtime = ExitStack()
        self._running = False
        # Establish the camera/action spaces before the first reset.
        self._compose(0 if self.scene_mode == "random" else None)
        self.action_space = action_space(self._arms)
        state = spaces.Dict({k: spaces.Box(-np.inf, np.inf, v.shape, np.float32)
                             for k, v in self.action_space.items()})
        self.observation_space = spaces.Dict({
            "instruction": spaces.Text(max_length=1024, charset=frozenset(string.printable + self.config.instruction)),
            "state": state,
            "vision": vision_space(self._env.cameras, self._stage),
        })

    def _compose(self, scene_seed):
        self._ctx.new_stage()
        self._stage = self._env.compose(self._ctx.get_stage(), mode=self.scene_mode,
                                        seed=scene_seed, limits=self.config.scene_limits)
        world = self._stage.GetDefaultPrim()
        # For evaluator reports only. The policy still receives just RGB(D), state and language.
        self.scene = world.GetCustomDataByKey("activeBench:environment")
        self._arms = {name: self._env.create_motion(world, name) for name in self._env.robots.instances}

    def reset(self, *, seed=None, options=None):
        """Replay a layout by seed, or select a zero-based experiment round via options["round"]."""
        import carb

        options = {} if options is None else options
        if not isinstance(options, dict) or options.keys() - {"scene_seed", "round"}:
            raise ValueError("Expected reset options round and/or scene_seed")
        seed = resolve_layout(self.task_name, seed, options)
        super().reset(seed=seed)
        scene_seed = options.get("scene_seed", seed if self.scene_mode == "random" else None)
        if self.scene_mode == "clean" and "scene_seed" in options:
            raise ValueError("scene_seed requires random scene mode")
        if self.scene_mode == "random":
            validate_seed(scene_seed, "scene")
        if self._task is not None or self.scene.get("seed") != scene_seed:
            self.close()
        if self._stage is None:
            self._compose(scene_seed)
        self._task = self._task_type(self.config)
        try:
            self._task.setup(self._stage, seed=seed)
            self._env.configure_runtime()
            self._sim = sim = self._env.create_simulation()
            self._runtime.enter_context(self._task.simulation_options(self._stage))
            sim.initialize()
            carb.settings.get_settings().set_bool("/physics/disableContactProcessing", False)
            for arm in self._arms.values():
                arm.initialize(sim)
            self._cameras = CameraObservations(self._env, self._cue)
            self._cameras.initialize(self._stage, self._arms)
            self._viewfinder = self._task.viewfinder
            if self._viewfinder is not None:
                self._viewfinder.initialize(self._stage)
            for _ in range(16):
                sim.render()
            self._cameras.wait_for_streams(sim.render)
            if self._viewfinder is not None:
                self._viewfinder.update(warmup_render=sim.render)
            # A late camera's first RGB buffer can precede the table and room textures.
            for _ in range(24):
                sim.render()
            self._task.settle(sim, round(.4 / self.dt) * self._ticks)
            self._task.reset(sim)
            self._steps = 0
            self._head_travel = 0.
            self._head_rotation = 0.
            self._last_head = None
            obs = self._observe()
            _check_initial_observation(self.observation_space, obs)
            self._running = True
            return obs, {}
        except Exception:
            self.close()
            raise

    def _observe(self):
        vision = self._cameras.capture(self._steps)
        if self._viewfinder is not None:
            self._viewfinder.update()
        # Measure travel from the simulator without passing its world poses to a policy.
        head = self._cameras.poses["cam_head"]().copy()
        if self._last_head is not None:
            self._head_travel += float(np.linalg.norm(head[:3, 3] - self._last_head[:3, 3]))
            rotation = self._last_head[:3, :3].T @ head[:3, :3]
            self._head_rotation += float(Rotation.from_matrix(rotation).magnitude())
        self._last_head = head
        return {"instruction": self._task.instruction, "vision": vision, "state": joint_state(self._arms)}

    def _control_tick(self, plans, tick):
        """Interpolate joint targets and evaluate contacts at the control rate."""
        for arm, start, delta, velocity in plans:
            arm.command(start + (tick / self._ticks) * delta, velocity)
        self._task.before_step()
        self._sim.step()
        self._task.evaluate()

    def step(self, action):
        if not self._running:
            raise gym.error.ResetNeeded("Call reset() before stepping a new episode")
        plans = commands(action, self._arms, self.action_space, self.dt, self.fixed_camera)
        for tick in range(1, self._ticks + 1):
            self._control_tick(plans, tick)
        self._steps += 1
        obs = self._observe()
        # Do not act as an oracle while a policy sweeps a dial or tries bins in succession.
        if self._task.outcome.failure is None and self._steps < self.config.max_steps:
            return obs, 0., False, False, {}
        info = self.finish()
        terminated = info["reason"] != "timeout"
        return obs, float(info["success"]), terminated, not terminated, info

    def finish(self):
        """Submit the last observed state. No extra simulation ticks or privileged feedback."""
        if not self._running:
            raise gym.error.ResetNeeded("Call reset() before submitting a new episode")
        self._running = False
        outcome = self._task.outcome
        success = self._task.check_success()
        reason = "timeout" if self._steps >= self.config.max_steps else "incomplete"
        return dict(success=success, reason="success" if success else outcome.failure or reason,
                    steps=self._steps, seconds=round(self._steps * self.dt, 9), metrics=outcome.metrics,
                    visibility=self._cameras.visibility, head_travel_m=self._head_travel,
                    head_rotation_rad=self._head_rotation)

    def close(self):
        self._running = False
        if self._viewfinder is not None:
            self._viewfinder.close()
            self._viewfinder = None
        if self._cameras is not None:
            self._cameras.detach()
        if self._sim is not None:
            self._sim.stop()
        self._runtime.close()
        if self._cameras is not None:
            self._cameras.close()
        self._arms = {}
        self._task = self._sim = self._cameras = None
        if self._stage is not None:
            self._ctx.close_stage()
            self._stage = None
