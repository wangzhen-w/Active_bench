"""Set an empty kitchen measure by reading the pointer against a recessed scale."""

from math import pi

from pydantic import Field

from env.seed import sample_choice
from tasks.base import local_frame, select_variant
from tasks.instruments import InstrumentConfig, InstrumentTask, Limits, set_slide_start


class VolumeLimits(Limits):
    tolerance_ml: float = Field(gt=0, lt=5)


class MeasureConfig(InstrumentConfig):
    device = "Measure"
    success: VolumeLimits


def layout(seed):
    datum = sample_choice(seed, "measure.zero", (0, 13, 26))
    start = sample_choice(seed, "measure.start", (38, 104))
    return datum, start


def capacity_ml(thumb_x_mm, end_x_mm):
    # The head is 113 mm behind the index. One mL occupies 1000 cubic mm.
    depth = thumb_x_mm - 113. - end_x_mm
    return float(depth * pi * 17**2 / 1000.)


class Task(InstrumentTask):
    Config = MeasureConfig
    links = ("Frame", "Plunger")

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        datum, start = layout(seed)
        frame = self.device.GetChild("Frame")
        select_variant(frame, "Zero", datum)
        self._end_x_mm = 1000 * local_frame(frame, "Datum")[0, 3]
        set_slide_start(self.device.GetChild("Plunger"), start)

    def readout(self, relative, contacts):
        volume = capacity_ml(1000*relative["Plunger"][0, 3], self._end_x_mm)
        error = volume - 50.
        return (contacts["Plunger"].touched, abs(error) <= self.config.success.tolerance_ml,
                dict(capacity_ml=volume, error_ml=error))
