"""Read a counter order and serve one yogurt and one juice from opposite ends of the buffet."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import SelectionLimits, WorkstationConfig, arrange, corner_motion_mm, tilt_deg

YOGURTS = ("Raspberry", "Blueberry")
JUICES = ("Apple", "Orange")
SIZES = {**dict.fromkeys(YOGURTS, (59, 59, 59)), **dict.fromkeys(JUICES, (44, 44, 103))}
FIXTURES = {"Menu": (162, 364, 660), "Tray": (126, 286, 19),
            "YogurtStand": (248, 120, 22), "JuiceStand": (248, 120, 22)}


def layout(seed):
    """Changing the order never rearranges stock at either counter."""
    return (sample_choice(seed, "breakfast.yogurt", YOGURTS),
            sample_choice(seed, "breakfast.juice", JUICES),
            sample_choice(seed, "breakfast.yogurt_order", (YOGURTS, YOGURTS[::-1])),
            sample_choice(seed, "breakfast.juice_order", (JUICES, JUICES[::-1])))


class ServingLimits(SelectionLimits):
    centre_mm: PositiveFloat


class BreakfastConfig(WorkstationConfig):
    assets = {"Menu": "breakfast_ticket", "Tray": "breakfast_tray",
              "YogurtStand": "buffet_plinth", "JuiceStand": "buffet_plinth",
              "Raspberry": "berry_yogurt", "Blueberry": "blueberry_yogurt",
              "Apple": "apple_juice", "Orange": "orange_juice"}
    success: ServingLimits


class ServeBreakfast(BaseTask):
    Config = BreakfastConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        yogurt, juice, dairy, drinks = layout(seed)
        select_variant(self.objects["Menu"], "Order", yogurt+juice)
        self.order = {yogurt: local_frame(self.objects["Tray"], "Yogurt"),
                      juice: local_frame(self.objects["Tray"], "Juice")}
        for row in (dairy, drinks):
            for name, dx in zip(row, (-66, 66), strict=True):
                arrange(self.objects[name], self.config.objects[name], dx_mm=dx)
                report_contacts(self.objects[name])

    def _reset(self, simulation):
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        self._start = {k: body_pose(b) for k, b in self._bodies.items()}
        self._contacts = {k: Contacts(simulation, "/World/"+k, "/World/Tray") for k in self.order}
        self._lifted = dict.fromkeys(self.order, False)
        self._supported = dict.fromkeys(self.order, False)
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._failure = None

    def play_once(self, p):
        """Follow the actual transfer from each station back to the serving tray."""
        p.look("breakfast ticket")
        yogurt, juice = self.order
        p.look("left counter")
        self._serve(p, yogurt, "L", 39, 74, 50, "follow yogurt")
        p.look("right counter")
        self._serve(p, juice, "R", 57, 65, 40, "follow juice")

    def _serve(self, p, item, side, height, gap, pinch, follow):
        tray = p.fixture("Tray", self.order[item])[:3, 3]
        rot = p.vertical(0) @ p.rotation("y", -30)
        p.pick(side, item, (0, 0, height), rot, gap, pinch, 180)
        p.look(follow)
        above = np.array([*tray[:2], 180])
        p.move(side, above, rot=rot, t=3.44, linear=True, tag="carry "+item)
        seat = above + tray - p.pose(item)[:3, 3]
        p.move(side, seat + (0, 0, 2), rot=rot, t=1.32, linear=True, tag="seat "+item)
        p.grip(side, gap, t=.4, wait=.32, tag="release "+item)
        p.move(side, above, rot=rot, t=1.08, linear=True, tag="clear "+item)
        p.home(side, t=2.56)

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(b) for k, b in self._bodies.items()}
        station = max(corner_motion_mm(poses[k], self._start[k], size) for k, size in FIXTURES.items())
        other = max(corner_motion_mm(poses[k], self._start[k], size) for k, size in SIZES.items()
                    if k not in self.order)
        if station > limits.station_motion_mm:
            self._failure = "station_moved"
        elif other > limits.other_motion_mm:
            self._failure = "wrong_food_moved"

        metrics = dict(station_motion_mm=station, other_motion_mm=other)
        for name, frame in self.order.items():
            contact = self._contacts[name].read(limits.contact_n)
            item = poses[name]
            if contact.pinched and 1000*(item[2, 3]-self._start[name][2, 3]) >= limits.lift_mm:
                self._lifted[name] = True
            relative = np.linalg.solve(poses["Tray"] @ frame, item)
            dx, dy, height = relative[:3, 3]*1000
            radius = float(np.hypot(dx, dy))
            tilt = tilt_deg(relative)
            seated = (self._lifted[name] and contact.released and radius <= limits.centre_mm
                      and abs(height) <= limits.height_mm and tilt <= limits.tilt_deg)
            support = float(contact.support[0] @ poses["Tray"][:3, 2])
            # A sleeping item may stop reporting contact. Invalidate the stored
            # evidence on any regrasp, lift, tip or excursion outside its ring.
            self._supported[name] = bool(seated and (self._supported[name] or support >= limits.support_n))
            metrics.update({name+"_lifted": self._lifted[name], name+"_supported": self._supported[name],
                            name+"_error_mm": radius, name+"_tilt_deg": tilt})
        served = all(self._supported.values())
        stable = self._rest.update(placed=served, contact=served)
        metrics["stable_seconds"] = stable
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
