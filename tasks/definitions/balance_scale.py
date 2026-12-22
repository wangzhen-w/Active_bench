"""Balance a marked weight and a sealed sample by observing the released beam."""

from math import acos, degrees, radians, tan

import numpy as np
from pydantic import Field

from env.seed import sample_choice, sample_uniform
from tasks.core.base_task import LayoutKey, local_frame, select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, pitch_deg, set_slide_start


class ScaleLimits(Limits):
    level_deg: float = Field(gt=0., lt=3.5)
    weight_shift_mm: float = Field(gt=0.)
    weight_gap_mm: float = Field(gt=0.)
    weight_tilt_deg: float = Field(gt=0., lt=90.)
    support_fraction: float = Field(gt=0., le=1.)


class ScaleConfig(InstrumentConfig):
    device = "Scale"
    on_riser = True
    success: ScaleLimits


def layout(seed):
    weight = sample_choice(seed, "balance.weight", (5, 10, 20, 50))
    sample = sample_choice(seed, "balance.sample", (10, 19, 30, 46))
    # Start on the graduated section and between balance points. The
    # overtravel beyond the 100 g mark is only for mechanical clearance.
    start_mm = sample_choice(seed, "balance.poise", (40, 79, 107, 120))
    return weight, sample, start_mm


def placement(seed):
    return sample_uniform(seed, "balance.x", -23, -4), sample_uniform(seed, "balance.y", 4, 15)


class BalanceScale(InstrumentTask):
    Config = ScaleConfig
    links = ("Frame", "Beam", "Poise", "Weight")
    supports = {"Weight": ("Beam",)}

    @staticmethod
    def layout_key(seed):
        weight, sample, poise = layout(seed)
        return LayoutKey(setting=poise, variant=(weight, sample), offsets_mm=(placement(seed),))

    def camera_offsets(self, seed):
        dx, dy = placement(seed)
        # Both shots start at the centre of the placement range. For the
        # second shot vary standoff along the dial normal to clear the wrist.
        x, y = dx+13.5, dy-9.5
        return {"brass weight": (x, y, 0), "poise and needle": (0, y, x*tan(radians(35)))}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.place(*placement(seed))
        self.weight_g, self.sample_g, start = layout(seed)
        select_variant(self.device, "weight", f"{self.weight_g}g")
        select_variant(self.device, "sample", self.sample_g)
        self.seat = local_frame(self.device.GetChild("Beam"), "WeightSeat")[:3, 3]
        set_slide_start(self.device.GetChild("Poise"), start, guide="Guide")

    def _reset(self, simulation):
        super()._reset(simulation)
        self._supported = False

    def play_once(self, p):
        """Bracket saturated readings, then trim using the released beam angle."""
        p.look("brass weight")
        p.look("poise and needle")
        # The visible stamp gives a lower bound on the 93 mm, 100 g rule.
        # The sample is unknown. At either stop only the direction and a
        # lower bound on the error are available from the pointer.
        lo, hi = 37. + .93*self.weight_g, 130.
        # Use the flat distal pad as the beam tips, keeping the palm away from the poise.
        tilt = 48.
        setback = 7.0 * np.array([0., -np.sin(radians(tilt)), np.cos(radians(tilt))])
        for attempt in range(4):
            frame = p.pose("Scale/Frame")
            beam = p.pose("Scale/Beam")
            poise = np.linalg.solve(beam, p.pose("Scale/Poise"))[0, 3]
            angle = pitch_deg(np.linalg.solve(frame, beam))
            if attempt and abs(angle) < .35:
                break
            if abs(angle) > 3.35:
                if angle > 0:
                    hi = min(hi, poise - 14)
                else:
                    lo = max(lo, poise + 14)
                target = (lo + hi) / 2
            else:
                # A 0.32 Nm/rad pivot and 135 gram poise give about 4.5 mm
                # of travel per degree near zero, including restoring gravity.
                target = np.clip(poise - 4.5 * angle, lo, hi)
            centre = frame[:3, 3] + frame[:3, :3] @ ([poise, -3.5, 129.0] + setback)
            # Keep the load on the distal pad, even as the beam approaches a stop.
            lean = -4.25 * np.sign(target - poise)
            p.slide(
                "L", "poise" if not attempt else f"trim {attempt}", centre,
                frame[:3, 0], target - poise, 22, 0, clearance=4.0, tilt=tilt, lean=lean, extra=1.0,
                height=32, duration=max(1.16, abs(target-poise)/32), approach=2.48 if not attempt else 0.44,
            )
            p.hold(1.12, tag=f"read needle {attempt}")
        p.home("L", t=2.28)

    def readout(self, relative, contacts):
        angle = pitch_deg(relative["Beam"])
        slide = np.linalg.solve(relative["Beam"], relative["Poise"])
        limits = self.config.success
        weight = np.linalg.solve(relative["Beam"], relative["Weight"])
        shift = 1000 * (weight[:3, 3] - self.seat)
        offset = float(np.linalg.norm(shift[:2]))
        tilt = degrees(acos(np.clip(weight[2, 2], -1., 1.)))
        seated = (offset <= limits.weight_shift_mm and abs(shift[2]) <= limits.weight_gap_mm
                  and tilt <= limits.weight_tilt_deg)
        # A sleeping weight may stop sending forces. Discard that evidence
        # whenever the weight leaves its seat or the robot touches it.
        contact = contacts["Weight"]
        loaded = contact.support[0, 2] >= limits.support_fraction * .00981 * self.weight_g
        self._supported = bool(seated and contact.released and (self._supported or loaded))
        metrics = dict(beam_deg=angle, poise_mm=float(1000*slide[0, 3]), weight_g=self.weight_g,
                       sample_g=self.sample_g, weight_shift_mm=offset, weight_gap_mm=float(shift[2]),
                       weight_tilt_deg=tilt, weight_supported=self._supported)
        ready = self._supported and abs(angle) <= limits.level_deg
        return contacts["Poise"].touched, ready, metrics
