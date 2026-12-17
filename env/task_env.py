"""One Gymnasium environment per Isaac Sim process."""

import string
import warnings

import gymnasium as gym
from gymnasium import spaces
import numpy as np
from scipy.spatial.transform import Rotation

from env.camera.observation import CameraObservations, vision_space
from env.environment import Environment
from env.motion.control import action_space, commands, joint_state
from env.seed import new_seed
from tasks.base import Outcome
from tasks.task_register import load_task


class TaskEnv(gym.Env):
    """One action and observation per rendered frame. Owns the current Isaac stage."""

    def __init__(self, task_name: str, *, fixed_camera=False, measure_visibility=False,
                 scene_mode="clean"):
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
        self.fixed_camera = fixed_camera
        if measure_visibility and not self.config.cue.paths:
            raise ValueError(f"{task_name} does not define mesh visibility diagnostics")
        self._cue = self.config.cue if measure_visibility else None
        self._env = Environment()
        settings = self._env.simulation_settings
        self.dt = settings.dt * settings.render_interval
        self._ticks, remainder = divmod(settings.render_interval, settings.decimation)
        if remainder or not np.isclose(self.dt * self._env.observation_hz, 1.):
            raise ValueError("Each camera frame must span one render interval and a whole number of control steps")
        self._ctx = omni.usd.get_context()
        self._sim = self._cameras = self._task = None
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
        lamps = self.config.cue.lamps
        self._stage = self._env.compose(self._ctx.get_stage(), mode=self.scene_mode,
                                        seed=scene_seed,
                                        limits={"lamps": lamps} if lamps else None)
        world = self._stage.GetDefaultPrim()
        # For evaluator reports only. The policy still receives just RGB(D), state and language.
        self.scene = world.GetCustomDataByKey("activeBench:environment")
        self._arms = {name: self._env.create_motion(world, name) for name in self._env.robots.instances}

    def reset(self, *, seed=None, options=None):
        import carb

        seed = new_seed() if seed is None else seed
        super().reset(seed=seed)
        options = {} if options is None else options
        if not isinstance(options, dict) or options.keys() - {"scene_seed"}:
            raise ValueError("Only scene_seed is supported in reset options")
        scene_seed = options.get("scene_seed", seed if self.scene_mode == "random" else None)
        if self.scene_mode == "clean" and options:
            raise ValueError("scene_seed requires random scene mode")
        if self.scene_mode == "random" and (type(scene_seed) is not int or not 0 <= scene_seed < 2**63):
            raise ValueError("Expected a non-negative 63-bit scene_seed")
        if self._task is not None or self.scene.get("seed") != scene_seed:
            self.close()
        if self._stage is None:
            self._compose(scene_seed)
        self._task = self._task_type(self.config)
        try:
            self._task.setup(self._stage, seed=seed)
            self._env.configure_runtime()
            self._sim = sim = self._env.create_simulation()
            sim.initialize()
            carb.settings.get_settings().set_bool("/physics/disableContactProcessing", False)
            for arm in self._arms.values():
                arm.initialize(sim)
            self._cameras = CameraObservations(self._env, self._cue)
            self._cameras.initialize(self._stage, self._arms)
            for _ in range(40):
                sim.render()
            for _ in range(round(.4 / self.dt) * self._ticks):
                sim.step()
            self._task.reset(sim)
            self._steps = 0
            self._outcome = Outcome(False, {})
            self._head_travel = 0.
            self._head_rotation = 0.
            self._last_head = None
            obs = self._observe()
            if not self.observation_space.contains(obs):
                raise RuntimeError("Initial sensor or robot data does not match the observation space")
            self._running = True
            return obs, {}
        except Exception:
            self.close()
            raise

    def _observe(self):
        vision = self._cameras.capture(self._steps)
        # Measure travel from the simulator without passing its world poses to a policy.
        head = self._cameras.poses["cam_head"]().copy()
        if self._last_head is not None:
            self._head_travel += float(np.linalg.norm(head[:3, 3] - self._last_head[:3, 3]))
            rotation = self._last_head[:3, :3].T @ head[:3, :3]
            self._head_rotation += float(Rotation.from_matrix(rotation).magnitude())
        self._last_head = head
        return {"instruction": self._task.instruction, "vision": vision, "state": joint_state(self._arms)}

    def step(self, action):
        if not self._running:
            raise gym.error.ResetNeeded("Call reset() before stepping a new episode")
        plans = commands(action, self._arms, self.action_space, self.dt, self.fixed_camera)
        for tick in range(1, self._ticks + 1):
            for arm, start, delta, velocity in plans:
                arm.command(start + (tick / self._ticks) * delta, velocity)
            self._sim.step()
            self._outcome = self._task.evaluate()
        self._steps += 1
        obs = self._observe()
        # Do not act as an oracle while a policy sweeps a dial or tries bins in succession.
        if self._outcome.failure is None and self._steps < self.config.max_steps:
            return obs, 0., False, False, {}
        info = self.finish()
        terminated = info["reason"] != "timeout"
        return obs, float(info["success"]), terminated, not terminated, info

    def finish(self):
        """Submit the last observed state. No extra simulation ticks or privileged feedback."""
        if not self._running:
            raise gym.error.ResetNeeded("Call reset() before submitting a new episode")
        self._running = False
        outcome = self._outcome
        success = bool(outcome.success) and outcome.failure is None
        reason = "timeout" if self._steps >= self.config.max_steps else "incomplete"
        return dict(success=success, reason="success" if success else outcome.failure or reason,
                    steps=self._steps, seconds=round(self._steps * self.dt, 9), metrics=outcome.metrics,
                    visibility=self._cameras.visibility, head_travel_m=self._head_travel,
                    head_rotation_rad=self._head_rotation)

    def close(self):
        self._running = False
        if self._cameras is not None:
            self._cameras.detach()
        if self._sim is not None:
            self._sim.stop()
        if self._cameras is not None:
            self._cameras.close()
        self._arms = {}
        self._task = self._sim = self._cameras = None
        if self._stage is not None:
            self._ctx.close_stage()
            self._stage = None
