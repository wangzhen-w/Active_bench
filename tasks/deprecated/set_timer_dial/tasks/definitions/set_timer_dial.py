"""Read a variable-range analogue dial and turn its pointer to the requested time."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice, sample_uniform
from tasks.core.base_task import LayoutKey, select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, pitch_deg

SWEEP_DEG = 216


class TimerLimits(Limits):
    error_deg: float = Field(gt=0., lt=3.6)


class TimerConfig(InstrumentConfig):
    device = "Timer"
    success: TimerLimits


def layout(seed):
    range_min = sample_choice(seed, "timer.range", (30, 60, 120))
    start_deg = sample_choice(seed, "timer.start", (-18, 18))
    return range_min, start_deg


def target_min(seed):
    # The four major marks on either side of centre are shared by every face.
    span, _ = layout(seed)
    return sample_choice(seed, "timer.target", (1, 2, 4, 5)) * span // 6


def placement(seed):
    # The resting left fingers occupy part of the camera elbow's sweep
    # when inspecting a dial close to the robot and far to its left.
    dx = sample_uniform(seed, "timer.x", -9, 21)
    return dx, sample_uniform(seed, "timer.y", -18, min(20., 1.2*(dx+9)))


class SetTimerDial(InstrumentTask):
    Config = TimerConfig
    links = ("Frame", "Knob")

    @staticmethod
    def layout_key(seed):
        span, start = layout(seed)
        return LayoutKey(setting=start, variant=(span, target_min(seed)), offsets_mm=(placement(seed),))

    def instruction_for(self, seed):
        return self.config.instruction.format(minutes=target_min(seed))

    def camera_offsets(self, seed):
        return {tag: (*placement(seed), 0) for tag in ("read dial", "watch pointer", "check dial")}

    def setup(self, stage, *, seed):
        from pxr import Gf

        super().setup(stage, seed=seed)
        self.place(*placement(seed))
        self.target_min = target_min(seed)
        self.range_min, start = layout(seed)
        select_variant(self.device.GetChild("Frame"), "range", self.range_min)
        # Preserve the fixed spindle tilt and turn about its local Y axis.
        self.device.GetChild("Knob").GetAttribute("xformOp:rotateXYZ").Set(Gf.Vec3f(0, start, 0))

    def play_once(self, p):
        """Read the dial range and turn the pointer about the spindle without shifting the grip."""
        p.look("read dial")
        p.look("watch pointer")
        # The left arm approaches the spindle from the front. Roll the two
        # fingers with the handle about its own spindle, keeping the same centre.
        frame = p.pose("Timer/Frame")[:3, :3]
        pivot = p.pose("Timer/Knob")[:3, 3]
        grip = np.array([[0.0, -1.0, 0.0], [0.0, 0.0, 1.0], [-1.0, 0.0, 0.0]])
        cant = p.rotation("x", -3)
        start = p.pose("Timer/Knob")[:3, :3] @ cant @ grip
        angle = SWEEP_DEG * (self.target_min / self.range_min - 0.5)
        finish = frame @ p.rotation("y", angle) @ cant @ grip
        centre = pivot + frame @ [0.0, -34.5, 0.0]
        p.move("L", centre - 40 * start[:, 2], gap=33.0, rot=start, t=2.48, tag="face dial")
        p.move("L", centre, rot=start, linear=True, t=0.84, tag="align handle")
        p.grip("L", 16.8, tag="grasp handle")
        p.move("L", centre, rot=finish, linear=True, t=1.36, wait=0.28, tag="turn pointer")
        p.grip("L", 41.0, tag="release handle")
        # Open the jaws fully clear of the pads. A steep lift can brush
        # the edge of the handle at the low end of the 120-minute range.
        p.move("L", centre - 35 * frame[:, 1] + (0, 0, 9), rot=finish, linear=True, t=0.88, tag="clear dial")
        p.look("check dial")
        p.home("L", t=2.6)
        p.hold(0.72, "verify dial")

    def readout(self, relative, contacts):
        angle = pitch_deg(relative["Knob"])
        reading = self.range_min*(.5 + angle/SWEEP_DEG)
        error = (reading - self.target_min)*SWEEP_DEG / self.range_min
        metrics = dict(range_min=self.range_min, target_min=self.target_min, reading_min=reading,
                       angle_deg=angle, error_deg=error)
        return contacts["Knob"].touched, abs(error) <= self.config.success.error_deg, metrics
