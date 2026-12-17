"""Align the movable eye between the cheeks, then drive the captive pin through."""

from pydantic import Field

from env.seed import sample_choice
from tasks.base import local_frame, select_variant
from tasks.instruments import InstrumentConfig, InstrumentTask, Limits, set_slide_start


class PinLimits(Limits):
    protrusion_mm: float = Field(gt=0., le=6.)
    alignment_mm: float = Field(gt=0., le=2.)


class FixtureConfig(InstrumentConfig):
    device = "Clevis"
    success: PinLimits


def layout(seed):
    return sample_choice(seed, "pin.bore", (-9, 0, 9)), sample_choice(seed, "pin.start", (-15, 15))


class Task(InstrumentTask):
    Config = FixtureConfig
    links = ("Frame", "Lug", "Pin")

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        dx, self._start_mm = layout(seed)
        select_variant(self.device, "Bore", dx+9)
        lug = self.device.GetChild("Lug")
        self._bore = local_frame(lug, "Bore")
        set_slide_start(lug, self._start_mm)

    def reset(self, simulation):
        super().reset(simulation)
        self._slid = self._pressed = False

    def readout(self, relative, contacts):
        limits = self.config.success
        slide, pin = relative["Lug"], relative["Pin"]
        error = 1000 * ((slide @ self._bore)[0, 3] - pin[0, 3])
        protrusion = 1000*pin[1, 3] - 30.
        if contacts["Lug"].touched and abs(1000*slide[0, 3]-self._start_mm) > 3:
            self._slid = True
        if contacts["Pin"].touched and protrusion >= -30.:
            self._pressed = True
        seated = abs(error) <= limits.alignment_mm and protrusion >= limits.protrusion_mm
        return self._slid and self._pressed, seated, dict(
            offset_mm=float(error), protrusion_mm=float(protrusion), slid=self._slid, pressed=self._pressed)
