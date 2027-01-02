"""Connect a flexible power lead to the downward-facing inlet of a desktop monitor."""

import numpy as np
from pydantic import Field, PositiveFloat, field_validator

from env.object_language import describe
from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame
from tasks.core.base_task import report_contacts, select_variant
from tasks.core.cable_surface import attach_cable_surfaces
from tasks.core.contact_sensors import Contacts
from tasks.core.settling import settle_bodies
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm


class PowerLimits(Config):
    lift_mm: PositiveFloat
    contact_n: PositiveFloat
    support_n: PositiveFloat
    plug_motion_mm: PositiveFloat
    depth_mm: tuple[PositiveFloat, PositiveFloat]
    offset_mm: PositiveFloat
    angle_deg: float = Field(gt=0, lt=45)
    monitor_motion_mm: PositiveFloat
    keyboard_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat

    @field_validator("depth_mm")
    @classmethod
    def increasing_depth(cls, limits):
        if limits[0] >= limits[1]:
            raise ValueError("Expected increasing insertion depths")
        return limits


class PowerConfig(WorkstationConfig):
    assets = {"Monitor": "desktop_monitor", "Keyboard": "compact_keyboard", "Lead": "monitor_lead"}
    success: PowerLimits


def layout(seed):
    socket = sample_choice(seed, "monitor.socket", ("Socket0", "Socket1", "Socket2"))
    offset = sample_choice(seed, "monitor.cord", (-14, 0, 14))
    return socket, offset


def alignment(mouth, tip, limits):
    """Measure in the sloped socket frame. The two-pin housing fits either way up."""
    relative = np.linalg.solve(mouth, tip)
    depth, side, height = relative[:3, 3] * 1000
    axis = min(relative[0, 0], abs(relative[2, 2]))
    angle = np.degrees(np.arccos(np.clip(axis, -1., 1.)))
    seated = (limits.depth_mm[0] <= depth <= limits.depth_mm[1] and
              max(abs(side), abs(height)) <= limits.offset_mm and angle <= limits.angle_deg)
    return dict(seated=bool(seated), depth_mm=float(depth), side_mm=float(side),
                height_mm=float(height), angle_deg=float(angle))


class ConnectMonitorPower(BaseTask):
    Config = PowerConfig

    def instruction_for(self, seed):
        monitor = self.config.objects["Monitor"].resolve("Monitor", seed)
        return self.config.instruction.format(monitor=describe(monitor.asset, "Monitor", seed))

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.socket, self.offset = layout(seed)
        monitor, lead = self.objects["Monitor"], self.objects["Lead"]
        select_variant(monitor, "ports", self.socket)
        x, y = sample_xy(seed, "monitor.stand", 13, 12)
        kx, ky = sample_xy(seed, "monitor.keyboard", 23, 39)
        lx, ly = sample_xy(seed, "monitor.lead", 15, 6)
        arrange(monitor, self.config.objects["Monitor"], dx_mm=x, dy_mm=y)
        arrange(self.objects["Keyboard"], self.config.objects["Keyboard"], dx_mm=kx, dy_mm=ky)
        arrange(lead, self.config.objects["Lead"], dx_mm=x+lx, dy_mm=y+self.offset+ly)
        self._mouth = local_frame(monitor, "Inlet") @ local_frame(monitor, "Insertion")
        plug = lead.GetChild("Plug")
        self._tip = local_frame(plug, "Tip")
        self._grip = local_frame(plug, "Grip")
        report_contacts(plug)

    def settle(self, simulation, steps):
        # Each link starts at a pivot. Track both ends via the next pivot
        # and the adapter, ignoring axial rotation of the round cable.
        lead = {name: 0. for name in simulation.scene.rigid_objects if name.startswith("/World/Lead/Cord")}
        lead.update({"/World/Lead/Plug": 40., "/World/Lead/Adapter": 95.})
        attach_cable_surfaces(simulation, self.objects["Lead"], {"Cord": .042},
                              jacket="Insulation", direction=-1)
        settle_bodies(simulation, steps, lead)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._monitor = bodies["/World/Monitor"]
        self._keyboard = bodies["/World/Keyboard"]
        self._plug = bodies["/World/Lead/Plug"]
        self._display_start = body_pose(self._monitor)
        self._keyboard_start = body_pose(self._keyboard)
        self._start_z = (body_pose(self._plug) @ self._grip)[2, 3]
        self._lifted = False
        self._failure = None
        self._contacts = Contacts(simulation, "/World/Lead/Plug", "/World/Monitor")
        self._rest_pose = None
        self._release = StableRelease(simulation, self.config.success, self._monitor, self._keyboard)

    def play_once(self, p):
        """Pick up the plug, then keep the inlet in view until the fingers have withdrawn."""
        plug = "Lead/Plug"
        wrist = p.rotation("y", 166.)
        grip = p.fixture(plug, self._grip)[:3, 3] + (0., 0., 3.)
        p.move("L", grip + (0, 0, 66), rot=wrist, gap=42., t=2.16, tag="over cable")
        p.move("L", grip, rot=wrist, linear=True, t=1., wait=.18, tag="at grip")
        p.grip("L", 21., t=.44, wait=.2, tag="grip plug")
        p.look("under display")
        p.move("L", grip + (0, 0, 77), rot=wrist, linear=True, t=1.12, wait=.2, tag="lift lead")
        p.move("L", (-164., grip[1], 87.), rot=p.rotation("y", 138.), linear=True, t=1.16, tag="clear bezel")
        p.hold(1.96, "identify socket")
        p.look("follow plug")
        inlet = p.fixture("Monitor", self._mouth)
        tip = self._tip.copy()
        tip[:3, 3] *= 1000
        goal = inlet @ np.linalg.inv(tip)
        p.guide("L", plug, goal, (-31., 0, 0), 2.72, "turn plug")
        p.guide("L", plug, goal, (-9., 0, 0), 1.16, "align tip")
        p.guide("L", plug, goal, (3., 0, 0), .88, "enter inlet")
        p.guide("L", plug, goal, (16.2, 0, 0), 1.32, "seat plug")
        p.grip("L", 25.5, t=.36, wait=.2, tag="unload grip")
        p.grip("L", 43., t=.52, wait=.56, tag="release plug")
        tcp = p.chains["L"].fk(p.current("L")[:6])
        # Tilt the open pads down as the wrist backs out. Holding the
        # insertion angle folds the wrist against the forearm at near ports.
        withdraw = p.rotation("y", 8.) @ tcp[:3, :3]
        p.move("L", tcp[:3, 3] - (55, 0, 9), rot=withdraw, linear=True, t=.92, tag="clear plug")

    def _evaluate(self):
        limits = self.config.success
        monitor, plug = body_pose(self._monitor), body_pose(self._plug)
        motion = corner_motion_mm(monitor, self._display_start, (277, 432, 411))
        keys = corner_motion_mm(body_pose(self._keyboard), self._keyboard_start, (103, 282, 16))
        if motion > limits.monitor_motion_mm:
            self._failure = "monitor_moved"
        elif keys > limits.keyboard_motion_mm:
            self._failure = "keyboard_moved"
        metrics = alignment(monitor @ self._mouth, plug @ self._tip, limits)
        contact = self._contacts.read(limits.contact_n)
        height = ((plug @ self._grip)[2, 3] - self._start_z) * 1000
        if contact.pinched and not metrics["seated"] and height >= limits.lift_mm:
            self._lifted = True
        # Spring impulses and the jointed cord give a stationary plug noisy instantaneous
        # velocities. Bound the entire plug's travel from one fixed pose, not from the
        # previous tick, so slow withdrawal also interrupts the required dwell.
        placed = self._lifted and metrics["seated"] and contact.released
        if not placed:
            self._rest_pose = None
        elif self._rest_pose is None:
            self._rest_pose = plug
        drift = 0. if self._rest_pose is None else corner_motion_mm(plug, self._rest_pose, (68, 26, 25))
        if drift > limits.plug_motion_mm:
            placed = False
            self._rest_pose = None
        # Opposing leaves can load the plug sideways or toward the desk.
        force = float(np.linalg.norm(contact.support[0]))
        elapsed = self._release.update(placed=placed, contact=force >= limits.support_n)
        metrics.update(socket=self.socket, start_offset_mm=self.offset, lifted=self._lifted,
                       reaction_n=force, plug_drift_mm=drift,
                       released=contact.released, supported=self._release.supported,
                       monitor_motion_mm=motion, keyboard_motion_mm=keys, stable_seconds=elapsed)
        return Outcome(self._failure is None and elapsed >= limits.stable_s, metrics, self._failure)
