"""Synchronous, full-rate recording from the simulator. Never feed the studio view to the policy."""

import subprocess

import numpy as np
from PIL import Image

from env.motion.control import joint_state
from env.task_env import TaskEnv
from test.demos.kinematics import ARMS


def observer_pose(name):
    # A high three-quarter view from the far side shows both working arms and the moving head.
    eye = np.array([0.57, -0.4, 1.49])
    at = np.array([-0.138, 0.031, 0.875])
    if name in (
        "shelve_tray",
        "stamp_carton",
    ):
        eye[1], at[1] = 0.295, -0.005
    if name == "inspect_casters":
        eye = np.array([.241, -.30, 1.30])
        at = np.array([-.15, .025, .835])
    if name == "separate_hangers":
        eye = np.array([.288, .284, 1.28])
        at = np.array([-.137, -.012, .84])
    if name == "load_device_stands":
        eye = np.array([.386, -.243, 1.151])
        at = np.array([-.122, .0, .857])
    if name == "find_album":
        eye = np.array([-.362, .352, 1.22])
        at = np.array([-.123, -.06, .875])
    if name == "water_basil":
        eye = np.array([.32, .26, 1.31])
        at = np.array([-.054, -.008, .878])
    if name == "select_acrylic_sheet":
        eye = np.array([.36, -.108, 1.39])
        at = np.array([-.113, .0, .8])
    if name == "recover_remote":
        eye = np.array([-0.42, 0.75, 1.26])
    if name == "clear_printer_jam":
        eye = np.array([-0.35, -0.71, 1.39])
    if name == "connect_monitor_power":
        # View the cable side in profile. From the opposite corner the
        # camera arm passes directly between the observer and the socket.
        eye = np.array([-0.135, 0.92, 1.35])
        at = np.array([-0.145, 0.063, 0.982])
    if name == "unplug_fan":
        # From the seat side both appliances fit and the backrest clears the socket sight line.
        eye = np.array([.67, -1.42, 2.17])
        at = np.array([-.025, 0., .85])
    if name == "aim_spotlight":
        eye = np.array([-.74, -.68, 1.58])
        at = np.array([-.02, .0, 1.06])
    if name == "align_dual_monitors":
        eye = np.array([-.88, .63, 1.24])
        at = np.array([-.20, -.094, .87])
    if name == "clear_spray_arm":
        eye = np.array([-.83, .89, 1.57])
        at = np.array([-.126, 0., .97])
    if name == "steady_monitor_riser":
        eye = np.array([-.75, .72, 1.31])
        at = np.array([-.18, .015, .925])
    if name == "photograph_homework":
        eye = np.array([.79, .48, 1.48])
        at = np.array([-.11, -.07, .93])
    if name == "hang_picture":
        eye = np.array([-.81, -.82, 1.385])
        at = np.array([-.16, 0., 1.015])
    z = eye - at
    z /= np.linalg.norm(z)
    x = np.cross([0.0, 0.0, 1.0], z)
    x /= np.linalg.norm(x)
    matrix = np.eye(4)
    matrix[:3, :3] = np.stack([x, np.cross(z, x), z], axis=1)
    matrix[:3, 3] = eye
    return matrix


class Filming(TaskEnv):
    """Read-only studio and phone renders. Neither is part of a policy observation."""

    studio = None
    sensor = None
    midpoint = None

    def _control_tick(self, plans, tick):
        super()._control_tick(plans, tick)
        if self.midpoint is None:
            return
        halfway = 2 * tick == self._ticks
        if halfway:
            self._sim.render()
        if (halfway or tick == self._ticks) and self._env.simulation_settings.antialiasing != "Off":
            # Give temporal AA a second sample at the *same* pose to reduce ghosting.
            # Only the last sample is written. The simulation clock does not advance.
            self._sim.render()
        if halfway:
            # Keep this exposure out of the pilot, phone display and policy observations.
            self.midpoint(self, joint_state(self._arms), self._cameras.capture(self._steps))

    @property
    def phone_sensor(self):
        # Reuse the very same lens that feeds the visible phone display.
        return None if self._viewfinder is None else self._viewfinder.sensor

    def _compose(self, scene_seed):
        from pxr import Gf, UsdGeom

        super()._compose(scene_seed)
        self.vantage = observer_pose(self.task_name)
        camera = UsdGeom.Camera.Define(self._stage, "/World/Studio")
        camera.AddTransformOp().Set(Gf.Matrix4d(self.vantage.T.tolist()))
        camera.GetHorizontalApertureAttr().Set(20.0)
        camera.GetVerticalApertureAttr().Set(15.0)
        camera.GetFocalLengthAttr().Set(16.5)
        camera.GetClippingRangeAttr().Set(Gf.Vec2f(0.01, 1e4))

    def _observe(self):
        if self.studio is None:
            import omni.replicator.core as rep

            self.studio = rep.create.render_product("/World/Studio", (640, 480))
            self.sensor = rep.AnnotatorRegistry.get_annotator("rgb")
            self.sensor.attach(self.studio)
            for _ in range(18):
                self._sim.render()
        return super()._observe()

    def close(self):
        if self.studio is not None:
            if self.sensor is not None:
                self.sensor.detach()
                self.sensor = None
            self.studio.destroy()
            self.studio = None
        super().close()


class Stream:
    def __init__(self, path, shape, fps):
        h, w, _ = shape
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-video_size",
            f"{w}x{h}",
            "-framerate",
            str(fps),
            "-i",
            "pipe:0",
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-preset",
            "veryfast",
            "-crf",
            "15",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(path),
        ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, rgb):
        self.proc.stdin.write(rgb.tobytes())

    def close(self):
        self.proc.stdin.close()
        if self.proc.wait() != 0:
            raise RuntimeError("ffmpeg did not complete")


class Recorder:
    def __init__(self, root, mode, env, video_fps):
        self.root, self.mode = root, mode
        self.fps = video_fps if mode == "record" else round(1 / env.dt)
        if self.fps * env.dt == 2 and env._ticks % 2 == 0:
            env.midpoint = self.capture
        elif self.fps * env.dt != 1:
            raise ValueError("Recording requires one or two evenly spaced frames per action")
        self.streams = {}
        self.poses, self.joints = [], []
        self.vantage = None
        self.phone_rgb = None
        self.phone_frames = {}
        self.shots = 0
        if mode != "probe":
            (self.root / "frames").mkdir(exist_ok=True)

    def __call__(self, obs, p):
        self.capture(p.env, obs["state"], obs.get("vision"))

    def capture(self, env, state, vision):
        self.poses.append(env._cameras.poses["cam_head"]() @ np.diag([1.0, -1.0, -1.0, 1.0]))
        self.joints.append(np.concatenate([state[k] for k in ARMS.values()]))
        if self.mode != "record":
            return
        if env.phone_sensor is not None:
            self.phone_rgb = np.asarray(env.phone_sensor.get_data())[:, :, :3]
            if self.phone_rgb.shape != (1200, 900, 3) or not np.any(self.phone_rgb):
                raise RuntimeError("Missing phone image")
            self._write("phone", self.phone_rgb)
            shots = env._task.outcome.metrics.get("shots", 0)
            if shots > self.shots:
                self._phone_still("exposure", len(self.poses) - 1)
                self.shots = shots
        head = vision["cam_head"]["rgb"]
        extra = np.asarray(env.sensor.get_data())[:, :, :3]
        if extra.shape != head.shape or not np.any(extra):
            raise RuntimeError("Missing studio frame")
        self.vantage = env.vantage
        wrists = np.concatenate([vision["cam_" + k + "_wrist"]["rgb"] for k in ("left", "right")], axis=1)
        four = np.concatenate([np.concatenate([head, extra], axis=1), wrists], axis=0)
        self._write("head", head)
        self._write("four", four)

    def _write(self, name, rgb):
        if name not in self.streams:
            self.streams[name] = Stream(self.root / (name + ".mp4"), rgb.shape, self.fps)
        self.streams[name].write(rgb)

    def _phone_still(self, tag, n):
        Image.fromarray(self.phone_rgb).save(self.root / f"phone_{tag}.png")
        self.phone_frames[tag] = n

    def mark(self, p, n):
        if self.mode == "probe":
            return
        if self.phone_rgb is not None:
            tag = p.notes[-1][1]
            if tag in ("initial", "framed"):
                self._phone_still(tag, len(self.poses) - 1)
        obs = p.env.snapshot() if self.mode == "sample" else p.obs
        head = obs["vision"]["cam_head"]["rgb"]
        Image.fromarray(head).save(self.root / "frames" / f"{n:04}.png")
        if self.mode == "sample" and p.env.fixed_camera:
            for side in ("left", "right"):
                wrist = obs["vision"][f"cam_{side}_wrist"]["rgb"]
                Image.fromarray(wrist).save(self.root / "frames" / f"{n:04}_{side}.png")

    def details(self):
        if not self.poses:
            return {}
        poses = np.asarray(self.poses)
        np.savez_compressed(self.root / "trace.npz", world_from_lens_usd=poses, state=np.asarray(self.joints))
        bank = np.rad2deg(np.arctan2(poses[:, 2, 0], poses[:, 2, 1]))
        return dict(
            frames=len(poses),
            fps=self.fps,
            studio_world_from_lens_usd=self.vantage,
            max_abs_roll_deg=float(np.max(np.abs(bank))),
            min_up_z=float(np.min(poses[:, 2, 1])),
            **({"phone_frames": self.phone_frames} if self.phone_frames else {}),
        )

    def close(self):
        for stream in self.streams.values():
            stream.close()
