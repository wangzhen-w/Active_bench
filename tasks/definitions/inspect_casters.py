"""Find a seized rolling or steering bearing, then mark the assembly for repair."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import (
    BaseTask,
    Config,
    LayoutKey,
    Outcome,
    StableRelease,
    body_pose,
    report_contacts,
)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

CORNERS = ("NearLeft", "NearRight", "FarLeft", "FarRight")


def layout(seed):
    return sample_choice(seed, "caster.where", CORNERS), sample_choice(
        seed, "caster.fault", ("Axle", "Swivel")
    )


class ServiceLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    deck_motion_mm: PositiveFloat
    tag_height_mm: PositiveFloat
    flat_deg: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class ServiceConfig(WorkstationConfig):
    assets = {"Dolly": "plant_dolly", "Tag": "repair_tag"}
    success: ServiceLimits


def angles(deck, fork, wheel):
    """Axle rotation relative to the fork and fork rotation relative to the runner."""
    tread = fork[:3, :3].T @ wheel[:3, :3]
    swivel = deck[:3, :3].T @ fork[:3, :3]
    return np.degrees([np.arctan2(tread[0, 2], tread[0, 0]), np.arctan2(swivel[1, 0], swivel[0, 0])])


def surrounds(tag, fork, wheel):
    """Both bearing centres must project through the opening, with room for their housings."""
    centres = (np.stack([fork[:3, 3], wheel[:3, 3]]) - tag[:3, 3]) @ tag[:3, :3] * 1000.0
    return bool((abs(centres[0, :2]) < [23.0, 13.0]).all() and (abs(centres[1, :2]) < [24.0, 13.0]).all())


class InspectCasters(BaseTask):
    Config = ServiceConfig

    @staticmethod
    def layout_key(seed):
        dx, dy = sample_xy(seed, "caster.Dolly", 5.0, 9.0)
        tx, ty = sample_xy(seed, "caster.Tag", 8.0, 1.0)
        return LayoutKey(setting="bench", variant=layout(seed), offsets_mm=((dx, dy), (dx + tx, dy + ty)))

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        key = self.layout_key(seed)
        self._corner, mode = key.variant
        (dx, dy), (tx, ty) = key.offsets_mm
        specs = self.config.objects
        arrange(self.objects["Dolly"], specs["Dolly"], dx_mm=dx, dy_mm=dy)
        arrange(self.objects["Tag"], specs["Tag"], dx_mm=tx, dy_mm=ty)
        joint = self.objects["Dolly"].GetChild(mode + self._corner)
        joint.GetAttribute("physics:lowerLimit").Set(-0.6)
        joint.GetAttribute("physics:upperLimit").Set(0.6)
        report_contacts(self.objects["Tag"])

    def _reset(self, simulation):
        rigid = simulation.scene.rigid_objects
        self._deck = rigid["/World/Dolly/Deck"]
        self._start = body_pose(self._deck)
        self._tag = rigid["/World/Tag"]
        self._pairs = {
            name: (rigid["/World/Dolly/Fork" + name], rigid["/World/Dolly/Wheel" + name])
            for name in CORNERS
        }
        self._contact = Contacts(simulation, "/World/Tag", "/World/Dolly/Deck")
        self._rest = StableRelease(simulation, self.config.success, self._tag, self._deck)
        self._travel = np.zeros((4, 2))
        self._motion = 0.0

    def _evaluate(self):
        limits = self.config.success
        tag = body_pose(self._tag)
        deck = body_pose(self._deck)
        self._motion = max(self._motion, corner_motion_mm(deck, self._start, [276.0, 294.0, 34.0]))
        marked = []
        for i, (name, (fork, wheel)) in enumerate(self._pairs.items()):
            f, w = body_pose(fork), body_pose(wheel)
            self._travel[i] = np.maximum(self._travel[i], abs(angles(deck, f, w)))
            if surrounds(tag, f, w):
                marked.append(name)
        relative = np.linalg.solve(deck, tag)
        down = abs(relative[2, 3] * 1000.0 - 33.0) < limits.tag_height_mm and abs(relative[2, 2]) > np.cos(
            np.radians(limits.flat_deg)
        )
        state = self._contact.read(limits.contact_n)
        aligned = down and marked == [self._corner] and self._motion < limits.deck_motion_mm
        rest = self._rest.update(
            placed=state.released and aligned, contact=state.support[0, 2] > limits.support_n
        )
        metrics = {
            name + "_" + suffix: round(float(self._travel[j, k]), 2)
            for j, name in enumerate(CORNERS)
            for k, suffix in enumerate(("roll_deg", "swivel_deg"))
        }
        metrics.update(
            marked=" ".join(marked),
            flat=bool(down),
            released=state.released,
            deck_motion_mm=round(float(self._motion), 3),
            stable_s=rest,
        )
        return Outcome(bool(rest >= limits.stable_s), metrics)

    @staticmethod
    def inspect_row(p, row):
        """Roll both exposed treads. If both roll, release the load before nudging the forks."""
        names = [row + side for side in ("Left", "Right")]

        def poses():
            return [(p.pose("Dolly/Fork" + s), p.pose("Dolly/Wheel" + s)) for s in names]

        def read():
            deck = p.pose("Dolly/Deck")
            return np.array([angles(deck, *pair) for pair in poses()])

        def pair(q, t, tag, wait=0.12):
            p.pair(*q, t=t, tag=tag, wait=wait)

        centres = [w[:3, 3] for f, w in poses()]
        high = [x + [-18.0, 0.0, 65.0] for x in centres]
        goals = {a: np.r_[p.chains[a].solve(x), 0.015] for a, x in zip("LR", high)}
        p.interpolate(goals, t=2.4, wait=0.2, tag="above " + row)
        before = read()
        pair([x + [-18.0, 0.0, 33.98] for x in centres], 0.68, "meet " + row)
        pair([x + [19.0, 0.0, 33.98] for x in centres], 0.92, "roll " + row)
        pair([x + [19.0, 0.0, 47.0] for x in centres], 0.6, "release " + row)
        spin = abs((read() - before + 180.0) % 360.0 - 180.0)[:, 0]
        if (spin < 5.0).any():
            return names[int(np.argmin(spin))]
        centres = [w[:3, 3] for f, w in poses()]
        signs = [1.0, -1.0]

        def targets(offset, h):
            return [x + [0.0, s * offset, h] for x, s in zip(centres, signs)]

        pair(targets(40.0, 49.0), 0.64, "align " + row)
        pair(targets(40.0, 13.0), 0.72, "beside " + row)
        before = read()
        pair(targets(13.3, 13.0), 0.84, "swivel " + row, wait=0.16)
        pair(targets(40.0, 13.0), 0.64, "withdraw " + row)
        pair(targets(40.0, 49.0), 0.76, "clear " + row)
        turn = abs((read() - before + 180.0) % 360.0 - 180.0)[:, 1]
        if (turn < 5.0).any():
            return names[int(np.argmin(turn))]
        return None

    def play_once(self, p):
        p.look("bearings")
        for row in ("Near", "Far"):
            fault = self.inspect_row(p, row)
            if fault is not None:
                break
        else:
            raise RuntimeError("No seized bearing observed")
        arm = "L" if fault.endswith("Left") else "R"
        p.home("R" if arm == "L" else "L", t=2.32)
        x, y, z = p.pose("Tag")[:3, 3]
        p.move(arm, [x, y, 119.0], gap=81.0, linear=True, t=2.28, tag="service tag")
        p.move(arm, [x, y, z + 10.4], linear=True, t=1.44, wait=0.28, tag="edges")
        p.grip(arm, 73.45, t=0.48, wait=0.24, tag="grip tag")
        p.move(arm, [x, y, 117.0], linear=True, t=1.64, wait=0.2, tag="raise tag")
        if p.pose("Tag")[2, 3] < 99.0:
            raise RuntimeError("Tag slipped during pickup")
        fork = p.pose("Dolly/Fork" + fault)
        dest = p.pose("Dolly/Deck")
        dest[:3, 3] = fork[:3, 3] + dest[:3, :3] @ [-11.0, 0.0, -1.0]
        p.guide(arm, "Tag", dest, [0.0, 0.0, 73.0], 2.28, "over caster")
        p.guide(arm, "Tag", dest, [0.0, 0.0, 1.6], 1.48, "lower tag")
        p.grip(arm, 87.0, t=0.44, wait=0.2, tag="marked")
        p.move(arm, dest[:3, 3] + [0.0, 0.0, 82.0], linear=True, t=1.36, tag="clear tag")
        p.home(arm, t=2.4)
