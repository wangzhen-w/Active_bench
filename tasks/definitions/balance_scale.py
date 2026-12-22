"""Balance two stamped brass weights by observing the released beam."""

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
    masses = (5, 10, 20, 50)
    front = sample_choice(seed, "balance.weight", masses)
    # Keep the rear position on its own seed stream to preserve registered layouts.
    rear = sample_choice(seed, "balance.sample", masses)
    # Start on the graduated section and between balance points. The
    # overtravel beyond the 100 g mark is only for mechanical clearance.
    start_mm = sample_choice(seed, "balance.poise", (40, 79, 107, 120))
    return front, rear, start_mm


def placement(seed):
    return sample_uniform(seed, "balance.x", -23, -4), sample_uniform(seed, "balance.y", 4, 15)


class BalanceScale(InstrumentTask):
    Config = ScaleConfig
    supports = {"Weight": ("Beam",), "RearWeight": ("Beam",)}
    links = ("Frame", "Beam", "Poise", *supports)

    @staticmethod
    def layout_key(seed):
        front, rear, poise = layout(seed)
        return LayoutKey(setting=poise, variant=(front, rear), offsets_mm=(placement(seed),))

    def camera_offsets(self, seed):
        dx, dy = placement(seed)
        # Both shots start at the centre of the placement range. For the
        # second shot vary standoff along the dial normal to clear the wrist.
        x, y = dx+13.5, dy-9.5
        return {"brass weights": (x, y, 0), "poise and needle": (0, y, x*tan(radians(35)))}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.place(*placement(seed))
        front, rear, start = layout(seed)
        self.weights_g = {"Weight": front, "RearWeight": rear}
        select_variant(self.device, "weight", f"{front}g")
        select_variant(self.device, "rear_weight", f"{rear}g")
        beam = self.device.GetChild("Beam")
        self.seats = {name: local_frame(beam, name + "Seat")[:3, 3] for name in self.weights_g}
        set_slide_start(self.device.GetChild("Poise"), start, guide="Guide")

    def _reset(self, simulation):
        super()._reset(simulation)
        self._supported = dict.fromkeys(self.supports, False)

    def play_once(self, p):
        """Set the nominal sum on the rule, then trim using the released beam angle."""
        p.look("brass weights")
        p.look("poise and needle")
        # Both stamps count at the same lever arm. The 0–100 g scale spans 93 mm.
        target = 37. + .93*sum(self.weights_g.values())
        # Use the flat distal pad as the beam tips, keeping the palm away from the poise.
        tilt = 48.
        setback = 7.0 * np.array([0., -np.sin(radians(tilt)), np.cos(radians(tilt))])
        for attempt in range(4):
            frame = p.pose("Scale/Frame")
            beam = p.pose("Scale/Beam")
            poise = np.linalg.solve(beam, p.pose("Scale/Poise"))[0, 3]
            angle = pitch_deg(np.linalg.solve(frame, beam))
            if attempt:
                if abs(angle) < .35:
                    break
                # A 0.32 Nm/rad pivot and 135 gram poise give about 4.5 mm
                # of travel per degree near zero, including restoring gravity.
                target = np.clip(poise - 4.5 * angle, 37., 130.)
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

    def _check_weight(self, name, relative, contact):
        limits = self.config.success
        weight = np.linalg.solve(relative["Beam"], relative[name])
        shift = 1000 * (weight[:3, 3] - self.seats[name])
        offset = float(np.linalg.norm(shift[:2]))
        tilt = degrees(acos(np.clip(weight[2, 2], -1., 1.)))
        seated = (offset <= limits.weight_shift_mm and abs(shift[2]) <= limits.weight_gap_mm
                  and tilt <= limits.weight_tilt_deg)
        # A sleeping weight may stop sending forces. Discard that evidence
        # whenever the weight leaves its seat or the robot touches it.
        grams = self.weights_g[name]
        loaded = contact.support[0, 2] >= limits.support_fraction * .00981 * grams
        self._supported[name] = bool(seated and contact.released and (self._supported[name] or loaded))
        return dict(g=grams, shift_mm=offset, gap_mm=float(shift[2]), tilt_deg=tilt, supported=self._supported[name])

    def readout(self, relative, contacts):
        angle = pitch_deg(relative["Beam"])
        slide = np.linalg.solve(relative["Beam"], relative["Poise"])
        metrics = dict(beam_deg=angle, poise_mm=float(1000*slide[0, 3]), total_g=sum(self.weights_g.values()))
        for name, prefix in (("Weight", "weight"), ("RearWeight", "rear_weight")):
            status = self._check_weight(name, relative, contacts[name])
            metrics.update({f"{prefix}_{key}": value for key, value in status.items()})
        ready = all(self._supported.values()) and abs(angle) <= self.config.success.level_deg
        return contacts["Poise"].touched, ready, metrics
