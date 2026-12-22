"""Replay, pairing and diversity of ordinary clean evaluations."""

from contextlib import redirect_stdout
from io import StringIO
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from scripts.episode_log import EpisodeLog
from scripts.episode_plan import select_layouts
from scripts.episode_report import compare
from scripts.evaluate import evaluate, main
from tasks.registry import list_tasks, load_task
from tasks.rounds import DEFAULT_ROUNDS, resolve_layout
from test.layouts.bank import DEVELOPMENT_ROUNDS, development_layouts, seeds_for
from test.layouts.poses import same_placement


class ScheduleTests(unittest.TestCase):
    def test_settled_placement_ignores_solver_noise_and_counts_rotations(self):
        pose = np.eye(4)
        original = {"part": np.eye(4)}
        pose[0, 3] = .00001
        self.assertTrue(same_placement(original, {"part": pose}))
        pose[0, 3] = .0002
        self.assertFalse(same_placement(original, {"part": pose}))
        self.assertTrue(same_placement(original, {"part": pose}, position_mm=1.0))
        pose[0, 3] = 0.
        pose[:2, :2] = [[0, 1], [-1, 0]]
        self.assertFalse(same_placement(original, {"part": pose}))

    def test_each_experiment_supplies_distinct_start_states_and_stable_prefixes(self):
        for name in list_tasks():
            with self.subTest(task=name):
                task = load_task(name, check_assets=False)
                layouts = select_layouts(name, seed=91)
                self.assertEqual(len(layouts), DEFAULT_ROUNDS)
                self.assertEqual(len({task.layout_key(s) for s in layouts}), DEFAULT_ROUNDS)
                self.assertNotEqual(layouts, select_layouts(name, seed=92))
                self.assertEqual(layouts[:8], select_layouts(name, seed=91, rounds=8))
                for index, layout in enumerate(layouts):
                    self.assertEqual(resolve_layout(name, 91, {"round": index}), layout)
                    self.assertEqual(resolve_layout(name, layout, {}), layout)
                    self.assertNotIn("{", task.instruction_for(layout))

    def test_three_development_runs_cover_the_bank_evenly_and_change_every_round(self):
        from collections import Counter

        for name in list_tasks():
            with self.subTest(task=name):
                pool = seeds_for(name)
                runs = [development_layouts(name, s) for s in (0, 1, 2)]
                for seed, run in enumerate(runs):
                    self.assertEqual(len(set(run)), DEVELOPMENT_ROUNDS)
                    self.assertEqual(development_layouts(name, seed, 6), run[:6])
                    full = development_layouts(name, seed, rounds=None)
                    self.assertCountEqual(full, pool)
                    self.assertEqual(full[:DEVELOPMENT_ROUNDS], run)
                for row in zip(*runs, strict=True):
                    self.assertEqual(len(set(row)), 3)
                counts = Counter(layout for run in runs for layout in run)
                self.assertEqual(set(counts), set(pool))
                self.assertLessEqual(max(counts.values()) - min(counts.values()), 1)

    def test_instruments_do_not_repeat_a_setting_with_submillimetre_jitter(self):
        from tasks.definitions import balance_scale, set_audio_mix, set_dosing_volume, set_timer_dial

        for module in (balance_scale, set_audio_mix, set_dosing_volume, set_timer_dial):
            name = module.__name__.rsplit(".", 1)[1]
            for experiment in (None, 0, 1, 2):
                seeds = seeds_for(name) if experiment is None else select_layouts(name, seed=experiment)
                with self.subTest(task=name, experiment=experiment):
                    self.check_instrument_spacing(module, name, seeds)

    def check_instrument_spacing(self, module, name, seeds):
        from tasks.definitions import set_audio_mix

        task = load_task(name, check_assets=False)
        rows = []
        for seed in seeds:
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
        name = "insert_usb"
        for opts in (dict(rounds=51), dict(rounds=0), dict(rounds=-2), dict(rounds=True),
                     dict(rounds=2, seeds=[3, 8]), dict(seed=1, seeds=[3, 8]), dict(seeds=[]),
                     dict(seeds=[1, 1]), dict(seed=-1), dict(seed=2**63), dict(seed=False)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                select_layouts(name, **opts)
        for index in (-1, 1.2, DEFAULT_ROUNDS, False):
            with self.assertRaises(ValueError):
                resolve_layout(name, 1, {"round": index})
        with self.assertRaises(ValueError):
            resolve_layout(name, None, {"round": 0})
        for seed in (-1, 2**63, False, 1.2):
            with self.assertRaises(ValueError):
                resolve_layout(name, seed, {})
        self.assertEqual(select_layouts(name, seeds=[90, 0]), [90, 0])

    def test_plan_is_offline_and_independent_of_suite_or_policy(self):
        output = StringIO()
        with patch("sys.argv", ["evaluate", "plan", "all", "--seed", "132", "--rounds", "3"]), \
                patch("scripts.evaluate.application") as launch, redirect_stdout(output):
            main()
        launch.assert_not_called()
        manifest = json.loads(output.getvalue())
        self.assertEqual(sorted(manifest), list_tasks())
        for name, seeds in manifest.items():
            self.assertEqual(seeds, select_layouts(name, seed=132, rounds=3))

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
