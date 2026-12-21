"""Adjust a poise until the beam balances under the unknown sealed load."""

from math import radians, tan

import numpy as np
from pydantic import Field

from env.seed import sample_choice, sample_uniform
from tasks.core.base_task import select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, pitch_deg, set_slide_start


class ScaleLimits(Limits):
    level_deg: float = Field(gt=0., lt=3.5)


class ScaleConfig(InstrumentConfig):
    device = "Scale"
    on_riser = True
    success: ScaleLimits


def layout(seed):
    charge = sample_choice(seed, "balance.charge", (18, 31, 44, 57, 70, 83, 96))
    # Start on the graduated section and between balance points. The
    # overtravel beyond the 100 g mark is only for mechanical clearance.
    start_mm = sample_choice(seed, "balance.poise", (40, 72, 109, 120))
    return charge, start_mm


def placement(seed):
    return sample_uniform(seed, "balance.x", -23, -4), sample_uniform(seed, "balance.y", 4, 19)


class BalanceScale(InstrumentTask):
    Config = ScaleConfig
    links = ("Frame", "Beam", "Poise")

    def camera_offsets(self, seed):
        dx, dy = placement(seed)
        # Keep the optical axis on zero. Vary standoff along the 35 degree
        # normal to stay clear of the camera arm's wrist limit.
        return {"poise and needle": (-2.5, dy, (dx+2.5)*tan(radians(35)))}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.place(*placement(seed))
        self.charge_g, start = layout(seed)
        select_variant(self.device, "charge", self.charge_g)
        set_slide_start(self.device.GetChild("Poise"), start, guide="Guide")

    def play_once(self, p):
        """Bracket saturated readings, then trim using the released beam angle."""
        p.look("poise and needle")
        # The labelled 0 and 100 gram marks span the useful travel. At either
        # stop the needle still gives a direction and a lower bound on error.
        lo, hi = 37., 130.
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
        metrics = dict(beam_deg=angle, poise_mm=float(1000*slide[0, 3]), charge_g=self.charge_g)
        return contacts["Poise"].touched, abs(angle) <= self.config.success.level_deg, metrics
