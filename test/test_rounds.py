"""Replay, pairing and diversity of ordinary clean evaluations."""

from contextlib import redirect_stdout
import hashlib
from importlib.util import find_spec
from io import StringIO
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
import yaml

from env.seed import resolve_layout
from scripts.episode_log import EpisodeLog
from scripts.episode_plan import DEFAULT_ROUNDS, select_layouts
from scripts.evaluate import compare, evaluate, main
from tasks.registry import list_tasks, load_task
from test.check_clean_rounds import same_placement
from test.demos import gallery, verify
from test import round_gallery


class ScheduleTests(unittest.TestCase):
    def test_round_movies_require_a_pair_for_the_exact_successful_layout(self):
        name = "insert_usb"
        instruction = load_task(name).instruction_for(1)
        meta = dict(task=name, seed=1, instruction=instruction, mode="record",
                    scene=dict(mode="clean"), result=dict(success=True))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            take = root / "takes" / name / "1"
            take.mkdir(parents=True)
            episode = root / "episodes" / name
            episode.mkdir(parents=True)
            (root / "multiview").mkdir()
            (root / f"{name}.mp4").write_bytes(b"head")
            (root / "multiview" / f"{name}.mp4").write_bytes(b"four")
            (episode / "result.json").write_text(json.dumps(meta))
            movie = round_gallery._recording(root, name, 1, instruction)
            self.assertEqual(movie["four"], "../multiview/insert_usb.mp4")
            self.assertIsNone(round_gallery._recording(root, name, 2, instruction))
            self.assertIsNone(round_gallery._recording(root, name, 1, "another port"))
            (episode / "result.json").unlink()
            (take / "head.mp4").write_bytes(b"head")
            (take / "result.json").write_text(json.dumps(meta))
            self.assertIsNone(round_gallery._recording(root, name, 1, instruction))
            (take / "four.mp4").write_bytes(b"four")
            movie = round_gallery._recording(root, name, 1, instruction)
            self.assertEqual(movie["head"], "../takes/insert_usb/1/head.mp4")
            for change in (dict(result=dict(success=False)), dict(scene=dict(mode="random"))):
                (take / "result.json").write_text(json.dumps({**meta, **change}))
                self.assertIsNone(round_gallery._recording(root, name, 1, instruction))

    def test_comparison_stills_belong_to_the_indexed_movie(self):
        name = "insert_usb"
        instruction = load_task(name).instruction_for(1)
        meta = dict(task=name, seed=1, instruction=instruction, mode="record", fps=25, frames=51,
                    scene=dict(mode="clean"), result=dict(success=True))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            take = root / "takes" / name / "1"
            take.mkdir(parents=True)
            (take / "result.json").write_text(json.dumps(meta))
            (take / "head.mp4").write_bytes(b"head")
            (take / "four.mp4").write_bytes(b"four")
            frames = dict(initial=0, cue=12, action=25, outcome=50)
            index = dict(sha256=hashlib.sha256(b"head").hexdigest(), frames=frames)
            (take / "frames.json").write_text(json.dumps(index))

            def stills():
                return round_gallery._recording(root, name, 1, instruction)["stills"]

            self.assertIsNone(stills())
            for key in frames:
                (take / f"{key}.png").write_bytes(b"image")
            self.assertEqual(stills()[0]["image"], "../takes/insert_usb/1/cue.png")
            self.assertEqual([f["seconds"] for f in stills()], [.48, 1., 2.])
            (take / "head.mp4").write_bytes(b"replacement")
            self.assertIsNone(stills())

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_round_gallery_contains_original_frames_actual_instructions_and_offline_variants(self):
        from pxr import Usd

        name = "insert_usb"
        task = load_task(name)
        layouts = select_layouts(name, task.config.evaluation_seeds, seed=42, rounds=2)
        rows = []
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i, layout in enumerate(layouts):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=layout)
                poses = {"/World/MiniPC": np.eye(4)}
                poses["/World/MiniPC"][0, 3] = .004 * i
                rgb = np.full((480, 640, 3), i, dtype="u1")
                obs = dict(instruction=task.instruction_for(layout), vision=dict(cam_head=dict(rgb=rgb)))
                rows.append(round_gallery.capture(folder, name, 42, i, layout, obs, poses, task.objects))
                if not i:
                    first = poses
            replays = [(dict(seed=layouts[0]), first), (dict(seed=42, options={"round": 0}), first)]
            round_gallery.write_records(folder / name, rows, first, replays)
            with redirect_stdout(StringIO()):
                round_gallery.build(folder, [name])
            page = (folder / "index.html").read_text()
            self.assertNotIn("__CAPTURES__", page)
            for row in rows:
                self.assertIn(row["instruction"], page)
                self.assertIn(row["variants"]["MiniPC · wiring"], page)
            self.assertEqual(rows[1]["poses"]["/World/MiniPC"][0], 4)
            # Other experiments can be shorter and may use 63-bit seeds.
            others = {1: folder / "other #1", 2**63 - 1: folder / "other #2"}
            for seed, alt in others.items():
                number, = select_layouts(name, task.config.evaluation_seeds, seed=seed, rounds=1)
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=number)
                obs["instruction"] = task.instruction_for(number)
                row = round_gallery.capture(alt, name, seed, 0, number, obs, first, task.objects)
                replays = [(dict(seed=number), first), (dict(seed=seed, options={"round": 0}), first)]
                round_gallery.write_records(alt / name, [row], first, replays)
            with redirect_stdout(StringIO()):
                round_gallery.build(folder, [name], compare=others.values())
            page = (folder / "index.html").read_text()
            for seed, alt in others.items():
                self.assertIn(f'"seed":"{seed}"', page)
                number, = select_layouts(name, task.config.evaluation_seeds, seed=seed, rounds=1)
                self.assertIn(f"other%20%23{alt.name[-1]}/{name}/00_{number}_cam_head.png", page)
            images = sorted((folder / name).glob("*.png"))
            images[0].write_bytes(images[1].read_bytes())
            with self.assertRaisesRegex(ValueError, "Wrong head frame"):
                round_gallery.build(folder, [name])

    def test_settled_placement_ignores_solver_noise_and_counts_rotations(self):
        pose = np.eye(4)
        original = {"part": np.eye(4)}
        pose[0, 3] = .00001
        self.assertTrue(same_placement(original, {"part": pose}))
        pose[0, 3] = .0002
        self.assertFalse(same_placement(original, {"part": pose}))
        pose[0, 3] = 0.
        pose[:2, :2] = [[0, 1], [-1, 0]]
        self.assertFalse(same_placement(original, {"part": pose}))

    def test_numeric_targets_belong_to_the_illustrated_layout(self):
        from tasks.definitions.insert_usb import requested_port
        from tasks.definitions.set_dosing_volume import target_ml
        from tasks.definitions.set_timer_dial import target_min

        views = yaml.safe_load(Path(__file__).with_name("task_views.yaml").read_text())
        for name, value, unit in (("insert_usb", requested_port, "号"),
                                  ("set_dosing_volume", target_ml, "mL"),
                                  ("set_timer_dial", target_min, "分钟")):
            with self.subTest(task=name):
                view = views[name]
                # Titles and goals are also shown beside movies from different layouts.
                self.assertNotRegex(view["title"] + view["goal"], rf"\d+\s*{unit}")
                captions = " ".join(shot["caption"] for shot in view["shots"])
                self.assertIn(f"{value(view['seed'])} {unit}", captions)

    def test_exported_instructions_use_the_recorded_layout(self):
        names = ("insert_usb", "set_timer_dial", "set_dosing_volume")
        rows = []
        for name in names:
            task = load_task(name, check_assets=False)
            goal = task.instruction_for(task.config.evaluation_seeds[-1])
            self.assertNotEqual(goal, task.config.instruction)
            rows.append(dict(task=name, instruction=goal, frames=7))
        with TemporaryDirectory() as tmp, patch.object(gallery, "collect", return_value=rows), \
                redirect_stdout(StringIO()):
            folder = Path(tmp)
            gallery.build(folder, partial=True)
            path = folder / "instruction.yaml"
            self.assertEqual(yaml.safe_load(path.read_text()), {r["task"]: r["instruction"] for r in rows})
            path.write_text("insert_usb: wrong port")
            with patch.object(verify, "complete_gallery", return_value={"episodes": rows}), \
                    self.assertRaisesRegex(ValueError, "instruction.yaml"):
                verify.verify(folder)

    def test_every_task_supplies_distinct_clean_rounds_and_stable_prefixes(self):
        for name in list_tasks():
            with self.subTest(task=name):
                task = load_task(name, check_assets=False)
                pool = task.config.evaluation_seeds
                layouts = select_layouts(name, pool, seed=91)
                self.assertEqual(len(layouts), DEFAULT_ROUNDS)
                self.assertEqual(len(set(layouts)), DEFAULT_ROUNDS)
                self.assertLess(set(layouts), set(pool))
                self.assertNotEqual(set(layouts), set(select_layouts(name, pool, seed=92)))
                self.assertEqual(layouts[:8], select_layouts(name, pool, seed=91, rounds=8))
                full = select_layouts(name, pool, seed=91, all_layouts=True)
                self.assertCountEqual(full, pool)
                self.assertEqual(full[:DEFAULT_ROUNDS], layouts)
                for index, layout in enumerate(layouts):
                    self.assertEqual(resolve_layout(name, pool, 91, {"round": index}), layout)
                    self.assertEqual(resolve_layout(name, pool, layout, {}), layout)
                    self.assertNotIn("{", task.instruction_for(layout))

    def test_three_benchmark_runs_cover_the_bank_evenly_and_change_every_round(self):
        from collections import Counter

        for name in list_tasks():
            with self.subTest(task=name):
                pool = load_task(name, check_assets=False).config.evaluation_seeds
                runs = [select_layouts(name, pool, seed=s) for s in (0, 1, 2)]
                for s, run in enumerate(runs):
                    self.assertEqual(len(set(run)), DEFAULT_ROUNDS)
                    self.assertEqual(select_layouts(name, pool, seed=s, rounds=6), run[:6])
                    self.assertEqual(select_layouts(name, pool, seed=s, all_layouts=True)[:50], run)
                    self.assertEqual(resolve_layout(name, pool, s, {"round": 49}), run[-1])
                for row in zip(*runs, strict=True):
                    self.assertEqual(len(set(row)), 3)
                counts = Counter(layout for run in runs for layout in run)
                self.assertEqual(set(counts), set(pool))
                self.assertLessEqual(max(counts.values()) - min(counts.values()), 1)

    def test_instruments_do_not_repeat_a_setting_with_submillimetre_jitter(self):
        from tasks.definitions import balance_scale, set_audio_mix, set_dosing_volume, set_timer_dial

        for module in (balance_scale, set_audio_mix, set_dosing_volume, set_timer_dial):
            name = module.__name__.rsplit(".", 1)[1]
            task = load_task(name, check_assets=False)
            rows = []
            for seed in task.config.evaluation_seeds:
                condition = module.layout(seed)
                # Both faders start at five regardless of the printed cue card.
                start = (5, 5) if module is set_audio_mix else condition[-1]
                rows.append((seed, start, (condition, task.instruction_for(seed)), np.array(module.placement(seed))))
            for (i, a, target_a, xy), (j, b, target_b, other) in combinations(rows, 2):
                if a != b:
                    continue
                # With matching settings, require more displacement than the
                # 2.2 mm spacing between graduations on the dosing gauge.
                minimum_mm = 3. if target_a == target_b else 1.
                self.assertGreaterEqual(np.linalg.norm(xy - other), minimum_mm, (name, i, j))

    def test_ambiguous_or_repeating_requests_fail_before_starting_isaac(self):
        pool = [3, 8, 10]
        for opts in (dict(rounds=4), dict(rounds=0), dict(rounds=-2), dict(rounds=True),
                     dict(rounds=1, all_layouts=True), dict(rounds=2, seeds=pool), dict(seed=1, seeds=pool),
                     dict(seed=None, seeds=[1, 1]), dict(seed=-1), dict(seed=2**63), dict(seed=False)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                select_layouts("task", pool, **opts)
        for index in (-1, 1.2, 3, False):
            with self.assertRaises(ValueError):
                resolve_layout("task", pool, 1, {"round": index})
        with self.assertRaises(ValueError):
            resolve_layout("task", pool, None, {"round": 0})
        for seed in (-1, 1.5, 2**63, False):
            with self.assertRaises(ValueError):
                resolve_layout("task", pool, seed, {})
        with self.assertRaises(ValueError):
            select_layouts("task", [1, 1], seed=0)
        self.assertEqual(select_layouts("task", pool, seeds=[90, 0]), [90, 0])

    def test_plan_is_offline_and_independent_of_suite_or_policy(self):
        output = StringIO()
        with patch("sys.argv", ["evaluate", "plan", "all", "--seed", "132", "--rounds", "3"]), \
                patch("scripts.evaluate.application") as launch, redirect_stdout(output):
            main()
        launch.assert_not_called()
        manifest = json.loads(output.getvalue())
        self.assertEqual(sorted(manifest), list_tasks())
        for name, seeds in manifest.items():
            pool = load_task(name, check_assets=False).config.evaluation_seeds
            self.assertEqual(seeds, select_layouts(name, pool, seed=132, rounds=3))

    def test_resumed_clean_run_matches_fixed_camera_and_never_leaks_round_information(self):
        name = "insert_usb"
        task = load_task(name, check_assets=False)
        env = SimpleNamespace(scene_mode="clean", scene={"mode": "clean"}, task_name=name,
                              config=task.config, dt=.04, fixed_camera=False)
        resets = []

        def reset(*, seed):
            resets.append(seed)
            return {"instruction": task.instruction_for(seed), "state": {}, "vision": {}}, {}

        env.reset = reset
        result = dict(success=False, steps=0, reason="incomplete", head_travel_m=0., head_rotation_rad=0., visibility={})
        policy = Mock()
        policy.act.return_value = None
        count = 5
        options = dict(seed=147, rounds=count)
        with TemporaryDirectory() as folder:
            out = Path(folder) / "active.json"
            env.finish = Mock(side_effect=[result, result, InterruptedError()])
            with self.assertRaises(InterruptedError):
                evaluate(env, policy, **options, progress=EpisodeLog(out, options, resume=False))
            env.finish = Mock(return_value=result)
            active = evaluate(env, policy, **options, progress=EpisodeLog(out, options, resume=True))
        self.assertEqual(active["experiment_seed"], 147)
        self.assertEqual(active["rounds"], count)
        ids = [e["seed"] for e in active["episodes"]]
        self.assertEqual(resets, ids[:3] + ids[2:])
        self.assertEqual([e["round"] for e in active["episodes"]], list(range(count)))
        self.assertEqual(len(set(ids)), count)
        env.fixed_camera = True
        with self.assertRaisesRegex(ValueError, "exact order"):
            evaluate(env, policy, seeds=ids, order_seed=32)
        fixed = evaluate(env, policy, **options, order_seed=32)
        self.assertEqual(compare(active, fixed)["pairs"], count)
        self.assertTrue(all(ids[e["round"]] == e["seed"] for e in fixed["episodes"]))
        for call in policy.act.call_args_list:
            self.assertEqual(set(call.args[0]), {"instruction", "state", "vision"})
