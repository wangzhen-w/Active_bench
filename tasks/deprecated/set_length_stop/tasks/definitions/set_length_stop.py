"""Calibrate the stop on a side rule and seat a loose length of square tube."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, set_slide_start

TARGET_MM = 100
HALF_SIZE_MM = np.array([32., 12., 12.])


class StopLimits(Limits):
    reading_mm: float = Field(gt=0., lt=10.)
    lift_mm: PositiveFloat
    support_n: PositiveFloat
    face_contact_n: PositiveFloat
    face_gap_mm: PositiveFloat
    height_mm: PositiveFloat


class StopConfig(InstrumentConfig):
    device = "Gauge"
    success: StopLimits


def layout(seed):
    datum_mm = sample_choice(seed, "stop.datum", (80, 100, 120))
    start_mm = sample_choice(seed, "stop.start", (-61, 61))
    return datum_mm, start_mm


def seating(stop_x, stock, limits):
    """Require the complete end face against the stop, accepting either end."""
    x, y, z = 1000*stock[:3, 3]
    rotation = np.abs(stock[:3, :3])
    span = rotation @ HALF_SIZE_MM
    # Both white lines are outside the entire tube. The bed top is at Z=12 mm.
    on_bed = (32 <= y-span[1] and y+span[1] <= 86 and x-span[0] >= -124
              and abs(z-span[2]-12) <= limits.height_mm and abs(span[2]-12) <= limits.height_mm)
    gap = stop_x - x - HALF_SIZE_MM[0]*rotation[0, 0]
    skew = rotation[0, 1:] @ HALF_SIZE_MM[1:]
    flush = gap-skew >= -.25 and gap+skew <= limits.face_gap_mm
    return bool(on_bed), bool(flush), float(gap), float(skew)


class SetLengthStop(InstrumentTask):
    Config = StopConfig
    links = ("Frame", "Stop", "Stock")
    supports = {"Stock": ("Frame", "Stop")}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.datum_mm, start = layout(seed)
        select_variant(self.device.GetChild("Frame"), "datum", self.datum_mm)
        set_slide_start(self.device.GetChild("Stop"), start)

    def _reset(self, simulation):
        super()._reset(simulation)
        self._lifted = self._supported = self._seated = False

    def play_once(self, p):
        """Adjust the stop, lower the tube between the lines and slide it into contact."""
        p.look("stop scale")
        frame = p.pose("Gauge/Frame")
        direction = frame[:3, 0]
        shoe = p.pose("Gauge/Stop")
        cursor = direction @ (shoe[:3, 3] - frame[:3, 3])
        grip = shoe[:3, 3] + shoe[:3, :3] @ [0.0, 4.0, 33.0]
        travel = TARGET_MM - self.datum_mm - cursor
        p.slide("L", "cursor", grip, direction, travel, 24, 0, height=30.0, duration=1.64, extra=0.58)
        p.look("watch stock")

        # Grip toward the free end so the wrist clears the orange shoe.
        offset = 15.0
        x, y, z = p.pose("Gauge/Stock")[:3, 3] - direction * offset
        yaw = np.degrees(np.arctan2(direction[1], direction[0]))
        p.move("L", (x, y, 99), yaw, gap=35, t=1.68, tag="over tube")
        p.move("L", (x, y, z + 4.0), yaw, linear=True, t=1.04, tag="align tube")
        p.grip("L", 19.8, tag="grasp tube")
        p.move("L", (x, y, 128), yaw, linear=True, t=0.96, tag="lift tube")

        # Lower the stock between the white lines, then bring it up to the stop.
        stop = p.pose("Gauge/Stop")
        aligned = stop[:3, 3] + stop[:3, :3] @ [-32.0 - offset, 59.0, 0.0]
        drop = aligned - 2.5 * direction
        z = 28.1
        p.move("L", (x, 143, 128), yaw, linear=True, t=0.8, tag="clear rail")
        p.move("L", (drop[0], 143, 124), yaw, linear=True, t=1.36, tag="cross rail")
        p.move("L", (*drop[:2], 89), yaw, linear=True, t=1.56, tag="over lane")
        p.move("L", (*drop[:2], z), yaw, linear=True, t=0.96, wait=0.20, tag="lower tube")
        seat = aligned + 0.6 * direction
        p.move("L", (*seat[:2], z), yaw, linear=True, t=0.52, wait=0.2, tag="seat tube")
        p.grip("L", 28.0, wait=0.24, tag="release tube")
        p.move("L", (*seat[:2], 107), yaw, linear=True, t=1.04, tag="clear gauge")
        p.home("L", t=2.44)

    def readout(self, relative, contacts):
        limits = self.config.success
        stock, contact = relative["Stock"], contacts["Stock"]
        stop_x = float(1000*relative["Stop"][0, 3])
        reading = self.datum_mm + stop_x
        error = reading - TARGET_MM
        on_bed, flush, gap, skew = seating(stop_x, stock, limits)
        # Stock starts on the table with its centre 12 mm above the feet.
        if contact.pinched and 1000*stock[2, 3] >= 12 + limits.lift_mm:
            self._lifted = True
        bed, jaw = contact.support
        # Sleeping bodies stop reporting forces. Forget each contact as soon
        # as it is no longer geometrically possible.
        self._supported = bool(on_bed and (self._supported or bed[2] >= limits.support_n))
        self._seated = bool(on_bed and flush and (self._seated or np.linalg.norm(jaw) >= limits.face_contact_n))
        ready = abs(error) <= limits.reading_mm and self._lifted and self._supported and self._seated
        metrics = dict(reading_mm=reading, error_mm=error, datum_mm=self.datum_mm, lifted=self._lifted,
                       supported=self._supported, seated=self._seated, face_gap_mm=gap, face_skew_mm=skew)
        return contacts["Stop"].touched, ready, metrics
