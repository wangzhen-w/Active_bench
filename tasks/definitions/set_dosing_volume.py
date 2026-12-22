"""Set an empty kitchen measure by reading the pointer against a recessed scale."""

from math import pi, radians, tan

from pydantic import Field

from env.seed import sample_choice, sample_uniform
from tasks.core.base_task import LayoutKey, local_frame, select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, set_slide_start

MM_PER_ML = 1000 / (pi * 17**2)


class VolumeLimits(Limits):
    tolerance_ml: float = Field(gt=0, lt=5)


class MeasureConfig(InstrumentConfig):
    device = "Measure"
    on_riser = True
    success: VolumeLimits


def layout(seed):
    datum = sample_choice(seed, "measure.zero", (0, 13, 26))
    start = sample_choice(seed, "measure.start", (38, 99))
    return datum, start


def target_ml(seed):
    return sample_choice(seed, "measure.target", (40, 50, 60))


def placement(seed):
    return sample_uniform(seed, "measure.x", -6, 15), sample_uniform(seed, "measure.y", -13, -6)


def capacity_ml(thumb_x_mm, end_x_mm):
    # The head is 113 mm behind the index. One mL occupies 1000 cubic mm.
    depth = thumb_x_mm - 113. - end_x_mm
    return float(depth / MM_PER_ML)


class SetDosingVolume(InstrumentTask):
    Config = MeasureConfig
    links = ("Frame", "Plunger")

    @staticmethod
    def layout_key(seed):
        datum, start = layout(seed)
        return LayoutKey(setting=start, variant=(datum, target_ml(seed)), offsets_mm=(placement(seed),))

    def instruction_for(self, seed):
        return self.config.instruction.format(ml=target_ml(seed))

    def camera_offsets(self, seed):
        dx, dy = placement(seed)
        # The original stops sight the 50 mL mark on each insert. Follow the
        # selected tick across the face. Keep the lens in the arm's reachable
        # X plane by moving along the 38 degree normal when depth changes.
        shift = (3, dy - (target_ml(seed)-50)*MM_PER_ML, (dx-3)*tan(radians(38)))
        return {tag: shift for tag in ("millilitre scale", "left graduation", "right graduation")}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.place(*placement(seed))
        self.datum, start = layout(seed)
        self.target_ml = target_ml(seed)
        frame = self.device.GetChild("Frame")
        select_variant(frame, "Zero", self.datum)
        self._end_x_mm = 1000 * local_frame(frame, "Datum")[0, 3]
        set_slide_start(self.device.GetChild("Plunger"), start)

    def play_once(self, p):
        """Read the graduated insert and move the plunger to the requested volume."""
        p.look("millilitre scale")
        # With the pointer 10 mm behind the ticks, even a parallel view
        # should move sideways to put the selected graduation on axis.
        if self.datum != 13:
            p.look("left graduation" if self.datum < 13 else "right graduation")
        # The piston face sits 113 mm behind the thumb piece on a 34 mm bore.
        frame = p.pose("Measure/Frame")
        axis = frame[:3, 0]
        x, y, z = p.pose("Measure/Plunger")[:3, 3]
        target = self._end_x_mm + 113 + self.target_ml * MM_PER_ML
        travel = target - axis @ ([x, y, z] - frame[:3, 3])
        # At the far right a high approach folds the elbow into the
        # camera pedestal. Roll the wrist slightly and shorten the descent.
        tilt, height = (61, 19) if y < -161 else (59.5, 25)
        p.slide(
            "L", "plunger", (x, y, z + 32), axis, travel, 22, 0, tilt=tilt, height=height, extra=1.5, duration=1.32
        )
        p.home("L", t=2.28)

    def readout(self, relative, contacts):
        volume = capacity_ml(1000*relative["Plunger"][0, 3], self._end_x_mm)
        error = volume - self.target_ml
        return (contacts["Plunger"].touched, abs(error) <= self.config.success.tolerance_ml,
                dict(capacity_ml=volume, target_ml=self.target_ml, error_ml=error))
