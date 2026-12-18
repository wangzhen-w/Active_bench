"""Adjust a poise until the beam balances under the unknown sealed load."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice
from tasks.core.base_task import select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, pitch_deg, set_slide_start


class ScaleLimits(Limits):
    level_deg: float = Field(gt=0., lt=3.5)


class ScaleConfig(InstrumentConfig):
    device = "Scale"
    on_riser = True
    success: ScaleLimits


def layout(seed):
    charge = sample_choice(seed, "balance.charge", (18, 57, 96))
    start_mm = sample_choice(seed, "balance.poise", (28, 104))
    return charge, start_mm


class BalanceScale(InstrumentTask):
    Config = ScaleConfig
    links = ("Frame", "Beam", "Poise")

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.charge_g, start = layout(seed)
        select_variant(self.device, "charge", self.charge_g)
        set_slide_start(self.device.GetChild("Poise"), start, guide="Guide")

    def play_once(self, p):
        """Try the middle graduation, then trim the poise using the settled needle."""
        p.look("poise and needle")
        # The needle saturates at +/-3.5 degrees. First try the middle graduation,
        # then use the sign of the settled beam to choose the next move. There
        # is no need to ask the simulator how much the sealed sample weighs.
        target = 65.0
        for attempt in range(5):
            frame = p.pose("Scale/Frame")
            beam = p.pose("Scale/Beam")
            poise = np.linalg.solve(beam, p.pose("Scale/Poise"))[0, 3]
            centre = frame[:3, 3] + frame[:3, :3] @ [poise, -3.5, 129.0]
            p.slide(
                "L", "poise" if not attempt else f"trim {attempt}", centre,
                frame[:3, 0], target - poise, 22, 0, clearance=4.0, tilt=48, extra=1.0,
                height=32, duration=1.64 if not attempt else 1.16, approach=2.48 if not attempt else 0.44,
            )
            p.hold(1.12, tag=f"read needle {attempt}")
            beam = p.pose("Scale/Beam")
            angle = pitch_deg(np.linalg.solve(p.pose("Scale/Frame"), beam))
            if abs(angle) < 0.48:
                break
            # A full deflection calls for a coarse traverse. Near the mark use
            # the scale's local sensitivity of about 2 mm of poise travel per degree.
            position = np.linalg.solve(beam, p.pose("Scale/Poise"))[0, 3]
            step = np.sign(angle) * 26.5 if abs(angle) > 3.35 else angle * 2.0
            target = np.clip(position - step, 27, 104)
        p.home("L", t=2.28)

    def readout(self, relative, contacts):
        angle = pitch_deg(relative["Beam"])
        slide = np.linalg.solve(relative["Beam"], relative["Poise"])
        metrics = dict(beam_deg=angle, poise_mm=float(1000*slide[0, 3]), charge_g=self.charge_g)
        return contacts["Poise"].touched, abs(angle) <= self.config.success.level_deg, metrics
