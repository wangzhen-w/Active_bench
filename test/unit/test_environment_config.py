"""Check environment YAML without starting Kit or importing OpenUSD."""

from dataclasses import asdict, is_dataclass
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import yaml

from env.camera.camera import VirtualCameras
from env.camera.config import load_config as load_cameras
from env.environment import Environment
from env.robot.robot import RobotAssembly
from env.robot.config import load_config as load_robots
from env.scene.layout import load_scene_preset
from env.scene.config import load_config as load_scene
from env.simulation.config import load_config as load_simulation


class EnvironmentConfigTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def write(self, data, filename="profile.yaml"):
        path = self.directory / filename
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        return path

    def test_robot_defaults_and_hardware(self):
        arm = {"type": "x5"}
        data = {"robots": {"left": arm}}
        robot = load_robots(self.write(data)).robots["left"]
        self.assertEqual(robot.position, (0, 0, 0))
        self.assertEqual(robot.yaw, 0)
        self.assertIsNone(robot.joint_positions)
        self.assertTrue(robot.gripper)
        self.assertFalse(robot.pedestal)
        self.assertEqual(robot.camera_mounts, {})

        wrist = {"channel": "left_view", "model": "d405"}
        arm["camera_mounts"] = {"wrist": wrist}
        assembly = RobotAssembly(self.write(data))
        self.assertEqual(assembly.camera_brackets, {"left_view"})
        wrist["bracket"] = False
        assembly = RobotAssembly(self.write(data))
        self.assertEqual(assembly.camera_models, {"left_view": "d405"})
        self.assertEqual(assembly.camera_brackets, set())

    def test_robot_field_names_and_unique_channels(self):
        wrist = {"channel": "view", "model": "d405", "braket": False}
        arm = {"type": "x5", "camera_mounts": {"wrist": wrist}}
        with self.assertRaisesRegex(TypeError, "braket"):
            load_robots(self.write({"robots": {"left": arm}}))
        del wrist["braket"]
        with self.assertRaisesRegex(ValueError, "already assigned"):
            RobotAssembly(self.write({"robots": {"left": arm, "right": arm}}))

    def test_yaml_anchor_keeps_robot_instances_independent(self):
        arm = {"type": "x5", "joint_positions": [0] * 6,
               "camera_mounts": {"wrist": {"channel": "view", "model": "d405"}}}
        robots = load_robots(self.write({"robots": {"left": arm, "right": arm}})).robots
        robots["left"].camera_mounts["wrist"].channel = "left_view"
        robots["left"].joint_positions[0] = 0.5
        self.assertEqual(robots["right"].camera_mounts["wrist"].channel, "view")
        self.assertEqual(robots["right"].joint_positions[0], 0)

    def test_camera_optical_origin(self):
        self.assertEqual(VirtualCameras().optical_origin, "front_center")
        profile = self.write({"optical_origin": "rgb_optical_center"})
        self.assertEqual(VirtualCameras(profile).optical_origin, "rgb_optical_center")
        with self.assertRaisesRegex(ValueError, "optical_origin"):
            VirtualCameras(self.write({"optical_origin": "unknown"}))

    def test_gemini_head_and_template_use_4_3_mode(self):
        head = load_cameras().cameras["cam_head"]
        self.assertEqual(head.type, "gemini_345lg")
        self.assertEqual(head.resolution, (640, 480))
        self.assertEqual(head.fov[0], 96)
        width, height = head.resolution
        fx = width / (2 * math.tan(math.radians(head.fov[0]) / 2))
        fy = height / (2 * math.tan(math.radians(head.fov[1]) / 2))
        self.assertAlmostEqual(fx, fy, delta=0.001)

        profile = self.write({"cameras": {"cam_head": {"resolution": None, "fov": None}}})
        template = load_cameras(profile).cameras["cam_head"]
        self.assertEqual(template.resolution, (640, 480))
        self.assertEqual(template.fov, (96, 71))

    def test_channel_inheritance_null_and_model_switch(self):
        def optics(overrides):
            profile = load_cameras(self.write({"cameras": {"cam_left_wrist": overrides}}))
            self.assertEqual(list(profile.cameras), ["cam_left_wrist"])
            return profile.cameras["cam_left_wrist"]

        self.assertEqual(optics({}).resolution, (640, 480))
        self.assertEqual(optics({"resolution": None}).resolution, (1280, 720))
        self.assertEqual(optics({"fov": None}).fov, (87, 58))
        changed = optics({"type": "d455", "resolution": [100, 50]})
        self.assertEqual(changed.resolution, (100, 50))
        self.assertEqual(changed.fov, (90, 65))

    def test_rgbd_template_path_and_disabled_channels(self):
        model = {"resolution": [64, 48], "fov": [75, 50], "clipping_range": [0.1, 10]}
        self.write({"inspection": model}, "models.yaml")
        camera = {"type": "inspection", "outputs": ["depth", "rgb"], "pose": {"position": [1, 2, 3]}}
        profile = {"model_templates": "models.yaml", "cameras": {
            "cam_head": None, "cam_left_wrist": {"enabled": False}, "custom": camera}}
        cameras = VirtualCameras(self.write(profile))
        self.assertEqual(cameras.models, {"custom": "inspection"})
        self.assertEqual(cameras.outputs["custom"], ("rgb", "depth"))
        self.assertEqual(cameras.fixed_poses["custom"], ((1, 2, 3), (0, 0, 0)))
        self.assertEqual(VirtualCameras(self.write({"cameras": {}})).models, {})

    def test_default_scene_palettes_and_pools(self):
        preset = load_scene_preset()
        self.assertCountEqual(preset.assets["room"], ["maker_workshop", "pantry_studio", "inspection_lab",
                                                       "arcade_hall"])
        self.assertEqual(preset.task_only["room"], ["arcade_hall"])
        self.assertEqual(preset.defaults["room"], "maker_workshop")
        for axis, finishes in (("finish", ["warm_gray_metal", "satin_metal"]),
                               ("floor", ["lacquered_oak", "amber_oak"]),
                               ("wall", ["rose_plaster", "peach_plaster"])):
            palettes = preset.surfaces[axis]["by_room"]
            self.assertEqual(palettes["arcade_hall"], finishes)
            self.assertEqual([k for k, v in palettes.items() if set(v) & set(finishes)], ["arcade_hall"])
        self.assertCountEqual(preset.assets["table"], ["rectangular_table", "annular_table", "robot_island"])
        self.assertEqual(preset.task_only["table"], ["annular_table", "robot_island"])
        for axis in (*preset.surfaces.values(), *preset.lighting["maker_workshop"].values()):
            self.assertIn(axis["default"], axis["choices"])
            self.assertGreater(len(axis["choices"]), 1)
        for axis in preset.surfaces.values():
            self.assertCountEqual(axis["by_room"], preset.assets["room"])

    def test_task_only_rooms_must_be_installed_and_nondefault(self):
        data = asdict(load_scene())
        for room in ("missing_room", data["room"]["default"]):
            with self.subTest(room=room):
                data["room"]["task_only"] = [room]
                with self.assertRaisesRegex(ValueError, "room.task_only"):
                    load_scene_preset(self.write(data))

    def test_material_options_must_exist_in_the_global_pool(self):
        data = asdict(load_scene())
        data["wall"]["by_room"]["maker_workshop"] = ["black_rubber"]
        with self.assertRaisesRegex(ValueError, "wall palette"):
            load_scene_preset(self.write(data))

    def test_scene_filters_and_required_default(self):
        data = asdict(load_scene())
        data["table"]["include"] = ["rectangular_*"]
        data["table"]["task_only"] = []
        preset = load_scene_preset(self.write(data))
        self.assertIn("rectangular_table", preset.assets["table"])
        data["table"]["exclude"] = ["rectangular_table"]
        with self.assertRaisesRegex(ValueError, "default table"):
            load_scene_preset(self.write(data))

    def test_observation_frequency_and_render_overrides(self):
        cameras = VirtualCameras(self.write({"capture_fps": 15, "exposure": {"iso": 200}}))
        self.assertEqual(Environment(cameras=cameras).observation_hz, 15)
        key = "rtx:post:tonemap:filmIso"
        sim = self.write({"observation_hz": 7, "render_settings": {key: 300}, "rateLimitEnabled": True})
        env = Environment(sim_config=sim, cameras=cameras)
        self.assertEqual(env.observation_hz, 7)
        self.assertTrue(env.simulation_settings.rate_limit_enabled)
        self.assertEqual(env.render_settings[key], 300)
        self.assertEqual(cameras.exposure["iso"], 200)
        self.assertFalse(cameras.exposure["auto_exposure"])

    def test_profiles_are_plain_dataclasses(self):
        for load in (load_robots, load_cameras, load_scene, load_simulation):
            with self.subTest(module=load.__module__):
                self.assertTrue(is_dataclass(load()))

    def test_antialiasing_switches_set_a_single_rtx_mode(self):
        self.assertEqual(load_simulation().antialiasing, "DLAA")
        for options, mode, op in (({"DLSS": True}, "DLSS", 3),
                                  ({"DLSS": False, "DLAA": True}, "DLAA", 4),
                                  ({"DLSS": False, "DLAA": False}, "Off", 0)):
            with self.subTest(**options):
                env = Environment(sim_config=self.write(options))
                self.assertEqual(env.simulation_settings.antialiasing, mode)
                self.assertEqual(env.render_settings["rtx:post:aa:op"], op)
                if not op:
                    self.assertFalse(env.render_settings["rtx-transient:post:aa:limitedOps"])
                    self.assertFalse(env.render_settings["rtx-transient:dldenoiser:enabled"])
        for options in ({"DLSS": True, "DLAA": True}, {"DLAA": "false"}, {"DLSS": 1},
                        {"render_settings": {"rtx:post:aa:op": 3}}):
            with self.subTest(**options), self.assertRaisesRegex(ValueError, "DLSS.*DLAA"):
                load_simulation(self.write(options))

    def test_loading_a_robot_does_not_require_installed_assets(self):
        config = load_robots(self.write({"robots": {"arm": {"type": "custom", "joint_positions": [0]}}}))
        self.assertEqual(config.robots["arm"].type, "custom")

    def test_simulation_clock(self):
        from types import SimpleNamespace

        from env.simulation.runtime import SimulationRuntime

        config = load_simulation(self.write({"dt": .01, "decimation": 3, "render_interval": 5}))
        runtime = SimulationRuntime(config, SimpleNamespace(current_time=0.0), None)
        self.assertAlmostEqual(runtime.control_dt, .03)
        self.assertAlmostEqual(runtime.rendering_dt, .05)
        self.assertAlmostEqual(runtime.render_fps, 20)

    def test_unknown_fields(self):
        for load, data in [
            (load_robots, {"robots": {"arm": {"type": "piper", "pedastel": True}}}),
            (load_cameras, {"cameras": {"cam_head": {"resoluton": [320, 240]}}}),
            (load_scene, {**asdict(load_scene()), "table": {"default": "t", "includes": []}}),
            (load_simulation, {"unknown_setting": 1}),
        ]:
            with self.subTest(data=data), self.assertRaisesRegex(TypeError, "unexpected keyword"):
                load(self.write(data))


if __name__ == "__main__":
    unittest.main()
