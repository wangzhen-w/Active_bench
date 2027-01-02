"""Prop a hinged worktop with a load-bearing spacer of the right thickness."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg
from tasks.core.instrument_task import pitch_deg

THICKNESS = {"Short": 16, "Medium": 26, "Tall": 36}


class Limits(Config):
    contact_n: PositiveFloat
    lift_mm: PositiveFloat
    load_n: PositiveFloat
    level_deg: float = Field(gt=0, lt=2.)
    height_mm: PositiveFloat
    station_motion_mm: PositiveFloat
    other_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class PlatformConfig(WorkstationConfig):
    assets = {"Bench": "tilting_bench", **{k: f"spacer_{h}" for k, h in THICKNESS.items()}}
    success: Limits


def layout(seed):
    clearance = sample_choice(seed, "platform.clearance", tuple(THICKNESS.values()))
    phase = sample_choice(seed, "platform.arrange", (0, 1, 2))
    return clearance, phase


def on_seat(relative, limits):
    offset = relative[:3, 3] * 1000
    span = np.abs(relative[:2, :2]) @ [38., 42.]
    inside = np.all(2*np.abs(offset[:2]) + span <= [56., 64.])
    return bool(inside and abs(offset[2]) <= limits.height_mm and tilt_deg(relative) <= 3.)


class LevelPlatform(BaseTask):
    Config = PlatformConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        bench = self.objects["Bench"]
        clearance, phase = layout(seed)
        select_variant(bench, "Clearance", clearance)
        self._seat = local_frame(bench.GetChild("Frame"), "SeatCentre")
        report_contacts(bench.GetChild("Leaf"))
        for i, (key, height) in enumerate(THICKNESS.items()):
            target = tuple(THICKNESS)[(i+phase) % 3]
            arrange(self.objects[key], self.config.objects[target])
            report_contacts(self.objects[key])
            if height == clearance:
                self.item = key

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._frame = bodies["/World/Bench/Frame"]
        self._start = body_pose(self._frame)
        self._top = bodies["/World/Bench/Leaf"]
        self._block = bodies["/World/" + self.item]
        self._z0 = body_pose(self._block)[2, 3]
        self._others = []
        for k, h in THICKNESS.items():
            if k != self.item:
                b = bodies["/World/" + k]
                self._others.append((b, body_pose(b), (38, 42, h)))
        self._hinge = Contacts(simulation, "/World/Bench/Leaf")
        self._pad = Contacts(simulation, "/World/" + self.item, "/World/Bench/Frame", "/World/Bench/Leaf")
        self._raised = self._picked = False
        self._release = StableRelease(simulation, self.config.success, self._frame, self._top, self._block)
        self._failure = None

    def play_once(self, p):
        """Lift the worktop with the left hand and slide the matching spacer in from the side."""
        p.look("check seat")
        p.look("compare spacers")
        p.look("worktop and spacers")
        # Lift the front tab with the left hand, then enter the gap from the open side.
        leaf = p.pose("Bench/Leaf")
        hinge = leaf[:3, 3]
        grip = hinge + leaf[:3, :3] @ (147.0, 19.0, 28.0)
        rot = leaf[:3, :3] @ p.rotation("y", -14.0) @ p.vertical(0)
        p.move("L", grip + (0, 0, 49), rot=rot, gap=38.0, t=2.6, tag="approach lift tab")
        p.move("L", grip, rot=rot, linear=True, t=0.88, wait=0.2, tag="lower to tab")
        p.grip("L", 21.6, tag="hold tab")
        turn = 35.2
        p.swing("L", hinge, -turn, 1.72, "worktop raised")

        # Grip near the facing edge so the wrist camera clears the raised leaf.
        lean = p.rotation("x", 52.0) @ p.vertical(90)
        item = self.item
        # Hold the near edge to clear the raised leaf. The centre of mass must
        # reach the pedestal before the fingers open.
        inset = -25.5
        p.pick("R", item, (0.0, -26.0, 22.0), lean, 49.0, 34.0, 85.0)
        seat = p.fixture("Bench/Frame", self._seat)
        # Bring the spacer level before crossing the edge. Insert it partway
        # so links 3 and 5 stay clear as the wrist folds. Push the last few mm below.
        p.guide("R", item, seat, (0, -92.0, 6), 1.96, "approach gap")
        p.guide("R", item, seat, (0, inset, 6), 1.36, "insert spacer")
        p.guide("R", item, seat, (0, inset, 0.7), 0.52, "seat spacer")
        p.grip("R", 50.0, t=0.4, wait=0.24, tag="release spacer")

        # Withdraw the fingers, then push the near face until the whole block is on the seat.
        push = p.rotation("z", -6.0) @ p.rotation("x", 60.0) @ p.vertical(90)
        start = seat[:3, 3] + (0, -88, 13.5)
        self._withdraw_spacer(p, start, 1.36, "clear spacer")
        p.grip("R", 8.0, t=0.48, tag="prepare to centre")
        p.move("R", seat[:3, 3] + (-1.4, -39.5, 13.5), rot=push, linear=True, t=1.32, tag="centre spacer")
        self._withdraw_spacer(p, start, 0.92, "back away")
        p.home("R", t=2.2)

        # Transfer the leaf's weight onto the spacer by opening the fingers just above level.
        p.swing("L", hinge, turn - 4.6, 1.68, "lower worktop")
        p.grip("L", 38.0, t=0.4, wait=0.28, tag="release tab")
        p.move("L", grip + (0, 0, 54), rot=rot, linear=True, t=1.0, tag="clear tab")
        p.home("L", t=2.6)
        p.look("check support")

    @staticmethod
    def _withdraw_spacer(p, target, seconds, tag):
        """Back away from the block without pitching the wrist under the worktop."""
        from scipy.optimize import least_squares

        chain = p.chains["R"]
        goal = p.current("R").copy()
        # Keep joints 4 and 5 fixed. Use the base and elbow to retract, and roll the
        # fingers to keep the grip axis close to world X at the ends of the pads.
        free = [0, 1, 2, 5]

        def residual(angles):
            goal[free] = angles
            tcp = chain.fk(goal[:6])
            return np.r_[tcp[:3, 3] - target, 12.0 * tcp[1:3, 1]]

        fit = least_squares(residual, goal[free], bounds=(chain.low[free], chain.high[free]))
        if not fit.success or np.linalg.norm(fit.fun[:3]) > 0.3:
            raise ValueError("The fingers cannot clear the spacer along this path")
        goal[free] = fit.x
        p.joint("R", goal, t=seconds, tag=tag)

    def _evaluate(self):
        limits = self.config.success
        base, top, block = map(body_pose, (self._frame, self._top, self._block))
        shift = corner_motion_mm(base, self._start, (240, 126, 68))
        other = max(corner_motion_mm(body_pose(b), pose, size) for b, pose, size in self._others)
        if shift > limits.station_motion_mm:
            self._failure = "bench_moved"
        elif other > limits.other_motion_mm:
            self._failure = "other_spacer_moved"

        angle = pitch_deg(np.linalg.solve(base, top))
        tab = self._hinge.read(limits.contact_n)
        pad = self._pad.read(limits.contact_n)
        if tab.touched and angle < -1.:
            self._raised = True
        if pad.pinched and 1000*(block[2, 3]-self._z0) >= limits.lift_mm:
            self._picked = True
        seated = on_seat(np.linalg.solve(base @ self._seat, block), limits)
        released = tab.released and pad.released
        level = tilt_deg(top) <= limits.level_deg
        # The block must actually transfer weight between the leaf above and the pedestal below.
        load = min(float(pad.support[0, 2]), -float(pad.support[1, 2]))
        ready = self._picked and self._raised and released and level and seated
        stable = self._release.update(placed=ready, contact=load >= limits.load_n)
        metrics = dict(spacer=self.item, pitch_deg=angle, station_motion_mm=shift, other_motion_mm=other,
                       seated=seated, level=level, raised=self._raised, picked=self._picked, released=released,
                       supported=self._release.supported, stable_seconds=stable)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
