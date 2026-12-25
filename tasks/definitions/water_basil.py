"""Read the buried ends of pre-existing plant markers, then water only dry soil."""

from contextlib import contextmanager

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_xy
from env.simulation.liquid import fill_cup, particle_positions, particle_simulation
from tasks.core.base_task import (
    BaseTask,
    Config,
    Outcome,
    StableRelease,
    body_pose,
    report_contacts,
    select_variant,
)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange

SIDES = ("Left", "Right")


def layout(seed):
    return sample_choice(seed, "basil.dry", (*SIDES, "Neither"))


class WaterLimits(Config):
    expose_mm: PositiveFloat
    marker_error_mm: PositiveFloat
    planter_motion_mm: PositiveFloat
    contact_n: PositiveFloat
    water_min: float = Field(gt=0.5, le=1.0)
    spill_max: float = Field(ge=0.0, lt=0.5)
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class WaterConfig(WorkstationConfig):
    assets = {
        "PlantLeft": "basil_planter/sweet",
        "PlantRight": "basil_planter/genovese",
        "StakeLeft": "basil_stake",
        "StakeRight": "basil_stake",
        "Cup": "celadon_cup",
    }
    success: WaterLimits


def inside(points, frame, radius, lower, upper):
    """Test world-space positions (m) in a moving vessel's local frame (mm)."""
    local = (points - frame[:3, 3]) @ frame[:3, :3] * 1000.0
    return (
        (np.square(local[:, :2]).sum(axis=1) < radius**2) & (local[:, 2] > lower) & (local[:, 2] <= upper)
    )


def water_result(dry, checks, fractions, wet_hits, stayed, limits):
    """A wet pot cannot be 'unwatered' by removing the water afterwards."""
    if dry == "Neither":
        return all(checks.values()) and stayed >= 1.0 - limits.spill_max and not wet_hits
    return (
        checks[dry]
        and not wet_hits
        and fractions[dry] >= limits.water_min
        and fractions[dry] + fractions["Cup"] >= 1.0 - limits.spill_max
    )


def damp_wood(rgb):
    """Compare newly exposed wood to the unburied shaft in a calibrated wrist grasp."""
    if rgb.shape != (480, 640, 3) or rgb.dtype != np.uint8:
        raise ValueError("Expected the native wrist RGB image")
    bare = np.median(rgb[395:413, 308:332, 1])
    stained = np.median(rgb[430:437, 308:332, 1])
    if bare < 16:
        raise RuntimeError("Insufficient light on the wooden marker")
    return stained < 0.46 * bare


class WaterBasil(BaseTask):
    Config = WaterConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self._dry = layout(seed)
        specs = self.config.objects
        for side in SIDES:
            dx, dy = sample_xy(seed, "basil." + side, 7, 11)
            for name in ("Plant" + side, "Stake" + side):
                arrange(self.objects[name], specs[name], dx_mm=dx, dy_mm=dy)
            select_variant(self.objects["Stake" + side], "moisture", "dry" if side == self._dry else "damp")
        dx, dy = sample_xy(seed, "basil.cup", 9, 8)
        arrange(self.objects["Cup"], specs["Cup"], dx_mm=dx, dy_mm=dy)
        self._origin = np.array(specs["Cup"].position) + np.array([dx, dy, 0.0]) * 0.001
        for prim in self.objects.values():
            report_contacts(prim)

    @contextmanager
    def simulation_options(self, stage):
        with particle_simulation():
            self._water = fill_cup(stage, self._origin)
            yield

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._bodies = {name: bodies["/World/" + name] for name in self.objects}
        self._starts = {name: body_pose(body) for name, body in self._bodies.items()}
        self._contacts = {
            name: Contacts(simulation, "/World/" + name, "/World/Table/tabletop") for name in self.objects
        }
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._checks = dict.fromkeys(SIDES, False)
        self._wet_hits = 0
        points = particle_positions(self._water)
        self._stayed = inside(points, self._starts["Cup"], 25.5, 4.0, 56.5)
        if not self._stayed.size or not self._stayed.all():
            raise RuntimeError("Water must start inside the cup")

    def _evaluate(self):
        limits = self.config.success
        poses = {name: body_pose(body) for name, body in self._bodies.items()}
        contacts = {name: sensor.read(limits.contact_n) for name, sensor in self._contacts.items()}
        released = all(s.released for s in contacts.values())
        cup = poses["Cup"]
        placed = abs(cup[2, 3] - self._starts["Cup"][2, 3]) < 0.002 and cup[2, 2] > 0.995
        points = particle_positions(self._water)
        if points.shape != (self._stayed.size, 3) or not np.isfinite(points).all():
            raise RuntimeError("Invalid particle readback")
        in_cup = inside(points, cup, 25.5, 4.0, 56.5)
        self._stayed &= in_cup
        # A marker uncovered only after the pour no longer describes the original conditions.
        before_pour = self._stayed.mean() >= 1.0 - limits.spill_max
        fractions = {"Cup": float(in_cup.mean())}
        wet = 0
        for i, side in enumerate(SIDES):
            pot = poses["Plant" + side]
            marker = poses["Stake" + side]
            # The tip rests at the bottom of the hole, 30 mm above the saucer base.
            tip = (marker[:3, 3] - pot[:3, 3] - 0.057 * marker[:3, 2]) @ pot[:3, :3] * 1000.0
            if before_pour and tip[2] > 30.0 + limits.expose_mm and contacts["Stake" + side].pinched:
                self._checks[side] = True
            distance = np.linalg.norm(pot[:3, 3] - self._starts["Plant" + side][:3, 3])
            placed &= pot[2, 2] > 0.995 and distance < 0.001 * limits.planter_motion_mm
            placed &= (
                marker[2, 2] > 0.99
                and np.linalg.norm(tip - [-32.0, 24.0 - 48.0 * i, 30.0]) < limits.marker_error_mm
            )
            received = inside(points, pot, 60.2, 29.0, 86.0) & ~in_cup
            fractions[side] = float(received.mean())
            if self._dry != side:
                wet += int(received.sum())
        self._wet_hits = max(wet, self._wet_hits)
        correct = water_result(
            self._dry, self._checks, fractions, self._wet_hits, self._stayed.mean(), limits
        )
        rest = self._rest.update(
            placed=released and placed and correct, contact=contacts["Cup"].support[0, 2] > 0.1
        )
        metrics = {
            **{"fraction_" + k.lower(): v for k, v in fractions.items()},
            **{"checked_" + k.lower(): v for k, v in self._checks.items()},
            "wet_pot_particles": self._wet_hits,
            "returned": bool(placed),
            "released": released,
            "stable_s": rest,
        }
        return Outcome(bool(rest >= limits.stable_s), metrics)

    def play_once(self, p):
        """The first dry reading ends the search. A second wet reading rules out any pour."""
        p.look("inspect pots")
        for side in SIDES:
            if not self.inspect_marker(p, side):
                self.water(p, side)
                return
        p.hold(0.6, "leave both")

    @staticmethod
    def inspect_marker(p, side):
        arm = side[0]
        x, y = p.pose("Stake" + side)[:2, 3]
        rot = p.rotation("y", -64.0) @ p.vertical(0)

        def reach(z, t, *, first=False, wait=0.04, tag=""):
            p.move(
                arm,
                [x, y, z],
                rot=rot,
                linear=not first,
                gap=32.0 if first else None,
                t=t,
                wait=wait,
                tag=tag,
            )

        reach(177.0, 1.32, first=True)
        reach(129.0, 0.48)
        p.grip(arm, 14.65, t=0.28)
        reach(173.0, 0.56, wait=0.4, tag="read " + side)
        if not 15.05 < np.abs(p.fingers(arm)).sum() < 16.85:
            raise RuntimeError("Missed the " + side + " marker")
        wet = damp_wood(p.rgb("cam_" + side.lower() + "_wrist"))
        p.hold(0.5, ("moist " if wet else "dry ") + side)
        reach(131.0, 0.6, wait=0.12)
        p.grip(arm, 32.0, t=0.28, wait=0.04)
        reach(180.0, 0.44)
        p.home(arm, t=1.36)
        return wet

    @staticmethod
    def water(p, side):
        arm = side[0]
        sign = 1.0 if arm == "L" else -1.0
        x, y = p.pose("Cup")[:2, 3]
        a, b = p.pose("Plant" + side)[:2, 3]
        aim = [a - 17.0, b - sign * 48.0, 215.0]
        level = p.rotation("y", -60.0) @ p.vertical(0)
        high = [x - 34.0, y, 70.0]
        p.move(arm, high, rot=level, gap=74.0, t=1.48)

        def carry(xyz, t, *, tilt=0.0, wait=0.04, tag=""):
            p.move(
                arm, xyz, linear=True, rot=p.rotation("x", -sign * tilt) @ level, t=t, wait=wait, tag=tag
            )

        carry([x, y, 30.0], 0.64)
        p.grip(arm, 53.5, t=0.28, wait=0.2)
        if not 54.5 < np.abs(p.fingers(arm)).sum() < 58.0:
            raise RuntimeError("Missed the water cup")
        carry([x, y, 165.0], 0.96)
        carry(aim, 0.88, wait=0.24, tag="aim")
        carry(aim, 1.44, tilt=101.0, wait=0.56, tag="drained")
        carry(aim, 1.0, wait=0.16)
        carry([x, y, 152.0], 0.96)
        carry([x, y, 34.0], 0.92, wait=0.16)
        p.grip(arm, 74.0, t=0.32, wait=0.04)
        carry(high, 0.6)
        p.home(arm, t=1.36, wait=0.44, tag="cup down")
