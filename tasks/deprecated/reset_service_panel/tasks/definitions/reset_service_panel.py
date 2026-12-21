"""Hold the indicated service key through its actuation point, then release."""

from pydantic import Field, PositiveFloat, model_validator

from env.seed import sample_choice
from tasks.core.base_task import select_variant
from tasks.core.instrument_task import InstrumentConfig, InstrumentTask, Limits

KEYS = ("Key1", "Key2", "Key3")


class PanelLimits(Limits):
    actuation_mm: float = Field(gt=0., lt=4.3)
    return_mm: PositiveFloat
    hold_s: PositiveFloat

    @model_validator(mode="after")
    def travel(self):
        if self.return_mm >= self.actuation_mm:
            raise ValueError("Returned and pressed positions must be distinct")
        return self


class PanelConfig(InstrumentConfig):
    device = "Console"
    on_riser = True
    success: PanelLimits


def layout(seed):
    channel = sample_choice(seed, "service.channel", (1, 2, 3))
    yaw = sample_choice(seed, "service.yaw", (-14, 14))
    return channel, yaw


class ResetServicePanel(InstrumentTask):
    Config = PanelConfig
    links = ("Frame", *KEYS)

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        self.channel, yaw = layout(seed)
        select_variant(self.device.GetChild("Frame"), "channel", self.channel)
        yaw += self.config.objects["Console"].yaw
        UsdGeom.XformCommonAPI(self.device).SetRotate(Gf.Vec3f(0, 0, yaw))
        self._rest = self.device.GetChild("Key1").GetAttribute("xformOp:translate").Get()[2]

    def _reset(self, simulation):
        super()._reset(simulation)
        self._since = None
        self._longest = 0.

    def play_once(self, p):
        """Read the display from below the hood and watch the selected key through release."""
        p.look("channel display")
        p.look("watch channel")
        # The unloaded cap is 11 mm above its origin. The X5 fingertips reach
        # 12.57 mm past the TCP. Allow for arm compliance under the return spring.
        channel = self.channel
        x, y, z = p.pose(f"Console/Key{channel}")[:3, 3]
        arm = "L" if y >= 0 else "R"
        # Reach over the higher console with an inclined wrist. The two
        # closed fingertips travel vertically together on the selected cap.
        rot = p.rotation("y", -36) @ p.vertical(0)
        clearance = z + 40
        p.move(arm, (x, y, clearance), rot=rot, gap=3.0, t=2.36, tag="above channel")
        p.move(arm, (x, y, z + 28), rot=rot, t=0.64, linear=True, tag="align button")
        p.move(arm, (x, y, z + 15.7), rot=rot, t=0.64, wait=0.88, linear=True, tag="hold channel")
        p.move(arm, (x, y, clearance), rot=rot, t=0.64, linear=True, tag="release button")
        p.home(arm, t=2.24)

    def readout(self, relative, contacts):
        limits = self.config.success
        key = KEYS[self.channel-1]
        depth = {k: float(1000*(self._rest-relative[k][2, 3])) for k in KEYS}
        other = max(v for k, v in depth.items() if k != key)
        if other >= limits.actuation_mm:
            self.failure = self.failure or "wrong_channel"

        # A sleeping pressed key can stop reporting forces. Require finger
        # contact to begin the hold and physical depression throughout.
        pressed = depth[key] >= limits.actuation_mm
        touched = contacts[key].touched and pressed
        if not pressed:
            self._since = None
        elif touched and self._since is None:
            self._since = self.sim.physics_steps
        if self._since is not None:
            elapsed = (self.sim.physics_steps-self._since)*self.sim.settings.dt
            self._longest = max(self._longest, elapsed)
        ready = self._longest >= limits.hold_s and max(map(abs, depth.values())) <= limits.return_mm
        metrics = dict(channel=self.channel, depth_mm=depth[key], other_depth_mm=other, longest_press_s=self._longest)
        return touched, ready, metrics
