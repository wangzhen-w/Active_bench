"""Read a variable-range analogue dial and turn its pointer to twenty minutes."""

from pydantic import Field

from env.seed import sample_choice
from tasks.base import select_variant
from tasks.instruments import InstrumentConfig, InstrumentTask, Limits, pitch_deg

TARGET_MIN = 20
SWEEP_DEG = 216


class TimerLimits(Limits):
    error_deg: float = Field(gt=0., lt=3.6)


class TimerConfig(InstrumentConfig):
    device = "Timer"
    success: TimerLimits


def layout(seed):
    range_min = sample_choice(seed, "timer.range", (30, 60, 120))
    start_deg = sample_choice(seed, "timer.start", (-6, 63))
    return range_min, start_deg


class Task(InstrumentTask):
    Config = TimerConfig
    links = ("Frame", "Knob")

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        self.range_min, start = layout(seed)
        select_variant(self.device.GetChild("Frame"), "range", self.range_min)
        UsdGeom.XformCommonAPI(self.device.GetChild("Knob")).SetRotate(Gf.Vec3f(0, start, 0))

    def readout(self, relative, contacts):
        angle = pitch_deg(relative["Knob"])
        reading = self.range_min*(.5 + angle/SWEEP_DEG)
        error = (reading - TARGET_MIN)*SWEEP_DEG / self.range_min
        metrics = dict(range_min=self.range_min, reading_min=reading, angle_deg=angle, error_deg=error)
        return contacts["Knob"].touched, abs(error) <= self.config.success.error_deg, metrics
