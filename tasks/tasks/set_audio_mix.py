"""Set two passive faders to the levels on a laminated studio cue card."""

from pydantic import Field

from env.seed import sample_choice
from tasks.base import local_frame, select_variant
from tasks.instruments import InstrumentConfig, InstrumentTask, Limits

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


class Task(InstrumentTask):
    Config = MixerConfig
    links = ("Frame", *CHANNELS)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.targets = layout(seed)
        frame = self.device.GetChild("Frame")
        select_variant(frame, "Mix", f"{self.targets[0]}_{self.targets[1]}")
        self._zero = local_frame(frame, "Zero")[0, 3]
        self._pitch = (local_frame(frame, "Ten")[0, 3] - self._zero) / 10

    def reset(self, simulation):
        super().reset(simulation)
        self._touched = set()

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
            metrics[key + "_error"] = error
            metrics[key + "_touched"] = channel in self._touched
            ready &= abs(error) <= self.config.success.level_tolerance
        return len(self._touched) == len(CHANNELS), ready, metrics
