"""Run privileged demonstration scripts separately from the blind policy evaluator."""

import argparse
import json
from pathlib import Path

import numpy as np

from env.motion.control import joint_state
from env.simulation.config import load_config as load_simulation
from env.simulation.runtime import application
from env.task_env import TaskEnv
from test.demos.catalog import CATALOG, DEFAULT_VIDEO_FPS, DEMO_SUITES, VIDEO_RATES, select_tasks
from test.demos.contacts import ArmContacts, enable_arm_reports
from test.demos.driver import EpisodeEnded, Pilot, serial
from test.layouts.bank import seeds_for


class Rehearsal(TaskEnv):
    """Omit subsequent RGB frames during physics-only waypoint development."""

    def reset(self, **kwargs):
        self.fast = False
        initial = super().reset(**kwargs)
        self.fast = True
        self.paint = self._sim.render
        self._sim.render = lambda: None
        return initial

    def snapshot(self):
        for frame in range(8):
            self.paint()
            if self._viewfinder is not None and frame == 2:
                self._viewfinder.update()
        return super()._observe()

    def _observe(self):
        if not self.fast:
            return super()._observe()
        return {"state": joint_state(self._arms)}


def run_one(root, name, seed=None, mode="probe", verbose=True, check_contacts=False,
            video_fps=DEFAULT_VIDEO_FPS, *, fixed_camera=False, extra_renders=0):
    if extra_renders < 0 or (extra_renders and mode != "record"):
        raise ValueError("Extra renders must be nonnegative and are only available for recordings")
    if fixed_camera and mode == "record":
        raise ValueError("A published recording must follow its camera path")
    seed = CATALOG[name]["seed"] if seed is None else seed
    root.mkdir(parents=True, exist_ok=True)
    from test.demos.record import Filming

    with (Filming if mode == "record" else Rehearsal)(
        name, scene_mode="clean", fixed_camera=fixed_camera
    ) as env:
        if seed < 0 or (mode == "record" and seed not in seeds_for(env.task_name)):
            raise ValueError("Use a registered layout for the demonstration")
        if check_contacts:
            enable_arm_reports(env)
        if mode == "record":
            env.extra_renders = extra_renders
        obs, _ = env.reset(seed=seed)
        if env._task.check_success():
            raise RuntimeError(f"{name} seed {seed} was already solved at reset")
        print("RESET", name, seed, env.scene["room"], env.scene["lamps"], flush=True)
        recorder = None
        if mode in ("record", "sample") or fixed_camera:
            from test.demos.record import Recorder

            recorder = Recorder(root, mode, env, video_fps)
        audit = ArmContacts(env) if check_contacts else None
        try:
            p = Pilot(env, obs, recorder, verbose)
            p.mark("initial")
            try:
                p.hold(0.4)
                env._task.play_once(p)
                if p.tracking:
                    raise ValueError(f"{name}: camera is still moving at the end of play_once")
                p.hold(0.72, "end")
            except EpisodeEnded:
                pass
            result = p.info or env.finish()
            if result["success"] != env._task.check_success():
                raise RuntimeError(f"{name} seed {seed} has inconsistent task and environment verdicts")
            print("RESULT", json.dumps(result, default=serial, ensure_ascii=False), flush=True)
            record = dict(
                task=name,
                seed=seed,
                scene=env.scene,
                mode=mode,
                instruction=obs["instruction"],
                time_step=env.dt,
                antialiasing=env._env.simulation_settings.antialiasing,
                extra_renders=extra_renders,
                phases=p.notes,
                views=p.view_starts,
                result=result,
            )
            if recorder is not None:
                record.update(recorder.details())
            if fixed_camera:
                from test.demos.check import final_view

                # Measure the lens throughout the run. Requested camera targets are ignored by TaskEnv.
                fixed = final_view(np.asarray(recorder.poses), recorder.fps)
                if fixed["first_frame"] != 0:
                    raise ValueError(f"{name} seed {seed}: camera moved during a fixed rehearsal")
                record["fixed_camera"] = fixed
                print("FIXED", name, seed, json.dumps(fixed), flush=True)
            if audit is not None:
                record["arm_contacts"] = audit.report
            np.save(root / "actions.npy", np.asarray(p.history))
            (root / "result.json").write_text(
                json.dumps(record, default=serial, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
            )
            if audit is not None:
                audit.check()
            return result
        finally:
            if audit is not None:
                audit.close()
            if recorder:
                recorder.close()


def layouts(tasks, *, seed=None, all_layouts=False, rehearsal=False):
    """Only rehearsals may try new layouts before registration."""
    if seed is not None and (len(tasks) != 1 or all_layouts):
        raise ValueError("Choose one task when specifying a single seed")
    result = []
    for name in tasks:
        registered = seeds_for(name)
        selected = registered if all_layouts else [CATALOG[name]["seed"] if seed is None else seed]
        for number in selected:
            if number < 0 or (number not in registered and not rehearsal):
                raise ValueError(f"{name} has no registered layout {number}")
            result.append((name, number))
    return result


def take_dir(folder, task, seed):
    """Keep explicitly selected layouts separate from the annotated gallery."""
    return folder / "takes" / task / str(seed)


def jobs(folder, cases, *, resume, standalone, check_contacts=False, video_fps=DEFAULT_VIDEO_FPS, extra_renders=0):
    """Only skip matching, verified movies when resuming an interrupted run."""
    from test.demos.check import check

    antialiasing = load_simulation().antialiasing
    todo = []
    for task, seed in cases:
        if standalone:
            target = take_dir(folder, task, seed)
            files = [target]
        else:
            target = folder / "episodes" / task
            files = [target / "result.json", folder / (task + ".mp4"), folder / "multiview" / (task + ".mp4")]
        if not any(path.exists() for path in files):
            todo.append((task, seed))
        elif not resume:
            raise FileExistsError(f"{target} already exists. Use --resume or a new output folder.")
        else:
            record = check(target, layout=(task, seed)) if standalone else check(target, gallery=folder)
            if record["task"] != task:
                raise ValueError(f"Wrong capture in {target}")
            if record["fps"] != video_fps:
                raise ValueError(f"Expected {video_fps} fps in {target}. Use a fresh recording directory.")
            if record.get("extra_renders", 0) != extra_renders:
                raise ValueError(f"Expected {extra_renders} extra renders per frame in {target}.")
            if record.get("antialiasing") != antialiasing:
                raise ValueError(f"Expected antialiasing {antialiasing} in {target}. Use a fresh recording directory.")
            if check_contacts and not record.get("arm_contacts"):
                raise ValueError(f"No contact report in {target}. Use a fresh recording directory.")
    return todo


def render(folder, cases, *, mode, verbose, standalone, suite, check_contacts=False,
           video_fps=DEFAULT_VIDEO_FPS, fixed_camera=False, extra_renders=0):
    import shutil
    import tempfile

    from test.demos.check import check, publish
    from test.demos.gallery import build

    failed = []
    for task, seed in cases:
        take = Path(tempfile.mkdtemp(prefix=f"{task}-{seed}-", dir=folder))
        print(f"Running {task} seed {seed} in {take}", flush=True)
        result = run_one(take, task, seed=seed, mode=mode, verbose=verbose, check_contacts=check_contacts,
                         video_fps=video_fps, fixed_camera=fixed_camera, extra_renders=extra_renders)
        if not result["success"]:
            # Keep evidence for diagnosis. Never put a failed take in the index.
            failed.append(f"{task} seed {seed}")
            continue
        if mode != "record":
            continue
        if standalone:
            check(take, layout=(task, seed))
            target = take_dir(folder, task, seed)
            target.parent.mkdir(exist_ok=True, parents=True)
            take.rename(target)
            print(f"Recorded {target}", flush=True)
        else:
            publish(take, folder)
            build(folder, partial=True, suite=suite)
            shutil.rmtree(take)
    if failed:
        raise RuntimeError(
            f"Unsuccessful demonstrations left for inspection in {folder}: {', '.join(failed)}"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("tasks", nargs="*", help=f"Task names or one suite ({', '.join(DEMO_SUITES)}), default all")
    parser.add_argument(
        "--mode",
        choices=["record", "sample", "probe"],
        default="record",
        help="Full video, rendered phase frames, or physics rehearsal",
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--seed", type=int, help="One layout seed. Recording requires a registered seed")
    selection.add_argument("--all-layouts", action="store_true", help="Run every registered layout")
    parser.add_argument("--resume", action="store_true", help="Verify and reuse existing published movies")
    parser.add_argument("--video-fps", type=int, choices=VIDEO_RATES, default=DEFAULT_VIDEO_FPS,
                        help="Record at 25 or 50 fps (default). Commands always run at 25 Hz.")
    parser.add_argument("--extra-renders", type=int, default=0,
                        help="Additional RTX passes at the same physical pose before saving each video frame")
    parser.add_argument("--log-phases", action="store_true", help="Log privileged waypoint diagnostics")
    parser.add_argument("--check-contacts", action="store_true",
                        help="Report gripper loads and fail on other robot contacts during execution")
    parser.add_argument("--fixed-camera", action="store_true",
                        help="Hold the camera arm still in a probe or sample rehearsal and check the lens pose")
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    suite = args.tasks[0] if len(args.tasks) == 1 and args.tasks[0] in DEMO_SUITES else "all"
    if args.resume and args.mode != "record":
        parser.error("--resume requires --mode record")
    if args.extra_renders < 0 or (args.extra_renders and args.mode != "record"):
        parser.error("--extra-renders requires a nonnegative count and --mode record")
    if args.fixed_camera and args.mode == "record":
        parser.error("--fixed-camera is for --mode probe or --mode sample")
    standalone = args.seed is not None or args.all_layouts
    try:
        tasks = select_tasks(args.tasks)
        cases = layouts(tasks, seed=args.seed, all_layouts=args.all_layouts, rehearsal=args.mode != "record")
    except ValueError as error:
        parser.error(str(error))
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    if args.mode == "record":
        cases = jobs(folder, cases, resume=args.resume, standalone=standalone,
                     check_contacts=args.check_contacts, video_fps=args.video_fps, extra_renders=args.extra_renders)
    if cases:
        with application(args.renderer_gpu):
            render(folder, cases, mode=args.mode, verbose=args.log_phases, standalone=standalone, suite=suite,
                   check_contacts=args.check_contacts, video_fps=args.video_fps, fixed_camera=args.fixed_camera,
                   extra_renders=args.extra_renders)
    elif not standalone:
        from test.demos.gallery import build

        build(folder, partial=True, suite=suite)


if __name__ == "__main__":
    main()
