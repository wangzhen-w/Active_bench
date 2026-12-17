"""Find the free dish slot and lower a clean plate between its supports."""

import numpy as np
from pydantic import Field

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import SelectionLimits, WorkstationConfig, arrange, corner_motion_mm

FIXTURES_MM = {"Rack": (288, 280, 176), "Board": (274, 16, 368), "Rest": (142, 76, 84)}
OTHERS = ("PlateA", "PlateB")


def layout(seed):
    return (sample_choice(seed, "dish.empty", (0, 1, 2)),
            sample_choice(seed, "dish.rest", (-18, 0, 18)))


class PlateLimits(SelectionLimits):
    centre_mm: float = Field(gt=0, le=8)


class PlateConfig(WorkstationConfig):
    assets = {"Rack": "dish_drainer", "Rest": "plate_rest", "Board": "chopping_board",
              **dict.fromkeys((*OTHERS, "CleanPlate"), "side_plate")}
    success: PlateLimits


def alignment(relative):
    # A round plate can face either way and spin about the normal of its well.
    x, y, z = relative[:3, 3] * 1000
    tilt = np.degrees(np.arccos(min(1., abs(relative[1, 1]))))
    return float(np.hypot(x, y)), float(z), float(tilt)


class RackCleanPlate(BaseTask):
    Config = PlateConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.slot, offset = layout(seed)
        slots = [local_frame(self.objects["Rack"], f"Slot{i}") for i in range(3)]
        self._seat = slots.pop(self.slot)
        for name, slot in zip(OTHERS, slots):
            arrange(self.objects[name], self.config.objects[name], dy_mm=1000 * slot[1, 3])
        for name in ("Rest", "CleanPlate"):
            arrange(self.objects[name], self.config.objects[name], dx_mm=offset)
        report_contacts(self.objects["CleanPlate"])

    def _reset(self, simulation):
        self._bodies = {name: simulation.scene.rigid_objects["/World/" + name] for name in self.objects}
        self._start = {key: body_pose(body) for key, body in self._bodies.items()}
        self._contacts = Contacts(simulation, "/World/CleanPlate", "/World/Rack")
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._lifted = False
        self._entered = False
        self._failure = None

    def play_once(self, p):
        """Look over the board, lift by the rim, then carry around the board's short edge."""
        p.look("plate slots")
        p.look("follow plate")
        hand = p.rotation("y", -42) @ p.vertical(0)
        start = p.pose("CleanPlate")
        pickup = start[:3, :3] @ hand
        x, y, z = start[:3, 3] + 57.5 * start[:3, 2]
        p.move("L", (-250, 119, 194), rot=hand, gap=25, t=1.92, tag="clear board")
        p.move("L", (x, y, 199), rot=pickup, t=1.68, linear=True, tag="approach plate")
        p.move("L", (x, y, z), rot=pickup, t=.92, wait=.2, linear=True, tag="blue rim")
        p.grip("L", 5.2, t=.48, wait=.2, tag="grasp plate")
        p.move("L", (x, y, 253), rot=pickup, t=1.28, linear=True, tag="lift plate")

        seat = p.fixture("Rack", self._seat)
        sx, sy = seat[:2, 3]
        p.move("L", (-237, 148, 265), rot=hand, t=1.72, linear=True, tag="turn plate")
        p.move("L", (-237, sy, 306), rot=hand, t=2.12, linear=True, tag="round board")
        p.move("L", (sx, sy, 306), rot=hand, t=2.36, linear=True, tag="over slot")
        p.guide("L", "CleanPlate", seat, (0, 0, 1.3), 1.84, "lower plate")
        p.grip("L", 18, t=.48, wait=.24, tag="release plate")
        p.move("L", (sx, sy, 222), rot=hand, t=1.20, linear=True, tag="clear rim")
        p.move("L", (-212, sy, 232), rot=hand, t=2.04, linear=True, tag="withdraw")
        p.look("check plate")
        p.home("L", t=3.28)

    def _evaluate(self):
        limits = self.config.success
        poses = {key: body_pose(body) for key, body in self._bodies.items()}
        motion = max(corner_motion_mm(poses[key], self._start[key], size)
                     for key, size in FIXTURES_MM.items())
        # Include the displacement of the outer rim if a neighbouring plate tips.
        other = 0.
        for key in OTHERS:
            offset, dz, tilt = alignment(np.linalg.solve(self._start[key], poses[key]))
            other = max(other, float(np.hypot(offset, dz) + 120*np.sin(np.radians(tilt)/2)))
        if motion > limits.station_motion_mm:
            self._failure = "station_moved"
        elif other > limits.other_motion_mm:
            self._failure = "other_plate_moved"

        plate, rack = poses["CleanPlate"], poses["Rack"]
        contact = self._contacts.read(limits.contact_n)
        if contact.pinched and 1000*(plate[2, 3] - self._start["CleanPlate"][2, 3]) >= limits.lift_mm:
            self._lifted = True
        centre, height, tilt = alignment(np.linalg.solve(rack @ self._seat, plate))
        if self._lifted and 10 <= height <= 65 and centre < 10 and tilt < 12:
            self._entered = True
        seated = (self._entered and centre <= limits.centre_mm and abs(height) <= limits.height_mm
                  and tilt <= limits.tilt_deg)
        seconds = self._release.update(placed=seated and contact.released,
                                       contact=float(contact.support[0] @ rack[:3, 2]) >= limits.support_n)
        metrics = dict(slot=self.slot, centre_mm=centre, height_mm=height, tilt_deg=tilt,
                       lifted=self._lifted, entered=self._entered, seated=seated, released=contact.released,
                       station_motion_mm=motion, other_motion_mm=other,
                       supported=self._release.supported, stable_seconds=seconds)
        return Outcome(self._failure is None and seconds >= limits.stable_s, metrics, self._failure)
