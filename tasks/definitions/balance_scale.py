"""Balance an unlabelled tin by observing the released beam."""

from math import acos, degrees, radians, tan

import numpy as np
from pydantic import Field

from env.seed import sample_choice, sample_uniform
from tasks.core.base_task import LayoutKey, local_frame, select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits, pitch_deg, set_slide_start


class ScaleLimits(Limits):
    level_deg: float = Field(gt=0., lt=3.5)
    tin_shift_mm: float = Field(gt=0.)
    tin_gap_mm: float = Field(gt=0.)
    tin_tilt_deg: float = Field(gt=0., lt=90.)
    support_fraction: float = Field(gt=0., le=1.)


class ScaleConfig(InstrumentConfig):
    device = "Scale"
    on_riser = True
    success: ScaleLimits


def layout(seed):
    fill = sample_choice(seed, "balance.balm", range(4))
    # Keep every initial reading off balance even for the nearest fill.
    start_mm = sample_choice(seed, "balance.poise", (42, 68, 85, 122))
    return fill, start_mm


def placement(seed):
    return sample_uniform(seed, "balance.x", -23, -4), sample_uniform(seed, "balance.y", 4, 15)


class BalanceScale(InstrumentTask):
    Config = ScaleConfig
    supports = {"Tin": ("Beam",)}
    links = ("Frame", "Beam", "Poise", *supports)

    @staticmethod
    def layout_key(seed):
        fill, poise = layout(seed)
        return LayoutKey(setting=poise, variant=fill, offsets_mm=(placement(seed),))

    def camera_offsets(self, seed):
        dx, dy = placement(seed)
        # Both shots start at the centre of the placement range. For the
        # second shot vary standoff along the dial normal to clear the wrist.
        x, y = dx+13.5, dy-9.5
        return {"inspect load": (x, y, 0), "poise and needle": (0, y, x*tan(radians(35)))}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.place(*placement(seed))
        from pxr import UsdPhysics

        fill, start = layout(seed)
        select_variant(self.device, "fill", f"Tin{fill}")
        self.seat = local_frame(self.device.GetChild("Beam"), "TinSeat")[:3, 3]
        self.mass_g = 1000 * UsdPhysics.MassAPI(self.device.GetChild("Tin")).GetMassAttr().Get()
        set_slide_start(self.device.GetChild("Poise"), start, guide="Guide")

    def _reset(self, simulation):
        super()._reset(simulation)
        self._supported = False

    def play_once(self, p):
        """Bracket a saturated pointer, then trim from the angle after releasing the poise."""
        p.look("inspect load")
        p.look("poise and needle")
        lower, upper = 37., 130.
        tilt = 48.
        setback = 7.0 * np.array([0., -np.sin(radians(tilt)), np.cos(radians(tilt))])
        for attempt in range(6):
            frame = p.pose("Scale/Frame")
            beam = p.pose("Scale/Beam")
            poise = np.linalg.solve(beam, p.pose("Scale/Poise"))[0, 3]
            angle = pitch_deg(np.linalg.solve(frame, beam))
            if abs(angle) < .4:
                break
            # At a stop only the direction of the error is reliable. Away
            # from the stops the flexure gives about 4.5 mm per degree.
            if angle < 0:
                lower = max(lower, poise)
            else:
                upper = min(upper, poise)
            target = ((lower + upper)/2 if abs(angle) > 3.35
                      else np.clip(poise - 4.5 * angle, lower, upper))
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
        limits = self.config.success
        beam = relative["Beam"]
        angle = pitch_deg(beam)
        slide = np.linalg.solve(beam, relative["Poise"])
        tin = np.linalg.solve(beam, relative["Tin"])
        shift = 1000 * (tin[:3, 3] - self.seat)
        offset = float(np.linalg.norm(shift[:2]))
        tilt = degrees(acos(np.clip(tin[2, 2], -1., 1.)))
        seated = (offset <= limits.tin_shift_mm and abs(shift[2]) <= limits.tin_gap_mm
                  and tilt <= limits.tin_tilt_deg)
        load = contacts["Tin"]
        supported = load.support[0, 2] >= limits.support_fraction * .00981 * self.mass_g
        self._supported = bool(seated and load.released and (self._supported or supported))
        ready = self._supported and abs(angle) <= limits.level_deg
        metrics = dict(beam_deg=angle, poise_mm=float(1000*slide[0, 3]), tin_g=self.mass_g,
                       tin_shift_mm=offset, tin_gap_mm=float(shift[2]), tin_tilt_deg=tilt,
                       tin_supported=self._supported)
        return contacts["Poise"].touched, ready, metrics
