"""Clock contract tests independent of the Isaac application startup."""

import unittest
import struct

from env.simulation_manager import SimulationRuntime, SimulationSettings


class ClockContext:
    def __init__(self, dt):
        self.dt = dt
        self.current_time = 0.0
        self.render_calls = 0

    def is_playing(self):
        return True

    def step(self, *, render):
        assert not render
        self.current_time += self.dt

    def render(self):
        self.render_calls += 1


class Scene:
    def write_data_to_sim(self):
        pass

    def update(self, dt):
        pass


class SimulationTimingTests(unittest.TestCase):
    def test_physics_and_camera_clocks(self):
        settings = SimulationSettings.from_config({})
        context = ClockContext(settings.dt)
        runtime = SimulationRuntime(settings, context, Scene())
        samples = []
        for _ in range(250):
            runtime.step(on_render=samples.append)
        self.assertAlmostEqual(runtime.current_time, 1.0)
        self.assertEqual(len(samples), 25)
        for index, sample in enumerate(samples, 1):
            self.assertAlmostEqual(sample, index / 25)
        runtime.render()
        runtime.render()
        self.assertAlmostEqual(runtime.current_time, 1.0)

    def test_control_decimation_keeps_render_boundaries(self):
        settings = SimulationSettings.from_config({"decimation": 7})
        runtime = SimulationRuntime(settings, ClockContext(settings.dt), Scene())
        samples = []
        for _ in range(10):
            runtime.step(on_render=samples.append)
        self.assertEqual(runtime.physics_steps, 70)
        self.assertEqual(len(samples), 7)
        self.assertAlmostEqual(samples[-1], .28)

    def test_invalid_settings(self):
        for config in ({"dt": 0}, {"dt": float("nan")},
                       {"decimation": True}, {"render_interval": 0},
                       {"gravity": [0, -9.81]}, {"rateLimitEnabled": "false"},
                       {"rateLimitFrequency": 0}, {"rateLimitFrequency": True},
                       {"rateLimitFrequency": float("inf")}, {"physics_dt": .01},
                       {"solver_type": "PGS"}, {"arm_stiffness": 10}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                SimulationSettings.from_config(config)

    def test_native_float_timestep(self):
        settings = SimulationSettings(dt=.3)
        native_dt = struct.unpack('f', struct.pack('f', settings.dt))[0]
        runtime = SimulationRuntime(settings, ClockContext(native_dt), Scene())
        for _ in range(100):
            runtime.step(render=False)
        self.assertEqual(runtime.physics_steps, 100)
        self.assertAlmostEqual(runtime.current_time, 100 * native_dt)
        self.assertAlmostEqual(runtime.current_time, 100 * settings.dt, places=5)

    def test_compensation_runs_on_physics_steps_and_restores_commands(self):
        settings = SimulationSettings(decimation=3)
        context = ClockContext(settings.dt)
        context.target = 1.0
        applied = []

        class Compensation:
            def apply(self):
                self.saved = context.target
                context.target += .2
                applied.append(context.current_time)

            def restore(self):
                context.target = self.saved

        runtime = SimulationRuntime(settings, context, Scene())
        runtime._joint_compensators = [Compensation()]
        step = context.step

        def check_step(**kwargs):
            self.assertAlmostEqual(context.target, 1.2)
            step(**kwargs)

        context.step = check_step
        runtime.step(render=False)
        self.assertEqual(len(applied), 3)
        self.assertEqual(context.target, 1.0)
        runtime.render()
        self.assertEqual(len(applied), 3)
        def fail_step(**kwargs):
            raise RuntimeError("Physics failed")

        context.step = fail_step
        with self.assertRaisesRegex(RuntimeError, "Physics failed"):
            runtime.step(render=False)
        self.assertEqual(context.target, 1.0)


if __name__ == "__main__":
    unittest.main()
