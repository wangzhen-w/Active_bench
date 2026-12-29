"""Offline checks on the demonstration catalogue and the assembled camera arm."""

from inspect import signature
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from tasks.definitions.balance_scale import BalanceScale
from tasks.registry import installed_tasks, list_tasks, load_task
from test.demos.catalog import CATALOG, moments, select_tasks
from test.demos.check import check, check_path, check_phone, final_view, motion
from test.demos.compat import video_sources
from test.demos.compilation import timecode, timeline
from test.demos.contacts import ArmContacts
from test.demos.driver import Pilot
from test.demos.gallery import complete_gallery, lens_series, stills
from test.demos.highlights import CLIPS, FOUR
from test.demos.kinematics import TABLE_HEIGHT, offline_chains
from test.demos.record import Filming, Recorder, observer_pose
from test.demos.replay import command, measured
from test.demos.runner import jobs, layouts, run_one, take_dir
from test.demos.verify import phone_stills, replay_evidence, viewing_guide
from test.demos.views import load_views, samples, trajectory
from test.layouts.bank import seeds_for

PATHS = json.loads((Path(__file__).parents[1] / "demos" / "paths.json").read_text())


class DemoTests(unittest.TestCase):
    def test_fixed_camera_rehearsal_uses_measured_poses_and_both_wrist_streams(self):
        env = SimpleNamespace(dt=.04, fixed_camera=True, snapshot=Mock())
        rgb = {key: {"rgb": np.full((5, 8, 3), level, np.uint8)}
               for key, level in (("cam_head", 15), ("cam_left_wrist", 50), ("cam_right_wrist", 100))}
        env.snapshot.return_value = {"vision": rgb}
        env._cameras = SimpleNamespace(poses={"cam_head": lambda: np.eye(4)})
        pilot = SimpleNamespace(env=env)
        state = {name: np.zeros(n) for name, n in (("left_arm", 7), ("right_arm", 7), ("camera_arm", 6))}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "camera path"):
                run_one(root, "find_album", mode="record", fixed_camera=True)
            for mode in ("probe", "sample"):
                writer = Recorder(root, mode, env, 50)
                writer.capture(env, state, None)
                writer.mark(pilot, 0)
                self.assertEqual(writer.details()["fps"], 25)
                with np.load(root / "trace.npz") as data:
                    np.testing.assert_array_equal(data["world_from_lens_usd"][0], np.diag([1, -1, -1, 1]))
                if mode == "probe":
                    env.snapshot.assert_not_called()
                    self.assertFalse((root / "frames").exists())
            env.snapshot.assert_called_once_with()
            for suffix, level in (("", 15), ("_left", 50), ("_right", 100)):
                with Image.open(root / "frames" / f"0000{suffix}.png") as saved:
                    np.testing.assert_equal(np.asarray(saved), level)

    def test_contact_actor_id_can_be_reused_by_the_next_scene(self):
        from test.demos.contacts import _path

        paths = Mock()
        paths.intToSdfPath.side_effect = ("/World/Gallery/Head", "/World/Timer/Knob")
        with patch.dict("sys.modules", {"pxr": SimpleNamespace(PhysicsSchemaTools=paths)}):
            self.assertEqual(_path(987), "/World/Gallery/Head")
            self.assertEqual(_path(987), "/World/Timer/Knob")

    def test_arm_contacts_distinguish_contact_forces_from_proximity(self):
        fingers = ["/World/left_arm/link7", "/World/left_arm/link8"]
        other_arm = ["/World/left_arm/link4", "/World/camera_arm/link2"]
        scene = SimpleNamespace(settings=SimpleNamespace(dt=.004), scene=object())
        env = SimpleNamespace(_steps=23, _sim=scene, _task=SimpleNamespace(objects={"Drive": object()}))
        with patch("test.demos.contacts.robot_links", return_value=(fingers + other_arm, [(0, 1)])), \
                patch.dict("sys.modules", {"omni.physx": Mock()}):
            sensor = ArmContacts(env)
        self.addCleanup(sensor.close)

        def contact(a, b, impulse=.016):
            header = SimpleNamespace(actor0=a, actor1=b, num_contact_data=2, contact_data_offset=0)
            points = [SimpleNamespace(impulse=[impulse, 0, 0], separation=-.00008),
                      SimpleNamespace(impulse=[0, 0, 0], separation=-.0004)]
            with patch("test.demos.contacts._path", side_effect=lambda name: name):
                sensor._update([header], points)

        contact(*fingers)
        contact(other_arm[0], "/World/Table/tabletop", 0.)
        with self.assertRaisesRegex(ValueError, "No measured gripper contact"):
            sensor.check()
        contact("/World/Drive/Case", fingers[1])
        sensor.check()
        self.assertEqual(sensor.report[fingers[1] + " <> /World/Drive/Case"],
                         dict(allowed=True, peak_n=4., depth_mm=.08, action_index=23))
        for pair in [(fingers[0], "/World/Table/tabletop"), (other_arm[0], "/World/Drive/Case"),
                     (fingers[0], other_arm[1]), tuple(other_arm)]:
            sensor.report.clear()
            contact(*pair)
            with self.assertRaisesRegex(ValueError, "Unexpected robot contacts"):
                sensor.check()

    def test_gallery_verifies_the_requested_suite_in_order(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for suite in ("core", "records", "all"):
                names = select_tasks([suite])
                for chosen in (names, names[:-1], names[::-1]):
                    data = dict(suite=suite, tasks=len(chosen), episodes=[dict(task=k) for k in chosen])
                    (root / "results.json").write_text(json.dumps(data))
                    if chosen == names:
                        self.assertEqual(complete_gallery(root), data)
                    else:
                        with self.assertRaises(ValueError):
                            complete_gallery(root)

    def test_probe_keyframes_retain_camera_and_timing(self):
        with TemporaryDirectory() as tmp, patch("test.demos.gallery.extract_stills") as grab:
            root = Path(tmp)
            head, four = root / "head.mp4", root / "four.mp4"
            head.write_bytes(b"head")
            four.write_bytes(b"four")
            labels = [("initial", 0, ""), ("cue", 17, ""), ("action", 41, ""), ("outcome", 55, "")]
            panels = {"cue": "right", "action": "right"}
            stills(head, four, root, labels, panels)
            self.assertEqual(len(grab.call_args_list), 2)
            self.assertEqual(grab.call_args_list[0].args, (
                head, root, [(root / "initial.png", 0), (root / "outcome.png", 55)], None))
            self.assertEqual(grab.call_args_list[1].args, (
                four, root, [(root / "cue.png", 17), (root / "action.png", 41)], "right"))
            meta = json.loads((root / "frames.json").read_text())
            self.assertEqual(meta["panels"], panels)
            self.assertNotEqual(meta["sha256"], meta["four_sha256"])
            for key, _, _ in labels:
                (root / f"{key}.png").touch()
            grab.reset_mock()
            stills(head, four, root, labels, panels)
            grab.assert_not_called()
            four.write_bytes(b"new four")
            stills(head, four, root, labels, panels)
            self.assertEqual(grab.call_count, 2)
            for invalid in ({"cue": "robot"}, {"missing": "right"}):
                with self.assertRaisesRegex(ValueError, "Unknown"):
                    stills(head, four, root, labels, invalid)

    def test_task_selection_for_recording_and_replay(self):
        self.assertEqual(select_tasks([]), select_tasks(["all"]))
        self.assertCountEqual(select_tasks(["all"]), list_tasks())
        self.assertEqual(select_tasks(["core"]), list_tasks("core"))
        self.assertEqual(select_tasks(["records"]), ["water_basil", "find_album"])
        explicit = ["recover_remote", "connect_monitor_power"]
        self.assertEqual(select_tasks(explicit), explicit)
        for invalid in (["all", "recover_remote"], ["core", "core"], explicit * 2, ["unknown"]):
            with self.assertRaises(ValueError):
                select_tasks(invalid)

    def test_catalog(self):
        self.assertEqual(set(CATALOG), set(installed_tasks()))
        self.assertEqual(set(PATHS), set(CATALOG))
        self.assertEqual(list(CLIPS), list(CATALOG))
        self.assertTrue(FOUR <= set(CATALOG))
        for name, entry in CATALOG.items():
            with self.subTest(task=name):
                task = load_task(name)
                self.assertIn(entry["seed"], seeds_for(name))
                self.assertIn("play_once", vars(type(task)))
                signature(task.play_once).bind(object())
                self.assertEqual(len(entry["moments"]), 2)
                self.assertTrue(entry["note"] and PATHS[name])
                tags = [view["tag"] for view in PATHS[name]]
                self.assertEqual(len(tags), len(set(tags)), "Two camera moves share the same name")
                for label, offset, caption in entry["moments"]:
                    self.assertTrue(label and caption)
                    self.assertIsInstance(offset, int)
                vantage = observer_pose(name)
                self.assertGreater(vantage[2, 1], 0)
                self.assertAlmostEqual(np.linalg.det(vantage[:3, :3]), 1.0)

    def test_balance_scale_corrects_the_poise_using_the_released_beam(self):
        task = load_task("balance_scale", check_assets=False)
        self.assertIsInstance(task, BalanceScale)
        # The two visible stamps put the 70 g graduation at 102.1 mm.
        task.weights_g = {"Weight": 50, "RearWeight": 20}
        pilot = Mock(spec=Pilot)
        frame = np.eye(4)
        beam = np.eye(4)
        poise = np.eye(4)
        beam[:3, :3] = Rotation.from_euler("y", -3.5, degrees=True).as_matrix()
        poise[:3, 3] = beam[:3, 0] * 40
        pilot.pose.side_effect = {"Scale/Frame": frame, "Scale/Beam": beam, "Scale/Poise": poise}.__getitem__
        # Read a positive deflection after the trial, then a level beam after correction.
        readings = iter(((1.25, 107.725), (0., 102.1)))

        def settle(seconds, tag):
            angle, position = next(readings)
            beam[:3, :3] = Rotation.from_euler("y", angle, degrees=True).as_matrix()
            poise[:3, 3] = beam[:3, 0] * position

        pilot.hold.side_effect = settle
        task.play_once(pilot)
        self.assertEqual([call.args[0] for call in pilot.look.call_args_list], ["brass weights", "poise and needle"])
        np.testing.assert_allclose([call.args[4] for call in pilot.slide.call_args_list], [62.1, -5.625])
        for call in pilot.slide.call_args_list:
            # Follow a change of push direction with the fingertip, not the palm.
            self.assertLess(call.kwargs["lean"] * call.args[4], 0.)
        pilot.home.assert_called_once()

    def test_wrist_lean_rotates_about_the_transverse_axis_without_tilting_the_push_path(self):
        direction = np.array([0., -1., 0.])
        centre = np.array([20., 30., 135.])
        for travel, lean in ((12., -4.), (-12., 4.)):
            pilot = Mock(spec=Pilot)
            Pilot.slide(pilot, "L", "poise", centre, direction, travel, 22., 0., tilt=48., lean=lean)
            align, push = pilot.move.call_args_list[1:3]
            np.testing.assert_allclose(align.args[1], centre)
            np.testing.assert_allclose(push.args[1] - centre, np.sign(travel) * 15. * direction)
            # In this mounting the transverse axis is world X and the rail points along -Y.
            expected = Rotation.from_euler("XY", [lean, -48.], degrees=True).as_matrix() @ Pilot.vertical(0.)
            for call in pilot.move.call_args_list:
                np.testing.assert_allclose(call.kwargs["rot"], expected, atol=1e-10)

    def test_experts_cover_the_registered_set_and_preserve_seed_zero(self):
        expected = [(name, seed) for name in CATALOG for seed in seeds_for(name)]
        self.assertEqual(layouts(list(CATALOG), all_layouts=True), expected)
        self.assertEqual(layouts(["balance_scale"], seed=0), [("balance_scale", 0)])
        self.assertEqual(layouts(["balance_scale"]), [("balance_scale", CATALOG["balance_scale"]["seed"])])
        with self.assertRaisesRegex(ValueError, "no registered layout"):
            layouts(["balance_scale"], seed=-1)
        with self.assertRaisesRegex(ValueError, "one task"):
            layouts(list(CATALOG), seed=0)

    def test_standalone_resume_checks_existing_takes_and_preserves_the_gallery(self):
        cases = [("balance_scale", 0), ("balance_scale", 1)]
        with TemporaryDirectory() as tmp, patch("test.demos.check.check") as verify:
            folder = Path(tmp)
            (folder / "balance_scale.mp4").touch()
            self.assertEqual(jobs(folder, cases, resume=False, standalone=True), cases)
            take = take_dir(folder, *cases[0])
            self.assertEqual(take, folder / "takes/balance_scale/0")
            take.mkdir(parents=True)
            with self.assertRaises(FileExistsError):
                jobs(folder, cases, resume=False, standalone=True)
            verify.assert_not_called()
            verify.return_value = {"task": "balance_scale", "fps": 50, "antialiasing": "DLAA"}
            self.assertEqual(jobs(folder, cases, resume=True, standalone=True), cases[1:])
            verify.assert_called_once_with(take, layout=cases[0])
            with self.assertRaisesRegex(ValueError, "25 fps"):
                jobs(folder, cases, resume=True, standalone=True, video_fps=25)
            with patch.dict(verify.return_value, antialiasing="DLSS"), self.assertRaisesRegex(ValueError, "DLAA"):
                jobs(folder, cases, resume=True, standalone=True)
            with self.assertRaisesRegex(ValueError, "contact report"):
                jobs(folder, cases, resume=True, standalone=True, check_contacts=True)
            verify.return_value["arm_contacts"] = {"pair": {"allowed": True}}
            self.assertEqual(jobs(folder, cases, resume=True, standalone=True, check_contacts=True), cases[1:])
            verify.side_effect = ValueError("wrong layout")
            with self.assertRaisesRegex(ValueError, "wrong layout"):
                jobs(folder, cases, resume=True, standalone=True)

    def test_standalone_checks_are_independent_of_gallery_captions(self):
        name = "stamp_carton"
        spec = load_task(name).config
        seed = next(s for s in seeds_for(name) if s != CATALOG[name]["seed"])
        record = dict(
            task=name, mode="record", seed=seed, instruction=spec.instruction,
            scene=dict(mode="clean", room="maker_workshop", table="rectangular_table",
                       finish="white_oak", lamps="bench_key"),
            result=dict(success=True, reason="success", steps=50, seconds=2),
            frames=51, fps=25, time_step=0.04, phases=[[0, "initial"], [50, "end"]],
        )
        with TemporaryDirectory() as tmp, patch("test.demos.check.probe") as probe, patch(
            "test.demos.check.check_trace", return_value=dict(roll_deg=1, camera_error_rad=0)
        ):
            root = Path(tmp)
            path = root / "result.json"
            path.write_text(json.dumps(record))
            self.assertEqual(check(root, layout=(name, seed)), record)
            self.assertEqual(probe.call_count, 2)
            # A task can succeed even if the camera arm folded into itself.
            pair = "/World/camera_arm/link2 <> /World/camera_arm/link6"
            record["arm_contacts"] = {pair: {"allowed": False}}
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "Unexpected robot contacts.*link6"):
                check(root, layout=(name, seed))
            record["arm_contacts"] = {}
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "No measured gripper contact"):
                check(root, layout=(name, seed))
            record["arm_contacts"] = {"finger <> stamp": {"allowed": True}}
            record.update(fps=50, frames=101)
            path.write_text(json.dumps(record))
            self.assertEqual(check(root, layout=(name, seed)), record)
            self.assertEqual(probe.call_args.args[-2:], (101, 50))
            path.write_text(json.dumps(dict(record, frames=51)))
            with self.assertRaisesRegex(ValueError, "timeline"):
                check(root, layout=(name, seed))
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "layout"):
                check(root)
            record["scene"]["lamps"] = "card_spot"
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "scene"):
                check(root, layout=(name, seed))

    def test_phone_stills_match_framing_and_shutter(self):
        from PIL import Image

        phone = dict(initial=0, framed=15, exposure=39)
        phases = [[0, "initial"], [15, "framed"], [31, "ready"], [43, "take photo"], [52, "end"]]
        record = dict(phases=phases, phone_frames=phone, time_step=.04, fps=25)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for tag in phone:
                Image.new("RGB", (900, 1200), "white").save(root / f"phone_{tag}.png")
            check_phone(root, record)
            check_phone(root, dict(record, fps=50, phone_frames=dict(initial=0, framed=30, exposure=77)))
            for bad in (dict(framed=14), dict(exposure=31), dict(exposure=44), dict(exposure=38.5)):
                with self.assertRaisesRegex(ValueError, "shutter"):
                    check_phone(root, dict(record, phone_frames=phone | bad))
            with self.assertRaisesRegex(ValueError, "shutter"):
                check_phone(root, dict(record, phases=phases[:3]))
            Image.new("RGB", (640, 480), "white").save(root / "phone_exposure.png")
            with self.assertRaisesRegex(ValueError, "Unexpected phone image"):
                check_phone(root, record)

    def test_phone_movie_is_recorded_separately_and_agrees_with_its_stills(self):
        from PIL import Image

        record = dict(task="photograph_homework", phone_frames=dict(initial=0, framed=8, exposure=20))
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            root = folder / "episodes" / record["task"]
            root.mkdir(parents=True)
            self.assertEqual(video_sources(folder, record)["phone"], (root / "phone.mp4", 900, 1200))
            self.assertEqual(set(video_sources(folder, {"task": "hang_picture"})), {"head", "four"})
            for tag, value in zip(record["phone_frames"], (20, 100, 200)):
                Image.new("RGB", (8, 12), (value,) * 3).save(root / f"phone_{tag}.png")
            frames = np.array([np.full((12, 8, 3), n, np.uint8) for n in (21, 102, 198)])
            with patch("test.demos.verify.read_stills", return_value=frames) as reader:
                self.assertGreater(min(phone_stills(root, record).values()), 40)
                self.assertEqual([item[1] for item in reader.call_args.args[1]], [0, 8, 20])
                reader.return_value = frames[::-1]
                with self.assertRaisesRegex(ValueError, "Phone image and video disagree"):
                    phone_stills(root, record)

    def test_phases_are_unambiguous_and_chronological(self):
        name = next(iter(CATALOG))
        (a, da, _), (b, db, _) = CATALOG[name]["moments"]
        take = dict(task=name, phases=[[100 - da, a], [200 - db, b]], frames=301, fps=25, time_step=.04)
        self.assertEqual([frame for _, frame, _ in moments(take)], [0, 100, 200, 300])
        doubled = dict(take, frames=601, fps=50)
        self.assertEqual([frame for _, frame, _ in moments(doubled)], [0, 200, 400, 600])
        for phases in (
            [[100 - da, a]],
            [[100 - da, a], [110 - da, a], [200 - db, b]],
            [[200 - da, a], [100 - db, b]],
        ):
            with self.assertRaises(ValueError):
                moments(dict(take, phases=phases))

    def test_reject_displaced_camera_targets(self):
        name = "set_dosing_volume"
        segment = PATHS[name][0]
        base = np.zeros((10, 6))
        n = round(segment["t"] / 0.04)
        actual = samples(np.array([base[0], *segment["q"]]), n)
        end = 10 + n + round(segment["linger"] / 0.04)
        record = dict(task=name, phases=[[end, segment["tag"]]], views=[[10, segment["tag"]]], time_step=0.04)
        tail = np.repeat(actual[-1:], end + 3 - n - 10, axis=0)
        commands = np.concatenate((base, actual, tail))
        check_path(commands, record)
        commands[-1, 0] += 0.01
        with self.assertRaisesRegex(ValueError, "commands differ"):
            check_path(commands, record)

    def test_replay_command_order(self):
        row = np.arange(20, dtype=float)
        target = command(row)
        self.assertEqual(list(target), ["left_arm", "right_arm", "camera_arm"])
        self.assertEqual([len(q) for q in target.values()], [7, 7, 6])
        self.assertEqual((target["left_arm"][6], target["right_arm"][6]), (6, 13))
        np.testing.assert_array_equal(measured({"state": dict(reversed(list(target.items())))}), row)

    def test_replay_reports_check_provenance_and_separate_metric_equality(self):
        record = dict(
            task="insert_usb", seed=1, scene=dict(seed=2), frames=11, result=dict(steps=5, metrics={"depth_mm": 10.2})
        )
        evidence = dict(
            task="insert_usb",
            seed=1,
            scene_seed=2,
            actions_sha256="original",
            recorded_steps=5,
            replay_steps=5,
            success=True,
            reason="success",
            max_joint_difference_rad=0.0,
            max_opening_difference=0.0,
            metrics={"depth_mm": 10.2},
        )
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertIsNone(replay_evidence(folder, record, "original"))
            (folder / "replay").mkdir()
            path = folder / "replay/insert_usb.json"
            path.write_text(json.dumps(evidence))
            self.assertTrue(replay_evidence(folder, record, "original")["identical_metrics"])
            with self.assertRaisesRegex(ValueError, "Stale"):
                replay_evidence(folder, record, "rerun")
            evidence["metrics"]["depth_mm"] += 0.0001
            path.write_text(json.dumps(evidence))
            self.assertFalse(replay_evidence(folder, record, "original")["identical_metrics"])
            evidence["replay_steps"] -= 1
            path.write_text(json.dumps(evidence))
            with self.assertRaisesRegex(ValueError, "Inconsistent"):
                replay_evidence(folder, record, "original")
            evidence.update(success=False, reason="lost")
            path.write_text(json.dumps(evidence))
            self.assertFalse(replay_evidence(folder, record, "original")["success"])

    def test_viewing_guide_uses_video_length_and_individual_replays(self):
        row = dict(
            number=1,
            task="insert_usb",
            title="插盘",
            primary="insert_usb.mp4",
            multiview="multiview/insert_usb.mp4",
            moments=[{}, dict(frame=10, image="cue.png", camera="头部")],
            fps=25,
        )
        stats = dict(
            seed=2,
            scene_seed=0,
            frames=26,
            roll_deg=1.25,
            final_view=dict(duration_s=0.2),
            replay=None,
        )
        gallery = dict(
            episodes=[row],
            fps=25,
            highlights=False,
            compilation=False,
            overview=False,
            rooms=False,
            changes=False,
            validation=True,
            objects=False,
            materials=True,
        )
        report = dict(
            episodes=[stats],
            tasks=1,
            replayed=0,
            replay_successes=0,
            frames_per_stream=26,
            video_seconds=1.04,
        )
        guide = viewing_guide(gallery, report)
        self.assertIn("| 2 | 0 | [头部 0.40 s](cue.png) | 1.04 s | 1.25° | 0.20 s | 未重放 |", guide)
        self.assertNotIn("highlights.mp4", guide)
        self.assertIn("(materials/index.html)", guide)
        self.assertIn("(validation/index.html)", guide)
        self.assertNotIn("changes/index.html", guide)
        stats.update(replay=dict(success=False))
        report["replayed"] = 1
        self.assertIn("[未通过](replay/insert_usb.json)", viewing_guide(gallery, report))

    def test_chapters_include_initial_and_final_frames(self):
        entries = [
            dict(
                task=name,
                title=title,
                frames=n,
                fps=25,
                success=True,
                moments=[dict(frame=i, text=str(i)) for i in (0, 3, n - 2, n - 1)],
            )
            for name, title, n in [("a", "接球", 41), ("b", "调节", 88)]
        ]
        chapters, captions = timeline(entries)
        self.assertEqual([(x["start_ms"], x["end_ms"]) for x in chapters], [(0, 1640), (1640, 5160)])
        self.assertIn("00:00:01,560 --> 00:00:01,640", captions)
        self.assertIn("00:00:01,640 --> 00:00:01,760", captions)
        chapters, captions = timeline([dict(row, fps=50) for row in entries])
        self.assertEqual([(x["start_ms"], x["end_ms"]) for x in chapters], [(0, 820), (820, 2580)])
        self.assertIn("00:00:00,820 --> 00:00:00,880", captions)
        self.assertEqual(timecode(3600120), "01:00:00,120")
        entries[0]["success"] = False
        with self.assertRaises(ValueError):
            timeline(entries)

    def test_all_interpolated_head_paths_are_upright(self):
        try:
            import pxr.Usd  # noqa: F401
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for the assembled kinematics")
        chains = offline_chains()
        camera = chains["C"]
        for name, segments in PATHS.items():
            with self.subTest(task=name):
                joints = [camera.home]
                prefixes = {}
                pilot = SimpleNamespace(
                    chains=chains, env=SimpleNamespace(dt=0.04), current=lambda _: joints[-1]
                )

                def validate_motion():
                    poses = np.stack([camera.fk(q) for q in joints])
                    poses[:, :3, 3] /= 1000
                    nominal = np.zeros((len(poses), 20))
                    nominal[:, 14:] = joints
                    stats = motion(nominal[1:], nominal, poses, 25)
                    self.assertGreater(stats["travel_m"], 0.01)
                    self.assertLess(stats["max_speed_m_s"], 0.35)
                    return poses, stats

                for segment in segments:
                    if segment.get("alternative"):
                        validate_motion()
                        joints = [camera.home]
                    if "start_after" in segment:
                        # Check the completed search branch before following a
                        # different continuation of exactly the same prefix.
                        validate_motion()
                        joints = prefixes[segment["start_after"]].copy()
                    self.assertFalse(segment.get("shoulders") and segment.get("track"))
                    for side, angle in segment.get("shoulders", {}).items():
                        self.assertIn(side, ("L", "R"))
                        self.assertTrue(chains[side].low[0] <= angle <= chains[side].high[0])
                    joints.extend(trajectory(pilot, segment["q"], segment["t"]))
                    prefixes[segment["tag"]] = joints.copy()
                poses, stats = validate_motion()
                if name == "build_card_house":
                    stops = {tag: camera.fk(path[-1]) for tag, path in prefixes.items()}
                    # A small lateral shift clears the specular patch. Keep
                    # the card at reading distance and the work area in view.
                    initial = camera.fk(camera.home)[:3, 3]
                    read = stops["build plan"][:3, 3]
                    card = np.array([-70., 0., 75.])
                    self.assertGreater(abs(read[1] - initial[1]), 85.)
                    self.assertLess(np.linalg.norm(read - initial), 180.)
                    self.assertGreater(np.linalg.norm(read - card), 400.)
                    self.assertLess(stats["travel_m"], .55)
                    self.assertGreater(stops["work area"][2, 3], 340.)

    def test_reflection_crosses_each_sample_for_every_registered_lamp_position(self):
        try:
            from pxr import Usd, UsdGeom
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for the assembled kinematics")

        name = "mark_surface_defect"
        camera = offline_chains()["C"]
        task = load_task(name)
        for seed in seeds_for(name):
            with self.subTest(seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task.setup(stage, seed=seed)
                cache = UsdGeom.XformCache()

                def position(prim):
                    world = cache.GetLocalToWorldTransform(prim).ExtractTranslation()
                    return np.asarray(world)*1000 - [0, 0, TABLE_HEIGHT]

                tray = position(task.objects["Tray"])
                plane = tray[2]+29
                # Mirror the actual emitter across the polished surface.
                mirror = position(task.objects["Lamp"].GetChild("Strip"))
                mirror[2] = 2*plane - mirror[2]
                views = [v for v in load_views(name, seed, camera).values() if not v.get("track")]
                for view, row in zip(views, (74, 0, -74), strict=True):
                    frame = camera.fk(np.asarray(view["q"][-1]))
                    eye = frame[:3, 3]
                    ray = mirror - eye
                    hit = eye + ray * ((plane - eye[2]) / ray[2])
                    np.testing.assert_allclose(hit - tray, [35, row, 29], atol=2.)
                    x, y, z = frame[:3, :3].T @ (hit - eye)
                    self.assertLess(np.hypot(x, y), -.31 * z)

    def test_tea_approach_keeps_the_lid_in_view_past_the_wrist(self):
        try:
            from pxr import Usd
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for the assembled kinematics")
        from env.camera.config import load_config
        from test.checks.check_reading_views import frame

        name = "serve_tea_tin"
        chains = offline_chains()
        head = load_config().cameras["cam_head"]
        bounds = np.tan(np.radians(head.fov) / 2)
        for seed in seeds_for(name):
            with self.subTest(seed=seed):
                stage = Usd.Stage.CreateInMemory()
                task = load_task(name)
                task.setup(stage, seed=seed)
                # Use the expert's actual drawer stroke, grasp and approach height.
                pilot = Mock(rotation=Pilot.rotation, vertical=Pilot.vertical)
                pilot.pose.side_effect = lambda path: frame(stage, path)
                pilot.fixture.return_value = np.eye(4)
                task.play_once(pilot)
                moves = {call.kwargs["tag"]: call.args[1] for call in pilot.move.call_args_list}
                side, item, offset, rot, _, _, high = pilot.pick.call_args.args
                tin = frame(stage, item)[:3, 3] + moves["pull"] - moves["lower to pull"]
                lid = tin + [0, 0, 82.4]
                arm = chains[side]
                approach = arm.solve([*(tin + offset)[:2], high], rot=rot)
                wrist = arm.frames(approach)[-2]
                shot = load_views(name, seed, chains["C"])["tea bays"]
                lens = chains["C"].fk(shot["q"][-1])
                ray = lid - lens[:3, 3]
                local = ray @ lens[:3, :3]
                self.assertTrue(np.all(np.abs(local[:2]) < -local[2] * bounds))
                # The X5 wrist body spans 130 mm along local Z with a 32 mm
                # radius. Its centre line must clear the sight line to the lid.
                axis = wrist[:3, 3] + np.arange(0, 131, 5)[:, None] * wrist[:3, 2]
                delta = axis - lens[:3, 3]
                t = np.clip(delta @ ray / (ray @ ray), 0, 1)
                self.assertGreater(np.linalg.norm(delta - t[:, None] * ray, axis=1).min(), 32.)

    def test_domino_front_view_exposes_both_ends(self):
        from itertools import product

        try:
            from pxr import Usd, UsdGeom
        except ImportError:
            self.skipTest("Run with scripts/usd_python.sh for the assembled kinematics")
        import trimesh

        name = "complete_domino_chain"
        config = load_task(name).config
        spec = config.objects["Board"]
        stage = Usd.Stage.Open(str(spec.entry))
        board = stage.GetDefaultPrim()
        camera = offline_chains()["C"]
        read, = (item["q"][-1] for item in PATHS[name] if item["tag"] == "read both ends")

        def mesh(part):
            prim = UsdGeom.Mesh(board.GetChild("Visuals").GetChild(part))
            return trimesh.Trimesh(
                np.asarray(prim.GetPointsAttr().Get()),
                np.asarray(prim.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3),
                process=False,
            )

        # Five covers the centre and corners, six adds both edge centres.
        ends = ("Near", "Far")
        parts = ("Left", "Right", "BackPanel", "Cap", "Trim")
        covers = trimesh.util.concatenate([mesh(end + part) for end in ends for part in parts])
        to_board = Rotation.from_euler("z", -spec.yaw, degrees=True)
        for end, number in product(ends, (5, 6)):
            board.GetVariantSet(end).SetVariantSelection(str(number))
            dots = mesh(end + "Pips").split()
            self.assertEqual(len(dots), number)
            points = np.vstack([d.vertices[np.isclose(d.vertices[:, 2], d.bounds[1, 2])] for d in dots])
            for label, joints in {"initial": camera.home, "front": read}.items():
                lens = camera.fk(np.asarray(joints))[:3, 3] + [0, 0, TABLE_HEIGHT]
                for signs in ((0, 0), *product((-1, 1), repeat=2)):
                    with self.subTest(end=end, pose=label, number=number, corner=signs):
                        shift = np.r_[np.multiply(config.board_range_mm, signs), 0.]
                        eye = to_board.apply((lens - shift) / 1000 - spec.position)
                        blocked = covers.ray.intersects_any(points, eye - points)
                        self.assertTrue(np.all(~blocked if label == "front" else blocked))

    def test_camera_plot_uses_displacement_and_signed_roll(self):
        poses = np.tile(np.eye(4), (3, 1, 1))
        poses[:, :3, :3] = (
            Rotation.from_euler("x", 90, degrees=True).as_matrix()
            @ Rotation.from_euler("z", [0, 1.53, -2.01], degrees=True).as_matrix()
        )
        poses[:, 0, 3] = [0.12, 0.45, 0.17]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            np.savez(root / "trace.npz", world_from_lens_usd=poses)
            trace = lens_series(root, 25)
        self.assertEqual(trace["distance_mm"], [0, 330, 50])
        self.assertEqual(trace["roll_deg"], [0, 1.53, -2.01])
        self.assertEqual(trace["final_start"], 2)

    def test_final_view_counts_only_the_last_contiguous_hold(self):
        poses = np.tile(np.eye(4), (12, 1, 1))
        self.assertEqual(final_view(poses, 25)["duration_s"], 11 / 25)
        poses[2, 0, 3] = 0.00012
        poses[6, :3, :3] = Rotation.from_euler("x", 0.09, degrees=True).as_matrix()
        poses[8, 1, 3] = 0.00004
        poses[9, :3, :3] = Rotation.from_euler("z", 0.02, degrees=True).as_matrix()
        view = final_view(poses, 25)
        self.assertEqual(view["first_frame"], 7)
        self.assertEqual(view["duration_s"], 4 / 25)
        self.assertAlmostEqual(view["max_distance_mm"], 0.04)
        self.assertAlmostEqual(view["max_turn_deg"], 0.02)
        poses[10, 2, 3] = 0.00011
        self.assertEqual(final_view(poses, 25)["duration_s"], 0.0)

    def test_rail_and_grip_errors_are_distinguished(self):
        poses = np.repeat(np.eye(4)[None], 3, axis=0)
        poses[:, :3, :3] = Rotation.from_euler("x", 90, degrees=True).as_matrix()
        state = np.zeros((3, 20))
        actions = np.zeros((2, 20))
        state[:, [6, 13]] = 0.17  # Fingers stopped by the load.
        self.assertEqual(motion(actions, state, poses, 25)["arm_error_rad"], 0.0)
        state[-1, 18] = 0.052
        with self.assertRaisesRegex(ValueError, "tracking"):
            motion(actions, state, poses, 25)
        state[-1, 18] = 0.0
        poses[:, :3, :3] = Rotation.from_euler("x", -90, degrees=True).as_matrix()
        with self.assertRaisesRegex(ValueError, "camera motion"):
            motion(actions, state, poses, 25)

    def test_midpoint_records_a_physical_step_without_repeating_an_action(self):
        env = Filming.__new__(Filming)
        env._env = SimpleNamespace(simulation_settings=SimpleNamespace(antialiasing="DLAA"))
        env._sim, env._task, env._cameras = Mock(), Mock(), Mock()
        env.dt, env._ticks, env._steps, env._arms = .04, 10, 0, {}
        arm = Mock()
        with TemporaryDirectory() as tmp, patch("test.demos.record.joint_state") as state:
            writer = Recorder(Path(tmp), "record", env, 50)
            self.assertEqual(env.midpoint, writer.capture)
            env.midpoint = Mock()
            for tick in range(1, 11):
                env._control_tick([(arm, 1., 2., 0.)], tick)
                self.assertEqual(env.midpoint.call_count, int(tick >= 5))
                self.assertEqual(arm.command.call_args.args[0], 1 + tick / 10 * 2)
            env.midpoint.assert_called_once_with(env, state.return_value, env._cameras.capture.return_value)
            self.assertEqual(env._sim.step.call_count, 10)
            self.assertEqual(env._task.evaluate.call_count, 10)
            # The tenth tick renders automatically inside the real simulator.
            self.assertEqual(env._sim.render.call_count, 3)
            self.assertEqual(env._steps, 0)

    def test_video_samples_and_actions_use_different_time_bases(self):
        poses = np.repeat(np.eye(4)[None], 5, axis=0)
        poses[:, :3, :3] = Rotation.from_euler("x", 90, degrees=True).as_matrix()
        poses[:, 0, 3] = [0., .002, .003, .004, .006]
        state = np.zeros((5, 20))
        state[:, 0] = [0., .05, .10, .15, .20]
        targets = state[2::2].copy()
        stats = motion(targets, state, poses, 50, stride=2)
        self.assertEqual(stats["arm_error_rad"], 0.)
        self.assertAlmostEqual(stats["max_speed_m_s"], .10)
        self.assertAlmostEqual(stats["travel_m"], .006)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            motion(targets, state[:-1], poses[:-1], 50, stride=2)
        with self.assertRaisesRegex(ValueError, "tracking"):
            motion(state[1::2], state, poses, 50, stride=2)
