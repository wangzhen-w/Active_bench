"""Keep the curated cases out of task definitions, policy runs and distribution files."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import yaml

from env.paths import ROOT
from scripts.episode_plan import cases, select_layouts
from tasks.registry import list_tasks, load_task
from tasks.rounds import DEFAULT_ROUNDS, round_layouts
from test.layouts.__main__ import main as preview
from test.layouts.bank import SEED_FILE, development_layouts, seeds_for


class DevelopmentLayouts(unittest.TestCase):
    def test_each_active_task_has_one_bank_and_no_embedded_examples(self):
        banks = yaml.safe_load(SEED_FILE.read_text(encoding="utf-8"))
        self.assertEqual(sorted(banks), list_tasks())
        for name, seeds in banks.items():
            with self.subTest(task=name):
                self.assertGreaterEqual(len(seeds), 2)
                self.assertEqual(seeds_for(name), seeds)
                self.assertNotIn("evaluation_seeds", load_task(name, check_assets=False).config.model_dump())
                self.assertCountEqual(development_layouts(name, rounds=None), seeds)

    def test_development_preview_has_its_own_order_and_does_not_mutate_seeds(self):
        original = seeds_for("balance_scale")
        with patch.object(sys, "argv", ["test.layouts", "balance_scale", "--all-layouts"]), \
                redirect_stdout(StringIO()) as output:
            preview()
        full = json.loads(output.getvalue())["balance_scale"]
        self.assertEqual(full, original)
        self.assertCountEqual(full, original)
        self.assertEqual(seeds_for("balance_scale"), original)
        self.assertEqual(development_layouts("balance_scale", rounds=3), full[:3])
        self.assertNotEqual(round_layouts("balance_scale", 0, 3), full[:3])

    def test_bad_banks_and_round_counts_fail_early(self):
        for values in ([], [0, 0], [-1], [False], [2**63]):
            with self.subTest(values=values), patch("test.layouts.bank._bank", return_value={"task": values}):
                with self.assertRaises(ValueError):
                    seeds_for("task")
        for count in (0, -1, True, len(seeds_for("insert_usb")) + 1):
            with self.assertRaises(ValueError):
                development_layouts("insert_usb", rounds=count)
        with self.assertRaisesRegex(ValueError, "No development layouts"):
            seeds_for("untwist_bag_strap")


class ExperimentLayouts(unittest.TestCase):
    def test_experiments_cover_distinct_tasks_and_discrete_starts(self):
        for name in list_tasks():
            task = load_task(name, check_assets=False)
            with self.subTest(task=name):
                rows = [seed for group in (0, 1, 2) for seed in select_layouts(name, seed=group)]
                self.assertEqual(len(rows), 150)
                self.assertEqual(len(set(rows)), len(rows))
                self.assertEqual(len({task.layout_key(seed) for seed in rows}), len(rows))

    def test_monitor_batches_use_distinct_mechanical_settings_until_the_next_draw(self):
        from tasks.definitions.align_dual_monitors import layout

        # The stand has 256 poses, enough for five separate 50-round experiments.
        for start in (0, 5):
            settings = [layout(s) for experiment in range(start, start + 5)
                        for s in round_layouts("align_dual_monitors", experiment)]
            self.assertEqual(len(set(settings)), 250)

    def test_explicit_replay_can_request_even_nearly_identical_starts(self):
        from math import dist

        from tasks.definitions.set_dosing_volume import layout, placement

        a, b = 873703917, 1595100370
        self.assertEqual(layout(a)[1], layout(b)[1])
        self.assertLess(dist(placement(a), placement(b)), 0.1)
        self.assertEqual(select_layouts("set_dosing_volume", seeds=[a, b]), [a, b])
        self.assertFalse({a, b}.issubset(round_layouts("set_dosing_volume", 2)))

    def test_default_random_mode_pairs_each_round_with_one_background(self):
        layouts = select_layouts("insert_usb", seed=0)
        self.assertEqual(len(layouts), DEFAULT_ROUNDS)
        self.assertEqual(cases("insert_usb", "clean", layouts, None), [(s, None) for s in layouts])
        self.assertEqual(cases("insert_usb", "random", layouts, None), [(s, s) for s in layouts])
        self.assertEqual(len(cases("insert_usb", "random", layouts, [7, 22])), 2 * DEFAULT_ROUNDS)
        with self.assertRaises(ValueError):
            cases("insert_usb", "random", layouts, None, order_seed=-1)

    def test_plan_runs_in_a_copy_without_development_files_or_assets(self):
        # The public plan should work on a CPU-only checkout before installing assets.
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("env", "env_cfg", "scripts", "tasks"):
                shutil.copytree(ROOT / name, folder / name,
                                ignore=shutil.ignore_patterns("__pycache__", "deprecated"))
            result = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.evaluate", "plan", "all", "--seed", "1"],
                cwd=folder, env={**os.environ, "PYTHONPATH": str(folder)},
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {name: round_layouts(name, 1) for name in list_tasks()})
            self.assertFalse((folder / "assets").exists())
