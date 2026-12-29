"""Set two passive faders to the levels on a laminated studio cue card."""

from pydantic import Field

from env.seed import sample_choice, sample_uniform
from tasks.core.base_task import LayoutKey, local_frame, select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits

CHANNELS = ("Mic", "Music")
LEVELS = (2, 4, 6, 8)


class MixerLimits(Limits):
    # Each index must be closer to the requested tick than to either neighbour.
    level_tolerance: float = Field(gt=0., lt=.5)


class MixerConfig(InstrumentConfig):
    device = "Mixer"
    success: MixerLimits


def layout(seed):
    return tuple(sample_choice(seed, "mix." + name.lower(), LEVELS) for name in CHANNELS)


def placement(seed):
    # Keep the glossy card under the strip reflection. Most of the available
    # room for variation runs along the long axis of the light.
    return sample_uniform(seed, "mix.x", -8, 8), sample_uniform(seed, "mix.y", -32, 32)


class SetAudioMix(InstrumentTask):
    Config = MixerConfig
    links = ("Frame", *CHANNELS)

    @staticmethod
    def layout_key(seed):
        return LayoutKey(setting=(5, 5), variant=layout(seed), offsets_mm=(placement(seed),))

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.place(*placement(seed))
        self.targets = layout(seed)
        frame = self.device.GetChild("Frame")
        select_variant(frame, "Mix", f"{self.targets[0]}_{self.targets[1]}")
        self._zero = local_frame(frame, "Zero")[0, 3]
        self._pitch = (local_frame(frame, "Ten")[0, 3] - self._zero) / 10

    def _reset(self, simulation):
        super()._reset(simulation)
        self._touched = set()

    def play_once(self, p):
        """Keep the cue card and both faders in view while adjusting each channel."""
        p.look("mixer targets")
        frame = p.pose("Mixer/Frame")
        for side, name, target, yaw in zip(("L", "R"), ("Mic", "Music"), self.targets, (-90, 90)):
            # Both channels share a scale, with an independent target on the cue card.
            rail = frame[:3, 0]
            current = rail @ (p.pose("Mixer/" + name)[:3, 3] - frame[:3, 3])
            travel = 1000 * (self._zero + target * self._pitch) - current
            x, y, z = p.pose("Mixer/" + name)[:3, 3]
            p.slide(
                side,
                name,
                (x, y, z + 13.0),
                rail,
                travel,
                16,
                yaw,
                height=48.0,
                duration=0.96,
                tilt=(-1.0 if side == "L" else 1.0) * 24.0,
            )
            p.home(side, t=2.12, tag="microphone set" if side == "L" else "music set")

    def readout(self, relative, contacts):
        # The black stripe sits on the cap origin. The two faders can be moved
        # independently, by either hand and in either order.
        ready = True
        metrics = {}
        for channel, target in zip(CHANNELS, self.targets):
            if contacts[channel].touched:
                self._touched.add(channel)
            level = float((relative[channel][0, 3] - self._zero) / self._pitch)
            error = level - target
            key = channel.lower()
            metrics[key + "_level"] = level
            metrics[key + "_target"] = target
            metrics[key + "_error"] = error
            metrics[key + "_touched"] = channel in self._touched
            ready &= abs(error) <= self.config.success.level_tolerance
        return len(self._touched) == len(CHANNELS), ready, metrics
