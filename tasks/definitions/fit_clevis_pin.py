"""Align the movable eye between the cheeks, then drive the captive pin through."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice
from tasks.core.base_task import local_frame, select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, set_slide_start


class PinLimits(Limits):
    protrusion_mm: float = Field(gt=0., le=6.)
    alignment_mm: float = Field(gt=0., le=2.)


class FixtureConfig(InstrumentConfig):
    device = "Clevis"
    success: PinLimits


def layout(seed):
    return sample_choice(seed, "pin.bore", (-9, 0, 9)), sample_choice(seed, "pin.start", (-15, 15))


class FitClevisPin(InstrumentTask):
    Config = FixtureConfig
    links = ("Frame", "Lug", "Pin")

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        dx, self._start_mm = layout(seed)
        select_variant(self.device, "Bore", dx+9)
        lug = self.device.GetChild("Lug")
        self._bore = local_frame(lug, "Bore")
        set_slide_start(lug, self._start_mm)

    def _reset(self, simulation):
        super()._reset(simulation)
        self._slid = self._pressed = False

    def play_once(self, p):
        """Sight along the pin while centring the eccentric lug, then seat the pin."""
        p.look("offset bore")
        # The camera looks down the bore from the left. Keep that shoulder
        # parked and grasp the rubber faces of the lug with the right hand.
        axes = p.pose("Clevis/Frame")[:3, :3]
        angle = np.rad2deg(np.arctan2(axes[1, 0], axes[0, 0]))
        rot = axes @ p.rotation("y", -22) @ p.vertical(0)
        grip = p.pose("Clevis/Lug")[:3, 3] + axes @ [-2.0, 0.0, 47.0]
        p.move("R", grip + (0, 0, 37), angle, rot=rot, gap=38, t=2.48, tag="lug approach")
        p.move("R", grip, angle, rot=rot, linear=True, t=0.72, tag="lug align")
        p.grip("R", 21, tag="grasp lug")

        # The two openings can be completely disjoint at reset. First centre
        # the visible slide on the fixture so even the most eccentric bore
        # comes into view. This move does not depend on the hidden offset.
        centre = p.pose("Clevis/Pin")[:3, 3] - p.pose("Clevis/Lug")[:3, 3]
        grip += (axes[:, 0] @ centre) * axes[:, 0]
        p.move("R", grip, angle, rot=rot, linear=True, t=1.04, wait=0.56, tag="inspect lug")

        # Measure the bore itself and trim the residual before letting go.
        for tag, duration in (("slide lug", 0.72), ("centre bore", 0.40)):
            lug = p.pose("Clevis/Lug")
            bore = lug[:3, 3] + lug[:3, :3] @ (1000 * self._bore[:3, 3])
            error = axes[:, 0] @ (p.pose("Clevis/Pin")[:3, 3] - bore)
            grip += error * axes[:, 0]
            p.move("R", grip, angle, rot=rot, linear=True, t=duration, wait=0.24, tag=tag)
        p.grip("R", 38, tag="release lug")
        p.move("R", grip + (0, 0, 36), angle, rot=rot, linear=True, t=0.72, tag="lug clear")
        p.hold(0.60, "sight through")
        pin = p.pose("Clevis/Pin")[:3, 3] + axes @ [0.0, -93.0, 21.5]
        p.slide("R", "pin", pin, axes[:, 1], 50.5, 24, angle, clearance=2.0, tilt=-12, extra=2.0, height=32,
                duration=1.84, approach=1.40)
        p.home("R", t=2.36)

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
