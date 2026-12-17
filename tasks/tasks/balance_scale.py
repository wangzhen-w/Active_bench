"""Adjust a poise until the beam balances under the unknown sealed load."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice
from tasks.base import select_variant
from tasks.instruments import InstrumentConfig, InstrumentTask, Limits, pitch_deg, set_slide_start


class ScaleLimits(Limits):
    level_deg: float = Field(gt=0., lt=3.5)


class ScaleConfig(InstrumentConfig):
    device = "Scale"
    success: ScaleLimits


def layout(seed):
    charge = sample_choice(seed, "balance.charge", (18, 57, 96))
    start_mm = sample_choice(seed, "balance.poise", (28, 104))
    return charge, start_mm


class Task(InstrumentTask):
    Config = ScaleConfig
    links = ("Frame", "Beam", "Poise")

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.charge_g, start = layout(seed)
        select_variant(self.device, "charge", self.charge_g)
        set_slide_start(self.device.GetChild("Poise"), start, guide="Guide")

    def readout(self, relative, contacts):
        angle = pitch_deg(relative["Beam"])
        slide = np.linalg.solve(relative["Beam"], relative["Poise"])
        metrics = dict(beam_deg=angle, poise_mm=float(1000*slide[0, 3]), charge_g=self.charge_g)
        return contacts["Poise"].touched, abs(angle) <= self.config.success.level_deg, metrics
