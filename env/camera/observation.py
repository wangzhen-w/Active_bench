"""Capture camera signals. Simulator poses and optional segmentation stay with the evaluator."""

import warnings

from gymnasium import spaces
import numpy as np

from .warmup import frame_attempts


def vision_space(cameras, stage):
    channels = {}
    for name, outputs in cameras.outputs.items():
        w, h = cameras.resolution(cameras.get_camera(stage, name))
        fields = {
            "rgb": spaces.Box(0, 255, (h, w, 3), np.uint8),
            "intrinsics": spaces.Box(-np.inf, np.inf, (3, 3), np.float32),
        }
        if "depth" in outputs:
            fields["depth"] = spaces.Box(0., np.inf, (h, w), np.float32)
        channels[name] = spaces.Dict(fields)
    return spaces.Dict(channels)


def _camera_pose(lens, arms):
    from pxr import UsdGeom, UsdPhysics

    # USD cameras look along -Z. Return +X right, +Y down and +Z forward.
    optical = np.diag([1., -1., -1., 1.])
    cache = UsdGeom.XformCache()
    for arm in arms.values():
        robot = arm.model.robot
        if not lens.GetPath().HasPrefix(robot.GetPath()):
            continue
        # A Piper wrist is mounted to link6, whereas its TCP belongs to gripper_base.
        link = lens.GetParent()
        while link != robot and not link.HasAPI(UsdPhysics.RigidBodyAPI):
            link = link.GetParent()
        if not link.HasAPI(UsdPhysics.RigidBodyAPI):
            raise ValueError(f"{lens.GetPath()} must be mounted to a rigid robot link")
        link_from_camera = np.asarray(cache.ComputeRelativeTransform(lens, link)[0]).T @ optical
        name = link.GetName()
        return lambda: arm.link_pose(name) @ link_from_camera
    return lambda: np.asarray(cache.GetLocalToWorldTransform(lens)).T @ optical


def cue_pixels(frame, paths):
    labels = frame["info"]["idToLabels"]
    if not labels or not frame["data"].size:
        raise RuntimeError("Missing instance labels for the visibility measurement")
    ids = [int(key) for key, path in labels.items() if path in paths]
    return int(np.isin(frame["data"], ids).sum())


def record_visibility(stats, frame, cue, step):
    def update(record, pixels):
        record.setdefault("initial_pixels", pixels)
        record["max_pixels"] = max(record.get("max_pixels", 0), pixels)
        record.setdefault("first_seen_step", None)
        if pixels >= cue.min_pixels and record["first_seen_step"] is None:
            record["first_seen_step"] = step

    if not cue.require_all:
        update(stats, cue_pixels(frame, cue.paths))
        return

    # Separate clues may become readable at different viewpoints, many frames apart.
    by_path = stats.setdefault("by_path", {})
    total = 0
    for path in cue.paths:
        pixels = cue_pixels(frame, [path])
        update(by_path.setdefault(path, {}), pixels)
        total += pixels
    stats.setdefault("initial_pixels", total)
    stats["max_pixels"] = max(stats.get("max_pixels", 0), total)
    steps = [entry["first_seen_step"] for entry in by_path.values()]
    stats["first_seen_step"] = None if None in steps else max(steps)


class CameraObservations:
    def __init__(self, env, cue=None):
        self.env, self.cue = env, cue
        self.sensors = {}
        self.poses = {}
        self.annotators = {}
        self.visibility = {}

    def initialize(self, stage, arms):
        if self.cue is not None:
            import omni.replicator.core as rep
            from pxr import UsdGeom

            for path in self.cue.paths:
                if not UsdGeom.Gprim.Get(stage, path):
                    raise ValueError(f"Expected visible geometry at cue path {path}")
        for name in self.env.cameras.models:
            sensor = self.env.create_sensor(name)
            self.sensors[name] = sensor
            sensor.initialize()
            # Read the annotators directly on each decision frame. Skip Kit's timed frame cache.
            sensor.pause()
            lens = self.env.cameras.get_camera(stage, name).GetPrim()
            self.poses[name] = _camera_pose(lens, arms)
            if self.cue is not None:
                mask = rep.AnnotatorRegistry.get_annotator("instance_id_segmentation")
                mask.attach(sensor.get_render_product_path())
                self.annotators[name] = mask

    def _read(self):
        vision, masks, missing = {}, {}, []
        for name, sensor in self.sensors.items():
            image = {
                "rgb": np.asarray(sensor.get_rgb()).copy(),
                "intrinsics": np.array(sensor.get_intrinsics_matrix(device="cpu"), dtype=np.float32),
            }
            if "depth" in self.env.cameras.outputs[name]:
                image["depth"] = np.asarray(sensor.get_depth(), dtype=np.float32).copy()
            vision[name] = image
            # A newly attached render product can still yield None or a zero-length buffer.
            missing.extend(f"{name}.{key}" for key, data in image.items() if not data.ndim or not data.size)
            if self.cue is not None:
                frame = self.annotators[name].get_data()
                if (not frame or not getattr(frame.get("data"), "size", 0)
                        or not (frame.get("info") or {}).get("idToLabels")):
                    missing.append(f"{name}.instances")
                masks[name] = frame
        return vision, masks, missing

    def wait_for_streams(self, render):
        """Wait during reset, before warming up textures and settling the scene."""
        for attempt in frame_attempts(render):
            _, _, missing = self._read()
            if not missing:
                return
            if attempt == 0:
                warnings.warn(f"Waiting for camera data: {', '.join(missing)}", RuntimeWarning, stacklevel=2)
        raise RuntimeError(f"Missing camera data after {attempt} extra renders for {', '.join(missing)}")

    def capture(self, step):
        vision, masks, missing = self._read()
        if missing:
            raise RuntimeError(f"Missing camera data at step {step} for {', '.join(missing)}")
        # Only the frame actually sent to the policy contributes to visibility.
        for name, frame in masks.items():
            record_visibility(self.visibility.setdefault(name, {}), frame, self.cue, step)
        return vision

    def detach(self):
        for name, annotator in self.annotators.items():
            annotator.detach(self.sensors[name].get_render_product_path())
        self.annotators.clear()

    def close(self):
        self.env.cameras.close_sensors(self.sensors.values())
        self.sensors.clear()
        self.poses.clear()
