"""Review captures and link them to the recorded instructions and demonstration frames."""

from contextlib import redirect_stdout
import hashlib
from importlib.util import find_spec
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import yaml

from tasks.registry import load_task
from tasks.rounds import round_layouts
from test.demos import gallery, verify
from test.gallery import round_gallery
from test.layouts.bank import development_layouts, seeds_for


class RoundGalleryTests(unittest.TestCase):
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
            self.assertEqual([f["camera"] for f in stills()], ["头部"] * 3)
            index.update(panels={"cue": "left", "action": "right"}, four_sha256=hashlib.sha256(b"four").hexdigest())
            (take / "frames.json").write_text(json.dumps(index))
            self.assertEqual([f["camera"] for f in stills()], ["左腕", "右腕", "头部"])
            (take / "four.mp4").write_bytes(b"replacement")
            self.assertIsNone(stills())
            (take / "four.mp4").write_bytes(b"four")
            (take / "head.mp4").write_bytes(b"replacement")
            self.assertIsNone(stills())

    @unittest.skipUnless(find_spec("pxr"), "Run with bash scripts/usd_python.sh")
    def test_round_gallery_contains_original_frames_actual_instructions_and_offline_variants(self):
        for case in (("insert_usb", "MiniPC", "wiring", True), ("connect_monitor_power", "Monitor", "ports", False)):
            with self.subTest(task=case[0]):
                self.check_round_gallery(*case)

    def check_round_gallery(self, name, body, variant, experiment):
        from pxr import Usd

        task = load_task(name)
        spec = task.config.objects[body]
        path = f"/World/{body}"
        planner = round_layouts if experiment else development_layouts
        layouts = planner(name, seed=42, rounds=2)
        rows = []
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i, layout in enumerate(layouts):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=layout)
                poses = {path: np.eye(4)}
                poses[path][0, 3] = .004 * i
                rgb = np.full((480, 640, 3), i, dtype="u1")
                obs = dict(instruction=task.instruction_for(layout), vision=dict(cam_head=dict(rgb=rgb)))
                rows.append(round_gallery.capture(folder, name, 42, i, layout, obs, poses, task.objects,
                                                  experiment=experiment))
                if not i:
                    first = poses
            by_round = dict(seed=42, options={"round": 0}) if experiment else dict(development_seed=42, round=0)
            replays = [(dict(seed=layouts[0]), first), (by_round, first)]
            round_gallery.write_records(folder / name, rows, first, replays)
            with redirect_stdout(StringIO()):
                round_gallery.build(folder, [name])
            page = (folder / "index.html").read_text()
            self.assertNotIn("__CAPTURES__", page)
            schedule = "experiment" if experiment else "development"
            self.assertIn(f'"schedule":"{schedule}"', page)
            for row in rows:
                self.assertIn(row["instruction"], page)
                self.assertIn(row["variants"][f"{body} · {variant}"], page)
                if spec.instances:
                    model = spec.resolve(body, row["layout"]).asset
                    self.assertIn(f'"{body} · instance":"{model}"', page)
            self.assertEqual(rows[1]["poses"][path][0], 4)
            # Other experiments can be shorter and may use 63-bit seeds.
            others = {42 if experiment else 1: folder / "other #1", 2**63 - 1: folder / "other #2"}
            for seed, alt in others.items():
                number, = development_layouts(name, seed=seed, rounds=1)
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=number)
                obs["instruction"] = task.instruction_for(number)
                row = round_gallery.capture(alt, name, seed, 0, number, obs, first, task.objects)
                replays = [(dict(seed=number), first), (dict(development_seed=seed, round=0), first)]
                round_gallery.write_records(alt / name, [row], first, replays)
            with redirect_stdout(StringIO()):
                round_gallery.build(folder, [name], compare=others.values())
            page = (folder / "index.html").read_text()
            self.assertIn('"schedule":"development"', page)
            for seed, alt in others.items():
                self.assertIn(f'"seed":"{seed}"', page)
                number, = development_layouts(name, seed=seed, rounds=1)
                self.assertIn(f"other%20%23{alt.name[-1]}/{name}/00_{number}_cam_head.png", page)
            images = sorted((folder / name).glob("*.png"))
            images[0].write_bytes(images[1].read_bytes())
            with self.assertRaisesRegex(ValueError, "Wrong head frame"):
                round_gallery.build(folder, [name])

    def test_numeric_targets_belong_to_the_illustrated_layout(self):
        from tasks.definitions.insert_usb import requested_port
        from tasks.definitions.set_dosing_volume import target_ml
        from tasks.definitions.set_timer_dial import target_min

        views = yaml.safe_load((Path(__file__).parents[1] / "gallery" / "task_views.yaml").read_text())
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
        names = ("insert_usb", "set_timer_dial", "set_dosing_volume", "connect_monitor_power")
        rows = []
        for name in names:
            task = load_task(name, check_assets=False)
            goal = task.instruction_for(seeds_for(name)[-1])
            self.assertNotEqual(goal, task.config.instruction)
            rows.append(dict(task=name, instruction=goal, frames=7, fps=50))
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
            rows[-1]["fps"] = 25
            with self.assertRaisesRegex(ValueError, "one recording frame rate"):
                gallery.build(folder, partial=True)
