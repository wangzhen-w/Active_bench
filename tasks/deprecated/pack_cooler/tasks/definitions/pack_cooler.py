"""Find room beside a packed lunch for an upright ice pack in a deep, undivided cooler."""

from itertools import product

import numpy as np

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import SelectionLimits, WorkstationConfig, arrange, corner_motion_mm, tilt_deg

CARGO_MM = {"Bento": (132, 77, 81.3), "SodaA": (56, 56, 101), "SodaB": (56, 56, 101), "Snack": (98, 20, 24)}
ICE_CORNERS = np.array(list(product((-42., 42.), (-10., 10.), (0., 122.), (1000.,)))).T


class CoolerConfig(WorkstationConfig):
    assets = {"Cooler": "picnic_cooler", "IcePack": "picnic_ice", "Bento": "picnic_bento",
              "SodaA": "picnic_drink", "SodaB": "picnic_drink", "Snack": "picnic_bar"}
    success: SelectionLimits


def layout(seed):
    """Snack and lunch-box sides as seen from the robot, plus the pack's lateral offset in mm."""
    return (sample_choice(seed, "cooler.bar", ("left", "right")),
            sample_choice(seed, "cooler.lunch", ("left", "right")),
            sample_choice(seed, "cooler.ice", (-42, 42)))


def packed(relative, limits):
    """Allow any upright floor placement below the rim, independent of the sampled layout."""
    x, y, z = (relative @ ICE_CORNERS)[:3]
    inside = bool(max(abs(x).max(), abs(y).max()) <= 88.1)
    headroom = float(140 - z.max())
    height = float(relative[2, 3] * 1000)
    tilt = tilt_deg(relative)
    fits = inside and headroom >= 0 and abs(height) <= limits.height_mm and tilt <= limits.tilt_deg
    return fits, dict(inside=inside, headroom_mm=headroom, height_mm=height, tilt_deg=tilt)


class PackCooler(BaseTask):
    Config = CoolerConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        snack, lunch, y = layout(seed)
        specs = self.config.objects
        arrange(self.objects["IcePack"], specs["IcePack"], dy_mm=y)
        # Mirror the lunch and its two drinks as a group. The snack moves independently.
        for name in CARGO_MM:
            if (snack if name == "Snack" else lunch) == "right":
                spec = specs[name]
                arrange(self.objects[name], spec, dy_mm=-2000 * spec.position[1], yaw_deg=-2 * spec.yaw)
        self._floor = local_frame(self.objects["Cooler"], "Floor")
        for prim in self.objects.values():
            report_contacts(prim)

    def _reset(self, simulation):
        self._bodies = {name: simulation.scene.rigid_objects["/World/" + name] for name in self.objects}
        self._start = {name: body_pose(body) for name, body in self._bodies.items()}
        self._contacts = {name: Contacts(simulation, "/World/" + name) for name in ("Cooler", *CARGO_MM)}
        self._contacts["IcePack"] = Contacts(simulation, "/World/IcePack", "/World/Cooler")
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._lifted = False
        self._failure = None

    def play_once(self, p):
        """Lean over the near corner to check both gaps, then guide the pack down the free wall."""
        p.look("over the cooler")
        floor = p.fixture("Cooler", self._floor)
        x, y = np.linalg.solve(floor, p.pose("Snack"))[:2, 3]
        # Use the hand that can keep its elbow outside the cooler as the pack turns.
        if abs(x) > abs(y):
            side, angle, centre = "R", 0, (0, 69, 0)
        else:
            side, angle, centre = "L", -90, (-69, 0, 0)
        goal = floor.copy()
        goal[:3, 3] += floor[:3, :3] @ centre
        goal[:3, :3] = floor[:3, :3] @ p.rotation("z", angle)
        lean = p.rotation("y", -44) @ p.vertical(0)
        opening, high = 38, 267
        p.pick(side, "IcePack", (-4, 0, 94), lean, opening, 15.6, high)
        above = goal[:3, 3] + goal[:3, :3] @ (-4, 0, high)
        wrist = goal[:3, :3] @ lean
        p.move(side, above, rot=wrist, t=2.04, linear=True, tag="over gap")
        p.guide(side, "IcePack", goal, (0, 0, 97), 1.04, "enter cooler")
        # The last few centimetres are narrower than the open jaws. Release
        # when the lower edge is well inside and the fingers still clear the rim.
        p.guide(side, "IcePack", goal, (0, 0, 62), .88, "between meals and wall")
        p.grip(side, opening, t=.36, wait=.44, tag="let settle")
        p.move(side, above, rot=wrist, t=1.16, linear=True, tag="clear rim")
        p.home(side, t=2.68)

    def _evaluate(self):
        limits = self.config.success
        poses = {name: body_pose(body) for name, body in self._bodies.items()}
        cooler, ice = poses["Cooler"], poses["IcePack"]
        motion = corner_motion_mm(cooler, self._start["Cooler"], (254, 204, 154))
        cargo = max(corner_motion_mm(poses[name], self._start[name], size) for name, size in CARGO_MM.items())
        if motion > limits.station_motion_mm:
            self._failure = "cooler_moved"
        elif cargo > limits.other_motion_mm:
            self._failure = "food_moved"

        contacts = {name: view.read(limits.contact_n) for name, view in self._contacts.items()}
        released = all(c.released for c in contacts.values())
        contact = contacts["IcePack"]
        if contact.pinched and 1000 * (ice[2, 3] - self._start["IcePack"][2, 3]) >= limits.lift_mm:
            self._lifted = True
        seated, metrics = packed(np.linalg.solve(cooler @ self._floor, ice), limits)
        seconds = self._release.update(placed=self._lifted and seated and released,
                                       contact=float(contact.support[0] @ cooler[:3, 2]) >= limits.support_n)
        metrics.update(station_motion_mm=motion, other_motion_mm=cargo, lifted=self._lifted,
                       seated=seated, released=released, supported=self._release.supported, stable_seconds=seconds)
        return Outcome(self._failure is None and seconds >= limits.stable_s, metrics, self._failure)
