"""Exchange both cartridges and respect the cleaner's flow direction."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


class SwapLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    lift_mm: PositiveFloat
    height_mm: PositiveFloat
    yaw_deg: float = Field(gt=0, lt=10)
    tilt_deg: float = Field(gt=0, lt=10)
    station_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class SwapConfig(WorkstationConfig):
    assets = {"Cleaner": "air_cleaner", "Caddy": "filter_caddy", "Spare": "clean_filter", "Used": "spent_filter"}
    success: SwapLimits


def layout(seed):
    return (sample_choice(seed, "filter.flow", ("positive", "negative")),
            sample_choice(seed, "filter.tab", (0, 180)))


def fit(rel, opening, limits, *, reversible=False):
    # The entire 88 x 16 mm base must be inside the opening. Only the spent filter is reversible.
    angle = float(np.degrees(np.arctan2(rel[1, 0], rel[0, 0])))
    yaw = min(abs(angle), 180-abs(angle)) if reversible else abs(angle)
    tilt = tilt_deg(rel)
    offset = rel[:3, 3] * 1000
    span = np.abs(rel[:2, :2]) @ [88., 16.]
    fits = np.all(2*np.abs(offset[:2]) + span <= opening)
    return bool(fits and yaw <= limits.yaw_deg and tilt <= limits.tilt_deg
                and abs(offset[2]) <= limits.height_mm), yaw


class ReplaceAirFilter(BaseTask):
    Config = SwapConfig
    items = ("Used", "Spare")
    fixtures = {"Cleaner": (134, 116, 90), "Caddy": (224, 72, 36)}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.flow, yaw = layout(seed)
        cleaner = self.objects["Cleaner"]
        select_variant(cleaner, "Airflow", self.flow)
        arrange(self.objects["Spare"], self.config.objects["Spare"], yaw_deg=yaw)
        self._seat = local_frame(cleaner, "Seat")
        if self.flow == "negative":
            self._seat = self._seat @ np.diag([-1., -1., 1., 1.])
        self._park = local_frame(self.objects["Caddy"], "ReturnSeat")
        for key in self.items:
            report_contacts(self.objects[key])

    def _reset(self, simulation):
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        self._starts = {k: body_pose(b) for k, b in self._bodies.items()}
        self._contacts = {"Spare": Contacts(simulation, "/World/Spare", "/World/Cleaner"),
                          "Used": Contacts(simulation, "/World/Used", "/World/Caddy")}
        self._lifted = set()
        self._release = {k: StableRelease(simulation, self.config.success, *self._bodies.values())
                         for k in self.items}
        self._failure = None

    def play_once(self, p):
        """Park the spent cartridge and turn the spare toward the airflow arrow."""
        p.look("airflow arrow")
        p.look("watch filters")
        lean = p.rotation("y", -36) @ p.vertical(0)
        offset = np.array([-3.0, 0.0, 94.5])
        for item, station, frame in (("Used", "Caddy", self._park), ("Spare", "Cleaner", self._seat)):
            # The caddy slots run at right angles to the cleaner. Either airflow
            # direction takes a quarter-turn, with the wrist on the open side.
            destination = p.fixture(station, frame)
            delta = destination[:3, :3] @ p.pose(item)[:3, :3].T
            start = p.rotation("z", -90) if item == "Used" else np.eye(3)
            finish = delta @ start
            side = "L" if item == "Used" or finish[1, 0] < 0 else "R"
            p.pick(side, item, start @ offset, start @ lean, 29.0, 13.0, 198.0)
            above = destination[:3, 3] + finish @ offset
            above[2] = 198.0
            p.move(side, above, rot=finish @ lean, t=2.32, wait=0.2, linear=True, tag="carry " + item)
            entry = 33.0 if item == "Used" else 81.0
            p.guide(side, item, destination, (0, 0, entry), 1.0, "align " + item)
            clearance = 2.0 if item == "Used" else 0.3
            p.guide(side, item, destination, (0, 0, clearance), 1.4, "seat " + item)
            p.grip(side, 29.0, t=0.4, wait=0.2, tag="release " + item)
            p.move(side, above, rot=finish @ lean, t=1.12, linear=True, tag="clear " + item)
            p.home(side, t=2.52, tag="parked " + item)

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(b) for k, b in self._bodies.items()}
        motion = max(corner_motion_mm(poses[k], self._starts[k], size) for k, size in self.fixtures.items())
        if motion > limits.station_motion_mm:
            self._failure = "station_moved"
        installed, angle = fit(np.linalg.solve(poses["Cleaner"] @ self._seat, poses["Spare"]), (92, 20), limits)
        parked, _ = fit(np.linalg.solve(poses["Caddy"] @ self._park, poses["Used"]), (94, 21), limits,
                        reversible=True)
        contacts = {k: view.read(limits.contact_n) for k, view in self._contacts.items()}
        for k, contact in contacts.items():
            if contact.pinched and 1000*(poses[k][2, 3] - self._starts[k][2, 3]) >= limits.lift_mm:
                self._lifted.add(k)
        released = all(c.released for c in contacts.values())
        # The first cartridge can be asleep by the time the other one is seated.
        correct = {"Used": parked, "Spare": installed}
        stable = min(self._release[k].update(placed=correct[k] and k in self._lifted and c.released,
                                             contact=float(c.support[0, 2]) >= limits.support_n)
                     for k, c in contacts.items())
        metrics = dict(installed=installed, flow=self.flow, error_deg=angle, used_parked=parked,
                       used_lifted="Used" in self._lifted, spare_lifted="Spare" in self._lifted,
                       station_motion_mm=motion, released=released, stable_seconds=stable)
        return Outcome(not self._failure and stable >= limits.stable_s, metrics, self._failure)
