"""Align the movable eye between the cheeks, then drive the captive pin through."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import local_frame, select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, set_slide_start


class PinLimits(Limits):
    protrusion_mm: float = Field(gt=0., le=6.)
    alignment_mm: float = Field(gt=0., le=2.)


class FixtureConfig(InstrumentConfig):
    device = "Clevis"
    success: PinLimits


def layout(seed):
    offset = sample_choice(seed, "pin.bore", (-9, 0, 9))
    side = sample_choice(seed, "pin.start", (-1, 1))
    # Leave the two 16 mm bores fully disjoint even with an eccentric eye.
    start = side * sample_uniform(seed, "pin.travel", max(18., 17. - side*offset), 29.6)
    return offset, start


class FitClevisPin(InstrumentTask):
    Config = FixtureConfig
    links = ("Frame", "Lug", "Pin")

    def camera_offsets(self, seed):
        dx, dy = sample_xy(seed, "pin.fixture", 15, 36)
        # Approach from the right of the left wrist when the slide is on its near side.
        return {"grip and fixture": (0., np.clip(dy, -15., 0.), 0.), "offset bore": (dx, dy, 0.)}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.place(*sample_xy(seed, "pin.fixture", 15, 36))
        dx, self._start_mm = layout(seed)
        select_variant(self.device, "Bore", dx+9)
        lug = self.device.GetChild("Lug")
        self._bore = local_frame(lug, "Bore")
        self._eye_handle = local_frame(lug, "Handle")
        self._pin_handle = local_frame(self.device.GetChild("Pin"), "Handle")
        set_slide_start(lug, self._start_mm)

    def _reset(self, simulation):
        super()._reset(simulation)
        self._slid = self._pressed = False

    def play_once(self, p):
        """Sight along the pin while centring the eccentric lug, then seat the pin."""
        p.look("grip and fixture")
        # Both handles stand upright, clear of the line through the bushings.
        axes = p.pose("Clevis/Frame")[:3, :3]
        # Keep the left wrist outside the camera housing as the head descends.
        rot = p.rotation("y", -32) @ p.vertical(0)
        grip = p.fixture("Clevis/Lug", self._eye_handle)[:3, 3]
        clear = np.array([0., 0., 35.])
        p.move("L", grip + clear, rot=rot, gap=42, t=2.48, tag="lug approach")
        p.move("L", grip, rot=rot, linear=True, t=0.72, tag="lug align")
        p.grip("L", 24, tag="grasp lug")
        p.look("offset bore")

        # Both bores are fully separated at reset. First centre
        # the visible slide on the fixture so even the most eccentric bore
        # comes into view. This move does not depend on the hidden offset.
        centre = p.pose("Clevis/Pin")[:3, 3] - p.pose("Clevis/Lug")[:3, 3]
        grip += (axes[:, 0] @ centre) * axes[:, 0]
        p.move("L", grip, rot=rot, linear=True, t=1.04, wait=0.56, tag="inspect lug")

        # Measure the bore itself and trim the residual before letting go.
        for tag, duration in (("slide lug", 0.72), ("centre bore", 0.40)):
            lug = p.pose("Clevis/Lug")
            bore = lug[:3, 3] + lug[:3, :3] @ (1000 * self._bore[:3, 3])
            error = axes[:, 0] @ (p.pose("Clevis/Pin")[:3, 3] - bore)
            grip += error * axes[:, 0]
            p.move("L", grip, rot=rot, linear=True, t=duration, wait=0.24, tag=tag)
        p.grip("L", 42, tag="release lug")
        p.move("L", grip + clear, rot=rot, linear=True, t=0.72, tag="lug clear")
        p.hold(0.60, "sight through")
        p.look("follow pin")
        p.home("L", t=2.52)

        pin = p.fixture("Clevis/Pin", self._pin_handle)[:3, 3]
        rot = p.rotation("y", -34) @ p.vertical(0)
        p.move("R", pin + clear, rot=rot, gap=41, t=2.56, tag="pin approach")
        p.move("R", pin, rot=rot, linear=True, t=0.76, tag="pin align")
        p.grip("R", 23.5, tag="grasp pin")
        seat = pin + 51.5 * axes[:, 1]
        p.move("R", seat, rot=rot, linear=True, t=1.68, tag="pin push")
        p.grip("R", 41, t=0.48, wait=0.16, tag="pin release")
        p.move("R", seat + clear, rot=rot, linear=True, t=0.76, tag="pin clear")
        p.home("R", t=2.52)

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
