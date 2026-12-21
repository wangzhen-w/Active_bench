"""Move the one fully charged pack into the travel case with the correct polarity."""

from itertools import product

import numpy as np
from pydantic import Field

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import SelectionLimits, WorkstationConfig, arrange, corner_motion_mm, tilt_deg

BAYS = ("Left", "Middle", "Right")
PACKS = tuple("Pack" + bay for bay in BAYS)
FIXTURES_MM = {"Charger": (146, 214, 75), "Case": (96, 78, 19)}
# Both long edges cross the foam shoulders, including at the top of the 8 mm insert.
POCKET_CORNERS = np.array(list(product((-26., 26.), (-19., 19.), (0., 8.), (1000.,)))).T


def layout(seed):
    return (sample_choice(seed, "battery.full", BAYS),
            sample_choice(seed, "battery.case_y_mm", (-194, 194)),
            sample_choice(seed, "battery.case_yaw_deg", (-90, 90)))


class PackLimits(SelectionLimits):
    yaw_deg: float = Field(gt=0, lt=15)


class BatteryConfig(WorkstationConfig):
    assets = {"Charger": "battery_charger", "Case": "battery_case", **dict.fromkeys(PACKS, "spare_battery")}
    success: PackLimits


def fit(pose, limits):
    x, y = (pose @ POCKET_CORNERS)[:2]
    # A 180 degree reversal physically fits, but puts the contact strip at the wrong end.
    yaw = abs(float(np.degrees(np.arctan2(pose[1, 0], pose[0, 0]))))
    tilt, height = tilt_deg(pose), float(pose[2, 3])*1000
    inside = bool(np.abs(x).max() <= 30.1 and np.abs(y).max() <= 23.1)
    seated = inside and yaw <= limits.yaw_deg and tilt <= limits.tilt_deg and abs(height) <= limits.height_mm
    return seated, dict(inside=inside, yaw_deg=yaw, tilt_deg=tilt, height_mm=height)


class PackSpareBattery(BaseTask):
    Config = BatteryConfig

    def camera_offsets(self, seed):
        x, y = sample_xy(seed, "battery.charger", 24, 20)
        # The oblique window stays clear of the overhead lamps across this
        # range. Keep the camera elbow clear of its lower limit.
        return {"charge bars": (10. + .4*x, .6*y, 0.)}

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.bay, y, yaw = layout(seed)
        self.item = "Pack" + self.bay
        select_variant(self.objects["Charger"], "Charge", self.bay)
        x, dy = sample_xy(seed, "battery.charger", 24, 20)
        for key in ("Charger", *PACKS):
            arrange(self.objects[key], self.config.objects[key], dx_mm=x, dy_mm=dy)
        cx, cy = sample_xy(seed, "battery.case", 17, 13)
        arrange(self.objects["Case"], self.config.objects["Case"], dx_mm=cx, dy_mm=y+cy, yaw_deg=yaw)
        self._seat = local_frame(self.objects["Case"], "Seat")
        for prim in self.objects.values():
            report_contacts(prim)

    def _reset(self, simulation):
        self._bodies = {name: simulation.scene.rigid_objects["/World/" + name] for name in self.objects}
        self._start = {name: body_pose(body) for name, body in self._bodies.items()}
        self._contacts = {name: Contacts(simulation, "/World/" + name, "/World/Case") if name == self.item
                          else Contacts(simulation, "/World/" + name) for name in self._bodies}
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._lifted = False
        self._failure = None

    def play_once(self, p):
        """Check the charge bars and turn the full pack to match the case polarity."""
        p.look("charge bars")
        # Keep the tips above the charger lips. Turn the contact strip toward the case marking.
        case = p.pose("Case")
        yaw = np.degrees(np.arctan2(case[1, 0], case[0, 0]))
        side = "L" if case[1, 3] > 0 else "R"
        rot = p.rotation("y", -6.) @ p.vertical(0)
        p.pick(side, self.item, (0, 0, 19.5), rot, 49., 34., 98.)
        seat = p.fixture("Case", self._seat)
        above = (*seat[:2, 3], 98.)
        rot = p.rotation("z", yaw) @ rot
        p.move(side, above, rot=rot, t=2.04, linear=True, wait=.2, tag="carry " + self.item)
        # Guide the contact strip into the foam recess and support the pack
        # until its base is on the pocket floor.
        p.guide(side, self.item, seat, (0, 0, 6), .92, "enter pocket")
        p.guide(side, self.item, seat, (0, 0, 0), .56, "seat " + self.item)
        p.grip(side, 49., t=.36, wait=.24, tag="release " + self.item)
        p.move(side, above, rot=rot, t=.96, linear=True, tag="clear " + self.item)
        p.home(side, t=2.44)

    def _evaluate(self):
        limits = self.config.success
        poses = {key: body_pose(body) for key, body in self._bodies.items()}
        motion = max(corner_motion_mm(poses[key], self._start[key], size)
                     for key, size in FIXTURES_MM.items())
        other_motion = max(corner_motion_mm(poses[key], self._start[key], (52, 38, 23))
                           for key in PACKS if key != self.item)
        if motion > limits.station_motion_mm:
            self._failure = "station_moved"
        elif other_motion > limits.other_motion_mm:
            self._failure = "other_battery_moved"

        contacts = {key: view.read(limits.contact_n) for key, view in self._contacts.items()}
        released = all(c.released for c in contacts.values())
        item, case, contact = poses[self.item], poses["Case"], contacts[self.item]
        if contact.pinched and 1000 * (item[2, 3] - self._start[self.item][2, 3]) >= limits.lift_mm:
            self._lifted = True
        seated, metrics = fit(np.linalg.solve(case @ self._seat, item), limits)
        force_n = float(contact.support[0] @ case[:3, 2])
        seconds = self._release.update(placed=self._lifted and seated and released,
                                       contact=force_n >= limits.support_n)
        metrics.update(item=self.item, lifted=self._lifted, seated=seated, released=released,
                       station_motion_mm=motion, other_motion_mm=other_motion,
                       supported=self._release.supported, stable_seconds=seconds)
        return Outcome(self._failure is None and seconds >= limits.stable_s, metrics, self._failure)
