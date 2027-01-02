"""Shared task configuration, object placement and evaluation contract."""

from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Hashable
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from env.paths import ASSETS
from env.seed import sample_choice
from tasks.categories import CueKind


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


Name = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_]*$")]
Asset = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_]*(/[A-Za-z0-9_]+)?$")]
Instance = Annotated[str, Field(pattern=r"^[A-Za-z0-9_]+$")]


def asset_entry(asset: str) -> Path:
    return ASSETS / "object" / asset / "object.usda"


class ObjectConfig(Config):
    asset: Asset
    instances: tuple[Instance, ...] = ()
    position: tuple[float, float, float]
    yaw: float = 0.0

    @model_validator(mode="after")
    def distinct_instances(self):
        if self.instances and ("/" in self.asset or len(set(self.instances)) != len(self.instances)):
            raise ValueError("Use distinct instances under a single asset family")
        return self

    @property
    def asset_ids(self) -> tuple[str, ...]:
        return tuple(f"{self.asset}/{item}" for item in self.instances) or (self.asset,)

    def resolve(self, name: str, seed: int):
        """Select a concrete model on a stream independent of placement and hidden choices."""
        if not self.instances:
            return self
        asset = sample_choice(seed, f"{name}.instance", self.asset_ids)
        return self.model_copy(update={"asset": asset, "instances": ()})

    @property
    def entry(self) -> Path:
        if self.instances:
            raise ValueError(f"Select an instance of {self.asset} before placing it")
        return asset_entry(self.asset)


class Cue(Config):
    kind: CueKind
    description: str = Field(min_length=1)
    # A glossy surface can depend on a specific family of real luminaires.
    lamps: list[Name] | None = Field(default=None, min_length=1)
    # Optional diagnostics for cues with meaningful mesh-level visibility.
    paths: list[Annotated[str, Field(pattern=r"^/World/[^/]+/.+")]] = Field(default_factory=list)
    min_pixels: int | None = Field(default=None, strict=True, gt=0)
    require_all: bool = False

    @model_validator(mode="after")
    def diagnostic_settings(self):
        if bool(self.paths) != (self.min_pixels is not None):
            raise ValueError("Specify both paths and min_pixels for visibility diagnostics")
        if self.require_all and len(set(self.paths)) < 2:
            raise ValueError("require_all needs at least two distinct paths")
        if len(set(self.paths)) != len(self.paths):
            raise ValueError("Duplicate cue paths")
        return self


class TaskConfig(Config):
    instruction: str = Field(min_length=1, max_length=1024)
    max_steps: int = Field(strict=True, gt=0)
    objects: dict[Name, ObjectConfig] = Field(min_length=1)
    cue: Cue
    room: Name | None = None
    table: Name | None = None
    finish: Name | None = None

    @property
    def scene_limits(self):
        """Resolve the required room, support and lighting before placing any objects."""
        limits = {}
        if self.room:
            limits["room"] = [self.room]
        if self.table:
            limits["table"] = [self.table]
        if self.finish:
            limits["finish"] = [self.finish]
        if self.cue.lamps:
            limits["lamps"] = self.cue.lamps
        return limits


def place_object(stage, name: str, spec: ObjectConfig):
    from pxr import Gf, Sdf, UsdGeom

    path = f"/World/{name}"
    if stage.GetPrimAtPath(path):
        raise ValueError(f"Object path already occupied: {path}")
    prim = UsdGeom.Xform.Define(stage, path).GetPrim()
    prim.GetReferences().SetReferences([Sdf.Reference(str(spec.entry.resolve(strict=True)))])
    transform = UsdGeom.XformCommonAPI(prim)
    transform.SetTranslate(Gf.Vec3d(*spec.position))
    if spec.yaw:
        transform.SetRotate(Gf.Vec3f(0, 0, spec.yaw))
    return prim


def select_variant(prim, key, value):
    variants = prim.GetVariantSet(key)
    if str(value) not in variants.GetVariantNames():
        raise ValueError(f"Unknown {key} variant {value} on {prim.GetPath()}")
    variants.SetVariantSelection(str(value))


def local_frame(prim, name):
    from pxr import UsdGeom

    frame = UsdGeom.Xformable(prim.GetChild(name))
    if not frame:
        raise ValueError(f"Missing frame {prim.GetPath()}/{name}")
    return np.asarray(frame.GetLocalTransformation()).T


def body_pose(body):
    from env.motion.planning.robot_model import pose_matrix

    pose = body.data.root_link_pose_w[0].detach().cpu().numpy()
    return pose_matrix(pose[:3], pose[3:])


def report_contacts(prim):
    from pxr import Sdf

    prim.AddAppliedSchema("PhysxContactReportAPI")
    prim.CreateAttribute("physxContactReport:threshold", Sdf.ValueTypeNames.Float, custom=False).Set(0.)


class StableRelease:
    """Time uninterrupted rest after the task detects a supported release."""

    def __init__(self, simulation, limits, *bodies, speed_window_s=0.):
        self._sim, self._limits, self._bodies = simulation, limits, bodies
        self._last = simulation.physics_steps
        self._since = None
        self.supported = False
        self._speeds = deque(maxlen=max(1, round(speed_window_s/simulation.settings.dt)))

    def _still(self):
        limits = self._limits
        if self._speeds.maxlen == 1:
            return all(
                body.data.root_lin_vel_w[0].norm() < .001 * limits.linear_mm_s
                and body.data.root_ang_vel_w[0].norm() < limits.angular_rad_s
                for body in self._bodies)
        # Average speed magnitudes so a rocking body cannot cancel its own motion.
        peak = max(max(float(body.data.root_lin_vel_w[0].norm())*1000/limits.linear_mm_s,
                       float(body.data.root_ang_vel_w[0].norm())/limits.angular_rad_s)
                   for body in self._bodies)
        self._speeds.append(peak)
        return sum(self._speeds) < len(self._speeds)

    def update(self, *, placed: bool, contact: bool) -> float:
        sim = self._sim
        # Sleeping bodies stop reporting forces. Remember support only while still placed.
        self.supported = bool(placed and (self.supported or contact))
        continuous = 0 <= sim.physics_steps - self._last <= sim.settings.decimation
        self._last = sim.physics_steps
        if not continuous or not self.supported:
            self._speeds.clear()
        if not self.supported or not self._still():
            self._since = None
            return 0.
        if not continuous or self._since is None:
            self._since = sim.physics_steps
        return (sim.physics_steps - self._since) * sim.settings.dt


@dataclass(frozen=True)
class Outcome:
    success: bool
    metrics: dict[str, float | bool | str]
    failure: str | None = None


@dataclass(frozen=True)
class LayoutKey:
    """Initial control setting, task variant and offsets of independently placed parts."""
    setting: Hashable
    variant: Hashable = None
    offsets_mm: tuple[tuple[float, ...], ...] = ()


class BaseTask(ABC):
    Config = TaskConfig
    viewfinder = None
    # Only mechanisms with a finite number of initial settings need a count.
    layout_count: int | None = None

    def __init__(self, config: TaskConfig):
        self.config = config
        self.instruction = config.instruction
        self.outcome = Outcome(False, {})

    @staticmethod
    def layout_key(seed: int) -> LayoutKey:
        """Override for discrete mechanisms and tightly constrained placement ranges."""
        return LayoutKey(setting=seed)

    def instruction_for(self, seed: int) -> str:
        """Resolve the public goal independently of privileged scene measurements."""
        return self.config.instruction

    def setup(self, stage, *, seed: int):
        """Place objects on a fresh stage before physics starts."""
        self.seed = seed
        self.instruction = self.instruction_for(seed)
        self.objects = {name: place_object(stage, name, spec.resolve(name, seed))
                        for name, spec in self.config.objects.items()}

    def simulation_options(self, stage):
        """Scope optional Kit features to the lifetime of one physics scene."""
        return nullcontext()

    def settle(self, simulation, steps: int):
        """Let the scene settle under its physical loads before scoring begins."""
        for _ in range(steps):
            simulation.step()

    def reset(self, simulation):
        """Start a fresh episode with no credit from the previous layout."""
        self.outcome = Outcome(False, {})
        self._reset(simulation)

    @abstractmethod
    def _reset(self, simulation):
        """Bind bodies and contacts, then clear the task's history."""

    @abstractmethod
    def play_once(self, p):
        """Run one privileged demonstration with the pilot supplied after reset."""

    def before_step(self):
        """Advance device controls or environmental effects before the next physics tick."""

    def evaluate(self) -> Outcome:
        """Advance task history once per control tick, including between camera frames."""
        self.outcome = self._evaluate()
        return self.outcome

    @abstractmethod
    def _evaluate(self) -> Outcome:
        """Measure the current physical result and any irreversible failure."""

    def check_success(self) -> bool:
        """Read the latest verdict without advancing contact or stability timers."""
        return self.outcome.failure is None and bool(self.outcome.success)
