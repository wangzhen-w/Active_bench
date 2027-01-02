"""Run the policy boundary and task discovery tests without Kit."""

from contextlib import nullcontext, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import gymnasium as gym
import numpy as np
import yaml

from env.camera.observation import CameraObservations, cue_pixels
from env.motion.control import action_space, commands, joint_state
from env.robot.config import load_config as load_robot, profile_path
from env.task_env import TaskEnv, _check_initial_observation
from scripts.episode_log import EpisodeLog
from scripts.episode_plan import cases, scene_pool, select_layouts
from scripts.episode_report import compare, suite_report
from scripts.evaluate import environment_settings, evaluate, load_policy, main
import tasks
from tasks import registry
from tasks.core.base_task import Cue, ObjectConfig, Outcome
from test.layouts.bank import seeds_for
from test.layouts.scenes import REFERENCE_SCENES


class TaskDiscoveryTests(unittest.TestCase):
    def test_core_selection_is_explicit_and_does_not_shrink_the_full_catalogue(self):
        core = registry.list_tasks("core")
        full = registry.list_tasks()
        self.assertEqual(full, registry.list_tasks("all"))
        self.assertEqual(len(core), len(set(core)))
        self.assertLess(set(core), set(full))
        self.assertTrue({"connect_monitor_power", "recover_remote", "clear_printer_jam",
                         "balance_scale", "steady_monitor_riser", "mark_surface_defect"} <= set(core))
        self.assertTrue({"insert_usb", "photograph_homework"} <= set(full) - set(core))
        with self.assertRaises(ValueError):
            registry.list_tasks("unknown")
        for args, names in (([], full), (["all"], full), (["core"], core)):
            output = StringIO()
            with patch("sys.argv", ["evaluate", "list", *args]), redirect_stdout(output):
                main()
            self.assertEqual([row.split("\t", 1)[0] for row in output.getvalue().splitlines()], names)

    def test_categories_partition_the_active_tasks_and_share_the_same_layout_plan(self):
        probe = {"unplug_mouse", "balance_scale", "steady_monitor_riser"}
        tool = {"recover_screw"}
        all_tasks = set(registry.list_tasks())
        self.assertEqual(len(all_tasks), 17)
        for category, members in (("viewpoint", all_tasks - probe - tool), ("probe", probe), ("tool", tool)):
            with self.subTest(category=category):
                self.assertCountEqual(registry.list_tasks(category), members)
                output = StringIO()
                with patch("sys.argv", ["evaluate", "plan", category, "--rounds", "2"]), redirect_stdout(output):
                    main()
                self.assertEqual(json.loads(output.getvalue()), {
                    name: list(select_layouts(name, rounds=2)) for name in members
                })

    def test_archived_tasks_cannot_be_loaded_planned_or_scored(self):
        self.assertEqual(registry.installed_tasks(), registry.list_tasks())
        self.assertIn("balance_scale", registry.list_tasks())
        self.assertEqual(registry.load_task("balance_scale", check_assets=False).config.cue.kind, "probe")
        for name in ("water_basil", "find_album", "mark_tube_leak"):
            with self.subTest(task=name):
                self.assertNotIn(name, registry.list_tasks())
                with self.assertRaisesRegex(ValueError, "Unknown task"):
                    registry.load_task(name, check_assets=False)
                for request in (dict(seed=0), dict(seeds=[0])):
                    with self.assertRaisesRegex(ValueError, "Unknown task"):
                        select_layouts(name, **request)
                with self.assertRaisesRegex(ValueError, "Unknown task"):
                    suite_report({name: {}})

    def test_shipped_tasks_have_matching_code_and_configuration(self):
        root = Path(registry.__file__).parent
        registered = registry.installed_tasks()
        self.assertTrue(registered)
        self.assertCountEqual(registered, [p.stem for p in (root / "config").glob("*.yaml")])
        self.assertCountEqual(registered, [p.stem for p in (root / "definitions").glob("*.py")])
        for name in registered:
            with self.subTest(task=name):
                task_type = type(registry.load_task(name, check_assets=False))
                self.assertEqual(task_type.__module__, f"tasks.definitions.{name}")
                self.assertEqual(task_type.__name__, name.title().replace("_", ""))

    def test_misnamed_task_reports_the_expected_class(self):
        with patch.object(registry, "import_module", return_value=SimpleNamespace()):
            with self.assertRaisesRegex(TypeError, r"balance_scale\.py must define BalanceScale"):
                registry.load_task("balance_scale")

    def test_success_is_a_read_only_query_for_every_task(self):
        for name in registry.list_tasks():
            with self.subTest(task=name):
                task = registry.load_task(name)
                self.assertIs(task.check_success(), False)
                task._evaluate = Mock(side_effect=[
                    Outcome(True, {"stable_seconds": .5}),
                    Outcome(False, {"stable_seconds": 0.}),
                    Outcome(True, {}, "moved"),
                ])
                result = task.evaluate()
                self.assertIs(task.outcome, result)
                self.assertIs(task.check_success(), True)
                self.assertIs(task.check_success(), True)
                task._evaluate.assert_called_once_with()
                task.evaluate()
                self.assertFalse(task.check_success())
                task.evaluate()
                self.assertFalse(task.check_success())
                task._reset = Mock()
                task.reset(None)
                self.assertEqual(task.outcome, Outcome(False, {}))
                self.assertFalse(task.check_success())

    def test_config_and_task_are_the_only_registration_steps(self):
        with TemporaryDirectory() as folder, patch.object(registry, "_ROOT", Path(folder)), \
                patch.object(tasks, "__path__", [folder]):
            code = Path(folder) / "definitions"
            config_dir = Path(folder) / "config"
            code.mkdir()
            config_dir.mkdir()
            (config_dir / "unfinished.yaml").write_text("{}")
            with self.assertRaisesRegex(FileNotFoundError, "unfinished.py"):
                registry.load_task("unfinished")
            (code / "dummy.py").write_text(
                "from tasks.core.base_task import BaseTask\nclass Dummy(BaseTask):\n"
                "    def play_once(self, p): pass\n"
                "    def _reset(self, simulation): pass\n    def _evaluate(self): pass\n")
            with self.assertRaisesRegex(FileNotFoundError, "dummy.yaml"):
                registry.load_task("dummy")
            config = dict(instruction="Test task.", max_steps=3,
                          objects={"Test": dict(asset="mini_pc", position=[0, 0, 0])},
                          cue=dict(kind="hidden", description="Test."))
            (config_dir / "dummy.yaml").write_text(yaml.safe_dump(config))
            (code / "draft.py").write_text("raise RuntimeError('draft')")
            self.assertEqual(registry.list_tasks(), ["dummy"])
            self.assertEqual(registry.load_task("dummy").instruction, "Test task.")
            config["objects"]["Test"]["asset"] = "missing_asset"
            (config_dir / "dummy.yaml").write_text(yaml.safe_dump(config))
            self.assertEqual(registry.load_task("dummy", check_assets=False).instruction, "Test task.")
            with self.assertRaisesRegex(FileNotFoundError, "missing_asset"):
                registry.load_task("dummy")
            config["objects"]["Test"].update(asset="desktop_monitor", instances=["ivory", "missing"])
            (config_dir / "dummy.yaml").write_text(yaml.safe_dump(config))
            with self.assertRaisesRegex(FileNotFoundError, "desktop_monitor/missing"):
                registry.load_task("dummy")

    def test_instance_ids_are_confined_to_one_family(self):
        def model(asset, *instances):
            return ObjectConfig(asset=asset, instances=instances, position=(0, 0, 0))

        for invalid in [("../other",), ("a/b/c",), ("a//b",), ("/a",), ("a/..",),
                        ("a", "../b"), ("a/b", "c"), ("a", "b", "b")]:
            with self.subTest(spec=invalid), self.assertRaises(ValueError):
                model(*invalid)
        concrete = model("house_wall/blue")
        self.assertIs(concrete.resolve("Block", 14), concrete)
        family = model("house_wall", "blue", "gold")
        with self.assertRaisesRegex(ValueError, "Select an instance"):
            _ = family.entry
        resolved = {family.resolve("Block", seed).entry for seed in range(16)}
        self.assertEqual(resolved, {concrete.entry, model("house_wall/gold").entry})

    def test_invalid_config(self):
        task = registry.load_task("insert_usb")
        self.assertIn("USB", task.instruction)
        for change in (dict(max_steps=0), dict(instruction="  "), dict(evaluation_seeds=[1]),
                       dict(objects={}), dict(typo=2), dict(drive_y_offsets_mm=[])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                task.Config.model_validate(task.config.model_dump() | change)
        cfg = task.config.model_dump()
        cfg["success"]["depth_mm"] = [10, 9]
        with self.assertRaisesRegex(ValueError, "increasing depth"):
            task.Config.model_validate(cfg)
        with self.assertRaisesRegex(ValueError, "Unknown task"):
            registry.load_task("../env")

    def test_every_task_can_run_without_mesh_diagnostics(self):
        for name in registry.list_tasks():
            with self.subTest(name=name):
                task = registry.load_task(name)
                data = task.config.model_dump()
                data["cue"] = {key: data["cue"][key] for key in ("kind", "description")}
                self.assertEqual(task.Config.model_validate(data).cue.paths, [])
        for bad in (dict(paths=["/World/Root/Part"]), dict(min_pixels=20), dict(require_all=True),
                    dict(paths=["/World/Root/A"]*2, min_pixels=20)):
            with self.subTest(settings=bad), self.assertRaises(ValueError):
                Cue(kind="viewpoint", description="Read the dial", **bad)


def robot(gripper):
    joints = ["j1", "j2"] + (["f1", "f2"] if gripper else [])
    arm = SimpleNamespace(articulation=SimpleNamespace(joint_names=joints), arm_indices=np.array([0, 1]),
                          gripper_indices=np.arange(2, len(joints)), gripper_names=joints[2:],
                          targets=np.zeros(len(joints)), command=Mock(),
                          joint_positions=lambda: np.array([.4, .3]),
                          gripper_positions=lambda: np.array([.014, -.016]),
                          gripper_targets=lambda val: np.array([.03, -.03])*val)
    arm.model = SimpleNamespace(by_name={k: {"max_velocity": 1.} for k in joints},
                                lower=np.full(2, -1.), upper=np.ones(2), gripper_names=arm.gripper_names)
    return arm


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.arms = {"camera_arm": robot(False), "left_arm": robot(True)}
        self.action = joint_state(self.arms)
        self.space = action_space(self.arms)

    def test_gripper_and_speed_limit(self):
        self.assertTrue(self.space.contains(self.action))
        self.assertAlmostEqual(self.action["left_arm"][-1], .5)
        plans = commands(self.action, self.arms, self.space, .04, fixed_camera=True)
        self.assertEqual(len(plans), 1)
        arm, start, delta, velocity = plans[0]
        self.assertIs(arm, self.arms["left_arm"])
        np.testing.assert_allclose(delta, [.04, .04, .015, -.015])
        np.testing.assert_allclose(velocity, [1., 1., 0., 0.])
        np.testing.assert_array_equal(start, np.zeros(4))

    def test_invalid_targets_never_advance_the_scene(self):
        for bad in ([], [1], [0, 0, np.nan], [0, np.inf, 1], [0, 0, -1], [2, 0, 0], ["a", "b", "c"]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                commands(self.action | {"left_arm": bad}, self.arms, self.space, .04, False)
        with self.assertRaises(ValueError):
            commands({"camera_arm": [0, 0]}, self.arms, self.space, .04, False)
        for arm in self.arms.values():
            arm.command.assert_not_called()

    def test_stand_mount_accepts_two_hands_only(self):
        arms = {"left_arm": robot(True), "right_arm": robot(True)}
        space = action_space(arms)
        action = joint_state(arms)
        plans = commands(action, arms, space, .04, fixed_camera=True)
        self.assertEqual([plan[0] for plan in plans], list(arms.values()))
        with self.assertRaisesRegex(ValueError, "simultaneous targets"):
            commands({**action, "camera_arm": np.zeros(6)}, arms, space, .04, fixed_camera=True)

    def test_visibility_counts_only_the_selected_meshes(self):
        frame = {"info": {"idToLabels": {"1": "/A", "2": "/B", "3": "/C"}},
                 "data": np.array([[0, 1, 0, 2, 1, 2, 3]])}
        self.assertEqual(cue_pixels(frame, ["/B", "/C"]), 3)
        self.assertEqual(cue_pixels(frame, ["/D"]), 0)

    def test_external_policy_only_receives_each_observation(self):
        config = registry.load_task("insert_usb").config
        env = SimpleNamespace(scene_mode="clean", scene={}, task_name="insert_usb", config=config,
                              robot_profile=load_robot(), dt=.04, fixed_camera=False, step=Mock(), reset=Mock())
        first = {"instruction": config.instruction, "state": self.action, "vision": {}}
        second = first | {"vision": {"cam_head": {}}}
        env.reset.return_value = first, {"seed": 2}
        env.step.side_effect = [
            (second, 0., False, False, {"layout": "hidden"}),
            (second, 1., True, False, {"success": True, "steps": 2, "head_travel_m": .2, "head_rotation_rad": .6,
              "visibility": {"cam_head": {"first_seen_step": 1}}}),
        ]
        with patch("scripts.evaluate.import_module") as importer:
            policy = load_policy("adapter:Policy")
            importer.assert_called_once_with("adapter")
            importer.return_value.Policy.assert_called_once_with()
            policy.act.return_value = self.action
            report = evaluate(env, policy, seeds=[2])
            self.assertEqual([c.args for c in policy.act.call_args_list], [(first,), (second,)])
            self.assertEqual(report["task_config"], config.model_dump(mode="json"))
            self.assertEqual(report["episodes"][0]["seed"], 2)
            self.assertEqual(report["summary"]["mean_steps"], 2.)
            self.assertEqual(report["summary"]["mean_policy_calls"], 2.)
            self.assertEqual(report["summary"]["mean_head_travel_m"], .2)
            importer.return_value.Policy.return_value = object()
            with self.assertRaisesRegex(TypeError, "reset"):
                load_policy("adapter:Policy")
        with self.assertRaisesRegex(ValueError, "factory"):
            load_policy("bad-spec")

    def test_step_success_failure_and_timeout(self):
        for success, failure, reason in ((True, None, "success"), (False, None, "timeout"), (False, "lost", "lost")):
            with self.subTest(reason=reason):
                env = TaskEnv.__new__(TaskEnv)
                env._arms, env.action_space = self.arms, self.space
                env._running, env.fixed_camera = True, False
                env._steps, env._ticks, env.dt = 0, 10, .04
                env._head_travel, env._head_rotation, env.config = 0., 0., SimpleNamespace(max_steps=2)
                env._task, env._sim = registry.load_task("insert_usb"), Mock()
                env._task._evaluate = Mock()
                env._cameras = SimpleNamespace(visibility={})
                env._observe = Mock(return_value={"instruction": "Only this reaches the policy."})
                env._task._evaluate.return_value = Outcome(False, {"private": 1})
                self.assertEqual(env.step(self.action)[1:], (0., False, False, {}))
                env._task._evaluate.return_value = Outcome(success, {"private": 2}, failure)
                _, r, terminated, truncated, info = env.step(self.action)
                self.assertEqual(info["reason"], reason)
                self.assertEqual((r, terminated, truncated), (float(success), reason != "timeout", reason == "timeout"))
                self.assertEqual(info["steps"], 2)
                self.assertEqual(env._sim.step.call_count, 20)
                self.assertEqual(env._task._evaluate.call_count, 20)
                with self.assertRaises(gym.error.ResetNeeded):
                    env.step(self.action)

    def test_submission_uses_the_last_frame_without_intermediate_feedback(self):
        for final in (False, True):
            with self.subTest(final=final):
                env = TaskEnv.__new__(TaskEnv)
                env._arms, env.action_space = self.arms, self.space
                env._running, env.fixed_camera = True, False
                env._steps, env._ticks, env.dt = 0, 10, .04
                env._head_travel, env._head_rotation, env.config = 0., 0., SimpleNamespace(max_steps=3)
                env._task, env._sim = registry.load_task("insert_usb"), Mock()
                env._task._evaluate = Mock()
                env._cameras = SimpleNamespace(visibility={})
                env._observe = Mock(return_value={"instruction": "Task"})
                for i, hit in enumerate((True, final)):
                    env._task._evaluate.return_value = Outcome(hit, {"hold": i})
                    self.assertEqual(env.step(self.action)[1:], (0., False, False, {}))
                info = env.finish()
                self.assertEqual(info["success"], final)
                self.assertEqual(info["reason"], "success" if final else "incomplete")
                self.assertEqual(info["metrics"], {"hold": 1})
                self.assertEqual(info["steps"], 2)
                self.assertEqual(env._sim.step.call_count, 20)
                with self.assertRaises(gym.error.ResetNeeded):
                    env.finish()
                with self.assertRaises(gym.error.ResetNeeded):
                    env.step(self.action)

    def test_balanced_scenes_across_each_task_and_reproducible_order(self):
        for name in registry.list_tasks():
            layouts = seeds_for(name)
            ordered = [(layout, scene) for scene in REFERENCE_SCENES for layout in layouts]
            plan = cases(name, "random", layouts, REFERENCE_SCENES, 0)
            self.assertCountEqual(plan, ordered)
            self.assertEqual(plan, cases(name, "random", layouts, REFERENCE_SCENES, 0))
            self.assertNotEqual(plan, cases(name, "random", layouts, REFERENCE_SCENES, 1))
            self.assertEqual(ordered, cases(name, "random", layouts, REFERENCE_SCENES))
        for bad in ([], [True], [3.1], [-1], [1, 1], [2**63]):
            with self.assertRaises(ValueError):
                scene_pool("random", bad)
        with self.assertRaises(ValueError):
            scene_pool("clean", [1])
        with self.assertRaises(ValueError):
            scene_pool("other", None)

    def test_random_submission_pairs_by_both_seeds_and_resumes(self):
        name = "mark_surface_defect"
        config = registry.load_task(name).config
        obs = {"instruction": config.instruction, "state": {}, "vision": {}}
        env = SimpleNamespace(scene_mode="random", task_name=name, config=config, dt=.04,
                              robot_profile=load_robot(), fixed_camera=False, step=Mock(), finish=Mock())
        def reset(seed, options):
            env.scene = {"seed": options["scene_seed"], "table": "round"}
            return obs, {"private": seed}

        env.reset = Mock(side_effect=reset)
        policy = Mock()
        policy.act.return_value = None
        info = dict(success=False, steps=0, reason="incomplete", head_travel_m=0., head_rotation_rad=0., visibility={})
        with TemporaryDirectory() as folder:
            output = Path(folder) / "episodes.json"
            log = EpisodeLog(output, {}, resume=False)
            run = dict(seeds=[1, 0], scene_seeds=[3, 5])
            env.finish.side_effect = [info, info, InterruptedError()]
            with self.assertRaises(InterruptedError):
                evaluate(env, policy, progress=log, **run)
            log = EpisodeLog(output, {}, resume=True)
            with self.assertRaisesRegex(ValueError, "seed order"):
                evaluate(env, policy, progress=log, seeds=[1, 0], scene_seeds=[5, 3])
            env.reset.reset_mock()
            env.finish.side_effect = [info | {"success": True, "reason": "success"}, info]
            active = evaluate(env, policy, progress=log, **run)
            self.assertEqual(env.reset.call_count, 2)
            env.reset.assert_called_with(seed=0, options={"scene_seed": 5})
        env.fixed_camera = True
        env.finish.side_effect = [info]*4
        fixed = evaluate(env, policy, seeds=[0, 1], scene_seeds=[5, 3])
        env.step.assert_not_called()
        self.assertTrue(all(args.args == (obs,) for args in policy.act.call_args_list))
        paired = compare(active, fixed)
        self.assertEqual(paired["pairs"], 4)
        self.assertEqual(paired["seeds"]["active_only"], [dict(seed=1, scene_seed=5)])
        self.assertEqual(paired["success_delta_pp"], 25.)
        fixed["episodes"][0]["scene"]["seed"] = 6
        with self.assertRaisesRegex(ValueError, "same seeds"):
            compare(active, fixed)

    def test_batch_stops_on_done_and_resets_between_seeds(self):
        config = registry.load_task("insert_usb").config.model_copy(update={"max_steps": 4})
        env = SimpleNamespace(scene_mode="clean", scene={}, task_name="insert_usb", config=config,
                              robot_profile=load_robot(), dt=.04, fixed_camera=True, step=Mock(), reset=Mock())
        policy = Mock()
        obs = {"instruction": "Task instruction."}
        env.reset.return_value = obs, {"hidden": "initial state"}
        policy.act.return_value = [self.action] * 3
        env.step.side_effect = [(obs, 1., True, False, {"steps": 1, "success": True,
                                 "head_travel_m": 0., "head_rotation_rad": 0.,
                                 "visibility": {"cam_head": {"first_seen_step": 1}}}),
                                (obs, 0., False, True, {"steps": 1, "success": False,
                                 "head_travel_m": 0., "head_rotation_rad": 0.,
                                 "visibility": {"cam_head": {"first_seen_step": None}}})]
        report = evaluate(env, policy, seeds=[4, 5])
        self.assertEqual(report["summary"]["success_rate"], .5)
        self.assertEqual(report["summary"]["head_visibility_rate"], .5)
        self.assertEqual([v["seed"] for v in report["episodes"]], [4, 5])
        self.assertEqual(env.step.call_count, 2)
        self.assertEqual(policy.reset.call_count, 2)
        self.assertEqual(policy.act.call_count, 2)
        policy.act.assert_called_with(obs)
        for seeds in ([], [-1], [1, 1]):
            with self.assertRaises(ValueError):
                evaluate(env, policy, seeds=seeds)
        policy.act.return_value = []
        with self.assertRaisesRegex(ValueError, "non-empty"):
            evaluate(env, policy)

    def test_resolved_environment_is_portable_and_roundtrips_through_json(self):
        settings = environment_settings()
        self.assertEqual(set(settings), {"camera", "robot", "scene", "simulation", "scoring"})
        self.assertNotIn("model_templates", settings["camera"])
        self.assertEqual(settings["scoring"], "submit_or_final_frame")
        self.assertEqual(json.loads(json.dumps(settings, allow_nan=False)), settings)
        head = settings["camera"]["cameras"]["cam_head"]
        self.assertTrue(head["outputs"] and head["resolution"] and head["fov"])

    def test_stand_mount_is_not_a_locked_third_arm_in_reports(self):
        profile = load_robot(profile_path("fixed_camera", "piper"))
        settings = environment_settings(robot_profile=profile)
        self.assertEqual(set(settings["robot"]["robots"]), {"left_arm", "right_arm"})
        self.assertEqual(settings["robot"]["robots"]["left_arm"]["type"], "piper")
        self.assertEqual(settings["robot"]["fixed_camera"]["height"], profile.fixed_camera.height)
        self.assertEqual(settings["camera"], environment_settings()["camera"])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixed.json"
            log = EpisodeLog(path, {"environment": settings, "fixed_camera": True}, resume=False)
            log.save()
            with self.assertRaisesRegex(ValueError, "settings changed"):
                EpisodeLog(path, {"environment": environment_settings(), "fixed_camera": True}, resume=True)

    def test_compare_matches_by_seed_and_rejects_unpaired_results(self):
        def run(camera, scores):
            return {"task": "demo", "policy": "model:Policy", "task_config": {"value": 1},
                    "step_seconds": .04, "max_steps": 10, "camera": camera, "environment": environment_settings(),
                    "episodes": [{"seed": seed, "scene": {"table": "a"}, "instruction": "Pick.", "success": score}
                                 for seed, score in scores]}

        active = run("active", [(1, True), (2, True), (3, False), (4, True), (5, False)])
        fixed = run("fixed", [(3, True), (4, False), (5, False), (1, False), (2, True)])
        result = compare(active, fixed)
        self.assertEqual(result["success_delta_pp"], 20.)
        self.assertEqual(result["seeds"], {"active_only": [1, 4], "fixed_only": [3], "both": [2], "neither": [5]})
        episodes = fixed["episodes"]
        with self.assertRaisesRegex(ValueError, "environment"):
            compare(active, {k: v for k, v in fixed.items() if k != "environment"})
        with self.assertRaisesRegex(ValueError, "resolved scenes"):
            compare(active, fixed | {"episodes": [e | {"scene": {"table": "b"}} for e in fixed["episodes"]]})
        changed = environment_settings()
        changed["camera"]["cameras"]["cam_head"]["outputs"].append("depth")
        for bad in (dict(environment=changed), dict(policy="other"), dict(task="some_task"), dict(task_config={}),
                    dict(max_steps=11),
                    dict(camera="active"), dict(episodes=episodes[:4]), dict(episodes=episodes + episodes[:1]),
                    dict(episodes=[episodes[0] | {"instruction": "Drop."}, *episodes[1:]])):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                compare(active, fixed | bad)

    def test_camera_rotation_is_accumulated_even_if_it_returns_to_start(self):
        env = TaskEnv.__new__(TaskEnv)
        env._task = SimpleNamespace(instruction="Find the part.")
        env._arms = self.arms
        env._head_travel = env._head_rotation = 0.
        env._last_head = None
        env._steps = 0
        env._sim = Mock()
        env._cameras = Mock()
        turned = np.eye(4)
        turned[:2, :2] = [[0., -1.], [1., 0.]]
        for pose in (np.eye(4), turned, np.eye(4)):
            env._cameras.poses = {"cam_head": Mock(return_value=pose)}
            env._cameras.capture.return_value = {"cam_head": {"rgb": np.zeros((2, 2, 3), np.uint8)}}
            obs = env._observe()
            self.assertEqual(set(obs), {"instruction", "state", "vision"})
            self.assertNotIn("world_from_camera", obs["vision"]["cam_head"])
            pose[:] = 0.  # The metric keeps its own sample across PhysX buffer updates.
        self.assertAlmostEqual(env._head_rotation, np.pi)
        self.assertEqual(env._head_travel, 0.)

    def test_capture_never_returns_live_poses_or_annotators(self):
        cameras = SimpleNamespace(outputs={"rgb": ["rgb"], "rgbd": ["rgb", "depth"]})
        capture = CameraObservations(SimpleNamespace(cameras=cameras))
        for name in cameras.outputs:
            sensor = Mock()
            sensor.get_rgb.return_value = np.zeros((2, 2, 3), np.uint8)
            sensor.get_intrinsics_matrix.return_value = np.eye(3)
            sensor.get_depth.return_value = np.ones((2, 2))
            capture.sensors[name] = sensor
            capture.poses[name] = Mock(side_effect=AssertionError("Private pose read during capture"))
        obs = capture.capture(0)
        self.assertEqual(set(obs["rgb"]), {"rgb", "intrinsics"})
        self.assertEqual(set(obs["rgbd"]), {"rgb", "intrinsics", "depth"})
        self.assertEqual(capture.visibility, {})
        capture.sensors["rgb"].get_depth.assert_not_called()

    def test_warmup_waits_for_all_streams_without_contributing_to_visibility(self):
        camera = SimpleNamespace(outputs={"head": ["rgb"], "wrist": ["rgb", "depth"]})
        cue = SimpleNamespace(paths=["/cue"], min_pixels=1, require_all=False)
        capture = CameraObservations(SimpleNamespace(cameras=camera), cue)
        renders = Mock()
        frames = [np.full((2, 2, 3), n, np.uint8) for n in range(5)]
        for name in camera.outputs:
            capture.sensors[name] = Mock()
            capture.sensors[name].get_intrinsics_matrix.return_value = np.eye(3)
            capture.sensors[name].get_rgb.side_effect = frames
            capture.annotators[name] = Mock()
        masks = [{"data": np.full((2, 2), n), "info": {"idToLabels": {"0": "/cue"}}}
                 for n in range(5)]
        masks[3] = masks[0]  # The cue is present in the first complete warm-up frame.
        capture.annotators["head"].get_data.side_effect = masks
        capture.annotators["wrist"].get_data.side_effect = [*masks[:2], {}, *masks[3:]]
        capture.sensors["wrist"].get_rgb.side_effect = [np.array([]), *frames[1:]]
        capture.sensors["wrist"].get_depth.side_effect = [None, None, np.zeros((2, 2)), np.zeros((2, 2)), np.ones((2, 2))]
        with self.assertWarnsRegex(RuntimeWarning, "wrist.rgb, wrist.depth"):
            capture.wait_for_streams(renders)
        self.assertEqual(capture.visibility, {})
        result = capture.capture(0)
        self.assertEqual(renders.call_count, 3)
        for name in camera.outputs:
            np.testing.assert_array_equal(result[name]["rgb"], frames[-1])
            self.assertEqual(capture.visibility[name]["initial_pixels"], 0)
            self.assertIsNone(capture.visibility[name]["first_seen_step"])
        np.testing.assert_array_equal(result["wrist"]["depth"], np.ones((2, 2)))

    def test_initial_stream_can_take_more_than_24_renders_to_attach(self):
        camera = SimpleNamespace(outputs={"head": ["rgb"]})
        capture = CameraObservations(SimpleNamespace(cameras=camera))
        sensor = capture.sensors["head"] = Mock()
        frame = np.full((2, 2, 3), 42, np.uint8)
        sensor.get_rgb.side_effect = [None] * 31 + [np.zeros_like(frame), frame]
        sensor.get_intrinsics_matrix.return_value = np.eye(3)
        render = Mock()
        with self.assertWarnsRegex(RuntimeWarning, "head.rgb"):
            capture.wait_for_streams(render)
        self.assertEqual(render.call_count, 31)
        result = capture.capture(0)
        np.testing.assert_array_equal(result["head"]["rgb"], frame)

    def test_empty_stream_stops_after_warmup_and_never_retries_a_timed_step(self):
        camera = SimpleNamespace(outputs={"wrist": ["rgb"]})
        capture = CameraObservations(SimpleNamespace(cameras=camera))
        sensor = capture.sensors["wrist"] = Mock()
        sensor.get_rgb.return_value = None
        sensor.get_intrinsics_matrix.return_value = np.eye(3)
        render = Mock()
        with patch("env.camera.warmup.monotonic", side_effect=[5., 5., 34., 35.]):
            with self.assertWarnsRegex(RuntimeWarning, "wrist.rgb"), self.assertRaisesRegex(RuntimeError, "wrist.rgb"):
                capture.wait_for_streams(render)
        self.assertEqual(render.call_count, 2)
        render.reset_mock()
        with self.assertRaisesRegex(RuntimeError, "wrist.rgb"):
            capture.capture(1)
        render.assert_not_called()

    def test_initial_observation_names_the_offending_field(self):
        camera = gym.spaces.Dict({
            "rgb": gym.spaces.Box(0, 255, (2, 2, 3), np.uint8),
            "depth": gym.spaces.Box(0, np.inf, (2, 2), np.float32),
        })
        space = gym.spaces.Dict({
            "state": gym.spaces.Dict({"left_arm": gym.spaces.Box(-np.inf, np.inf, (7,), np.float32)}),
            "vision": gym.spaces.Dict({"cam_head": camera}),
        })
        obs = space.sample()
        obs["vision"]["cam_head"]["depth"][:] = np.inf
        _check_initial_observation(space, obs)
        obs["vision"]["cam_head"]["rgb"] = np.zeros((2, 2, 4), np.uint8)
        with self.assertRaisesRegex(RuntimeError, r"vision.cam_head.rgb.*shape \(2, 2, 4\)"):
            _check_initial_observation(space, obs)
        obs = space.sample()
        obs["state"]["left_arm"][0] = np.inf
        with self.assertRaisesRegex(RuntimeError, "state.left_arm"):
            _check_initial_observation(space, obs)

    def test_no_segmentation_gives_no_fabricated_visibility_rate(self):
        task = registry.load_task("balance_scale")
        config = task.config
        obs = {"instruction": task.instruction_for(0)}
        info = dict(steps=2, success=False, head_travel_m=.1, head_rotation_rad=.3, visibility={})
        env = SimpleNamespace(scene_mode="clean", scene={}, task_name="balance_scale", config=config, dt=.04, fixed_camera=False,
                              robot_profile=load_robot(), reset=Mock(return_value=(obs, {})),
                              step=Mock(side_effect=[(obs, 0., False, False, {}), (obs, 0., False, True, info)]))
        policy = Mock()
        policy.act.return_value = [self.action]*4
        result = evaluate(env, policy, seeds=[0])
        self.assertIsNone(result["summary"]["head_visibility_rate"])
        self.assertEqual(result["summary"]["mean_steps"], 2)
        self.assertEqual(result["summary"]["mean_policy_calls"], 1)
        self.assertEqual(env.step.call_count, 2)

    def test_suite_pairs_each_task_and_weights_tasks_equally(self):
        def report(name, cue, camera, wins):
            return dict(task=name, camera=camera, policy="example:Policy", step_seconds=.04, max_steps=30,
                        task_config={"cue": {"kind": cue}}, environment={},
                        episodes=[dict(seed=i, scene={}, instruction=name, success=win) for i, win in enumerate(wins)],
                        summary={"success_rate": sum(wins)/len(wins)})

        active = suite_report({"fit_clevis_pin": report("fit_clevis_pin", "viewpoint", "active", [True]),
                               "insert_usb": report("insert_usb", "hidden", "active", [False]*5)})
        fixed = suite_report({"insert_usb": report("insert_usb", "hidden", "fixed", [False]*4+[True]),
                              "fit_clevis_pin": report("fit_clevis_pin", "viewpoint", "fixed", [False])})
        self.assertEqual(active["summary"], {"tasks": 2, "episodes": 6, "macro_success_rate": .5})
        delta = compare(active, fixed)
        self.assertEqual(delta["summary"]["macro_success_delta_pp"], 40.)
        self.assertEqual(delta["by_cue"]["hidden"]["macro_success_delta_pp"], -20.)
        self.assertEqual(delta["by_category"], {"viewpoint": delta["summary"]})
        self.assertEqual(active["by_category"], {"viewpoint": active["summary"]})
        self.assertEqual(delta["tasks"]["insert_usb"]["seeds"]["fixed_only"], [4])
        with self.assertRaises(ValueError):
            compare(active, fixed["tasks"]["fit_clevis_pin"])
        with self.assertRaises(ValueError):
            compare(active, {"tasks": {"fit_clevis_pin": fixed["tasks"]["fit_clevis_pin"]}})
        with self.assertRaises(ValueError):
            suite_report({"fit_clevis_pin": active["tasks"]["insert_usb"]})
        fixed["tasks"]["insert_usb"]["episodes"].pop()
        with self.assertRaises(ValueError):
            compare(active, fixed)


class ResumeTests(unittest.TestCase):
    def test_compare_cannot_use_a_previous_result_during_a_new_run(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "run.json"
            output.write_text('{"task": "old"}')
            log = EpisodeLog(output, {}, resume=False)
            log.save()
            cli = ["evaluate", "compare", str(output), str(output)]
            with patch("sys.argv", cli), self.assertRaisesRegex(ValueError, "run.json.partial"):
                main()
            self.assertTrue(log.partial.exists())
            self.assertEqual(json.loads(output.read_text()), {"task": "old"})

    def test_interrupted_task_only_replays_the_incomplete_episode(self):
        config = registry.load_task("clear_printer_jam").config
        obs = {"instruction": config.instruction}
        env = SimpleNamespace(scene_mode="clean", scene={}, task_name="clear_printer_jam", config=config, dt=.04, fixed_camera=False,
                              robot_profile=load_robot(), reset=Mock(return_value=(obs, {})), step=Mock())
        info = dict(steps=1, success=False, head_travel_m=.01, head_rotation_rad=.1, visibility={})
        env.step.side_effect = [(obs, 0., False, True, info), InterruptedError()]
        policy = Mock()
        policy.act.return_value = {"camera_arm": np.zeros(6)}
        settings = dict(policy="stub:Policy", fixed_camera=False, seeds=[4, 8])
        with TemporaryDirectory() as folder:
            output = Path(folder) / "run.json"
            log = EpisodeLog(output, settings, resume=False)
            with self.assertRaises(InterruptedError):
                evaluate(env, policy, seeds=settings["seeds"], progress=log)
            self.assertFalse(output.exists())
            self.assertTrue(log.partial.exists())
            partial = json.loads(log.partial.read_text())
            self.assertEqual(len(partial["completed"]["clear_printer_jam"]["episodes"]), 1)
            with self.assertRaisesRegex(ValueError, "partial"):
                compare(partial, partial)
            with self.assertRaises(FileExistsError):
                EpisodeLog(output, settings, resume=False)
            with self.assertRaisesRegex(ValueError, "settings"):
                EpisodeLog(output, settings | {"fixed_camera": True}, resume=True)

            log = EpisodeLog(output, settings, resume=True)
            with self.assertRaisesRegex(ValueError, "period"):
                log.episodes("clear_printer_jam", .08, [(4, None), (8, None)])
            with self.assertRaisesRegex(ValueError, "seed order"):
                log.episodes("clear_printer_jam", .04, [(8, None), (4, None)])
            # The finished prefix still agrees, but the pending seed was changed.
            with self.assertRaisesRegex(ValueError, "seed order"):
                log.episodes("clear_printer_jam", .04, [(4, None), (7, None)])
            env.reset.reset_mock()
            policy.reset.reset_mock()
            env.step.side_effect = [(obs, 1., True, False, info | {"success": True})]
            report = evaluate(env, policy, seeds=settings["seeds"], progress=log)
            env.reset.assert_called_once_with(seed=8)
            policy.reset.assert_called_once_with()
            self.assertEqual(report["summary"]["success_rate"], .5)
            self.assertEqual([e["seed"] for e in report["episodes"]], [4, 8])
            log.finish(json.dumps(report))
            self.assertEqual(json.loads(output.read_text()), report)
            self.assertEqual(list(output.parent.iterdir()), [output])
            self.assertFalse(log.partial.exists())

    def test_run_all_and_compare_through_cli_without_kit(self):
        class OneStepEnv:
            def __init__(self, task_name, robot_config, fixed_camera, measure_visibility, scene_mode):
                self.robot_profile = load_robot(robot_config)
                self.scene_mode = scene_mode
                self.scene = {"mode": scene_mode}
                self.task_name = task_name
                self.config = registry.load_task(task_name).config
                self.fixed_camera = fixed_camera or self.robot_profile.fixed_camera is not None
                self.dt = .04
                if measure_visibility:
                    raise AssertionError("Diagnostics must be opt-in")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def reset(self, seed):
                return {"instruction": registry.load_task(self.task_name).instruction_for(seed)}, {}

            def step(self, action):
                info = dict(steps=1, success=False, head_travel_m=0., head_rotation_rad=0., visibility={})
                return {}, 0., False, True, info

        def check_arguments(*args):
            self.assertEqual(sys.argv, ["evaluate"])
            return {}

        policy = Mock()
        policy.reset.side_effect = check_arguments
        policy.act.side_effect = check_arguments

        def factory(reference):
            check_arguments()
            return policy

        with (
            TemporaryDirectory() as folder,
            patch("scripts.evaluate.TaskEnv", OneStepEnv),
            patch("scripts.evaluate.application", return_value=nullcontext()),
            patch("scripts.evaluate.load_policy", side_effect=factory) as load,
            patch("builtins.print") as display,
        ):
            files = [str(Path(folder) / name) for name in ("active.json", "fixed.json")]
            for output, mode in zip(files, ([], ["--fixed-camera"])):
                cli = ["evaluate", "run", "all", "--policy", "stub:Policy", "--output", output,
                       "--seed", "301", "--rounds", "2", *mode]
                with patch("sys.argv", cli):
                    main()
                    self.assertIs(sys.argv, cli)
            self.assertEqual(load.call_count, 2)
            names = registry.list_tasks()
            total = 2 * len(names)
            self.assertEqual(policy.reset.call_count, 2*total)
            with patch("sys.argv", ["evaluate", "compare", *files]):
                main()
            result = json.loads(display.call_args.args[0])
            self.assertEqual(result["summary"]["tasks"], len(names))
            self.assertEqual(result["summary"]["pairs"], total)
            self.assertEqual(result["summary"]["macro_success_delta_pp"], 0.)
            self.assertEqual(set(result["by_cue"]), {"hidden", "viewpoint", "glare", "probe", "tool"})
            self.assertEqual({k: v["tasks"] for k, v in result["by_category"].items()},
                             {"viewpoint": 13, "probe": 3, "tool": 1})
            self.assertEqual(sorted(result["tasks"]), names)

            # A fixed stand is a separate hardware profile, even when the head stays still in both runs.
            stand = Path(folder) / "stand.json"
            cli = ["evaluate", "run", "recover_remote", "--rig", "fixed_camera", "--robot", "piper",
                   "--policy", "stub:Policy", "--seeds", "0", "--output", str(stand)]
            with patch("sys.argv", cli):
                main()
            report = json.loads(stand.read_text())
            self.assertEqual(report["camera"], "fixed")
            robot = report["environment"]["robot"]
            self.assertEqual(set(robot["robots"]), {"left_arm", "right_arm"})
            self.assertEqual(robot["robots"]["right_arm"]["type"], "piper")
            self.assertEqual(robot["fixed_camera"]["model"], "gemini_345lg")
