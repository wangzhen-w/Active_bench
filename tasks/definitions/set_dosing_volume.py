"""Set an empty kitchen measure by reading the pointer against a recessed scale."""

from math import pi

from pydantic import Field

from env.seed import sample_choice
from tasks.core.base_task import local_frame, select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, set_slide_start


class VolumeLimits(Limits):
    tolerance_ml: float = Field(gt=0, lt=5)


class MeasureConfig(InstrumentConfig):
    device = "Measure"
    on_riser = True
    success: VolumeLimits


def layout(seed):
    datum = sample_choice(seed, "measure.zero", (0, 13, 26))
    start = sample_choice(seed, "measure.start", (38, 104))
    return datum, start


def capacity_ml(thumb_x_mm, end_x_mm):
    # The head is 113 mm behind the index. One mL occupies 1000 cubic mm.
    depth = thumb_x_mm - 113. - end_x_mm
    return float(depth * pi * 17**2 / 1000.)


class SetDosingVolume(InstrumentTask):
    Config = MeasureConfig
    links = ("Frame", "Plunger")

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.datum, start = layout(seed)
        frame = self.device.GetChild("Frame")
        select_variant(frame, "Zero", self.datum)
        self._end_x_mm = 1000 * local_frame(frame, "Datum")[0, 3]
        set_slide_start(self.device.GetChild("Plunger"), start)

    def play_once(self, p):
        """Use the recessed zero mark to compute the plunger travel for 50 mL."""
        p.look("millilitre scale")
        # With the pointer 10 mm behind the ticks, even a parallel view
        # should move sideways to put the selected graduation on axis.
        if self.datum != 13:
            p.look("left graduation" if self.datum < 13 else "right graduation")
        # The contact end of the piston sits
        # 113 mm behind the thumb piece on a nominal 34 mm bore.
        frame = p.pose("Measure/Frame")
        axis = frame[:3, 0]
        x, y, z = p.pose("Measure/Plunger")[:3, 3]
        target = self._end_x_mm + 113 + 50000 / (pi * 17**2)
        travel = target - axis @ ([x, y, z] - frame[:3, 3])
        p.slide(
            "L", "plunger", (x, y, z + 32), axis, travel, 22, 0, tilt=57, height=28, extra=1.5, duration=1.32
        )
        p.home("L", t=2.28)

    def readout(self, relative, contacts):
        volume = capacity_ml(1000*relative["Plunger"][0, 3], self._end_x_mm)
        error = volume - 50.
        return (contacts["Plunger"].touched, abs(error) <= self.config.success.tolerance_ml,
                dict(capacity_ml=volume, error_ml=error))
