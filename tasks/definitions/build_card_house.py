"""Read through the glare and build a two-storey house from five loose blocks."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import TransferLimits, WorkstationConfig, arrange, corner_motion_mm, tilt_deg

LOWER = ("Blue", "Gold")
UPPER = ("Jade", "Lilac")
WALLS = LOWER + UPPER


class HouseLimits(TransferLimits):
    offset_mm: float = Field(gt=0, lt=5)
    yaw_deg: float = Field(gt=0, lt=45)


class HouseConfig(WorkstationConfig):
    assets = {"Board": "house_board", "Blue": "house_blue_wall",
              "Gold": "house_gold_wall", "Jade": "house_jade_wall",
              "Lilac": "house_lilac_wall", "Roof": "house_roof"}
    wall_range_mm: tuple[PositiveFloat, PositiveFloat]
    roof_range_mm: tuple[PositiveFloat, PositiveFloat]
    success: HouseLimits


def layout(seed):
    return (sample_choice(seed, "house.left", LOWER),
            sample_choice(seed, "house.upstairs", UPPER),
            sample_choice(seed, "house.chimney", ("Left", "Right")),
            sample_choice(seed, "house.supply", LOWER),
            sample_choice(seed, "house.windows", UPPER),
            sample_choice(seed, "house.roof", (-1, 1)))


class BuildCardHouse(BaseTask):
    Config = HouseConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        lower, upper, chimney, first, second, side = layout(seed)
        board = self.objects["Board"]
        select_variant(board, "Design", lower + upper + chimney)
        self._targets = {}
        self._supports = {k: ("Board",) for k in LOWER}
        for k in WALLS:
            slot = "Left" if k in (lower, upper) else "Right"
            self._targets[k] = local_frame(board, ("Upper" if k in UPPER else "") + slot)
            if k in UPPER:
                below = next(w for w in LOWER if (w == lower) == (k == upper))
                self._supports[k] = (below,)
        self._supports["Roof"] = UPPER
        self._targets["Roof"] = local_frame(board, "Gable")
        if chimney == "Right":
            self._targets["Roof"][:3, :2] *= -1

        # Each pair independently swaps sides. Bound every displacement to
        # its own clear picking area without moving the lamp or the card.
        for k in self._supports:
            prim, spec = self.objects[k], self.config.objects[k]
            limits = self.config.wall_range_mm if k in WALLS else self.config.roof_range_mm
            dx, dy = sample_xy(seed, "house." + k, *limits)
            positive = side > 0 if k == "Roof" else k in (first, second)
            if positive != (spec.position[1] > 0):
                dy -= 2000 * spec.position[1]
            arrange(prim, spec, dx_mm=dx, dy_mm=dy)
            report_contacts(prim)

    def _reset(self, simulation):
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        self._start = {k: body_pose(b) for k, b in self._bodies.items()}
        self._contacts = {k: Contacts(simulation, "/World/"+k, *("/World/"+s for s in supports))
                          for k, supports in self._supports.items()}
        self._lifted = set()
        self._bearing = set()
        self._failure = None
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values())

    def play_once(self, p):
        """Read the card, build each floor in turn, then orient the chimney."""
        p.look("build plan")
        targets = self._targets
        moves = []
        for floor in (LOWER, UPPER):
            walls = sorted(floor, key=lambda name: -p.pose(name)[1, 3])
            moves.extend(zip(("L", "R"), walls))
        side = "L" if p.pose("Roof")[1, 3] > 0 else "R"
        moves.append((side, "Roof"))

        # Look from the free side of the board, so neither descending wrist
        # obscures the windows. Change sides while one arm retracts and the
        # other approaches. No extra swing if it also picks up the roof.
        p.look("first wall")
        for (arm, name), (following, _) in zip(moves, moves[1:]):
            destination = p.fixture("Board", targets[name])
            view = None if following == arm else ("turn left" if following == "L" else "turn right")
            self._place_block(p, arm, name, destination[:3, 3], 36, 22, view=view)
        roof = p.fixture("Board", targets["Roof"])
        turn = p.pose("Roof")[:2, 0] @ roof[:2, 0] < 0
        self._place_block(p, side, "Roof", roof[:3, 3], 44, 20, turn=turn)
        p.look("verify left" if side == "L" else "verify right")

    @staticmethod
    def _place_block(p, arm, name, destination, width, depth, *, turn=False, view=None):
        # Close on the two X faces. The 10 mm space between the walls stays free
        # during placement and the chimney sits well outside the gable grip.
        yaw = -90 if arm == "L" else 90
        if turn:
            yaw = -yaw
        x, y, z = p.pose(name)[:3, 3]
        dx, dy, surface = destination
        opening = width + 10
        # Lifting a wall to 114 mm leaves its underside 8 mm above a
        # completed second storey and keeps cross-board moves within reach.
        high = 134 if name == "Roof" else 114
        p.move(arm, (x, y, high), yaw, opening, t=2.28, tag=name + " approach")
        p.move(arm, (x, y, z + depth), yaw, linear=True, t=1.04, tag=name + " align")
        p.grip(arm, width - 4.2, tag=name + " grasp")
        p.move(arm, (x, y, high), yaw, linear=True, t=1.04, tag=name + " lift")
        if name == "Roof":
            # Swing clear of the raised card stand before crossing the deck.
            p.move(arm, (dx, y, high), yaw, linear=True, t=0.96, tag="Roof clear stand")
        travel = 1.96 if name == "Roof" else 1.36
        if turn:
            # A waypoint at zero yaw chooses the half-turn within wrist limits.
            p.move(arm, (dx, y / 2, high), 0, linear=True, t=1.44, tag="Roof turn")
            yaw = -yaw
            travel = 1.44
        p.move(arm, (dx, dy, high), yaw, linear=True, t=travel, tag=name + " over target")
        # The wrist deflects under load. Measure the block after stopping just
        # above its seat, then level the underside and leave a small release gap.
        p.move(arm, (dx, dy, surface + depth + 3.6), yaw, linear=True,
               t=1.2, wait=.2, tag=name + " above seat")
        block = np.eye(4)
        block[:3, 3] = destination
        if turn:
            block[:2, :2] *= -1
        p.guide(arm, name, block, (0., 0., .22), .64, name + " lower")
        # Ease the pinch before retracting the fingers past the rounded edges.
        p.grip(arm, width + .12, t=.4, wait=.16, tag=name + " ease grip")
        p.grip(arm, opening, t=.32, wait=.2, tag=name + " release")
        p.move(arm, (dx, dy, high), yaw, linear=True, t=0.92, tag=name + " withdraw")
        if view:
            p.look(view)
        p.home(arm, t=1.96, tag=name + " clear")

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(b) for k, b in self._bodies.items()}
        board = poses["Board"]
        shift = corner_motion_mm(board, self._start["Board"], (204, 188, 75))
        if shift > limits.station_motion_mm:
            self._failure = "board_moved"

        metrics, seated, released, loaded = {}, set(), set(), set()
        for k, sensor in self._contacts.items():
            contact = sensor.read(limits.contact_n)
            if contact.pinched and 1000*(poses[k][2, 3]-self._start[k][2, 3]) >= limits.lift_mm:
                self._lifted.add(k)
            if contact.released:
                released.add(k)
            # A single wall cannot carry the roof. Require both positive loads
            # in the same physics step, even if the centre of the roof is correct.
            bearing = contact.support @ board[:3, 2] >= limits.support_n
            if bearing.all():
                loaded.add(k)
            elif bearing.any():
                # A live, one-sided load overrides an earlier two-sided one.
                self._bearing.discard(k)

            delta = np.linalg.solve(board @ self._targets[k], poses[k])
            x, y, z = delta[:3, 3]*1000
            offset = float(np.hypot(x, y))
            yaw = abs(float(np.degrees(np.arctan2(delta[1, 0], delta[0, 0]))))
            if k in WALLS:
                yaw = min(yaw, 180-yaw)  # Painted on both faces, unlike the chimney.
            if (offset <= limits.offset_mm and abs(z) <= limits.height_mm and
                    tilt_deg(delta) <= limits.tilt_deg and yaw <= limits.yaw_deg):
                seated.add(k)
            metrics[k.lower()+"_offset_mm"] = offset
            metrics[k.lower()+"_yaw_deg"] = yaw

        # PhysX can put each wall to sleep before the next piece is placed.
        # Retain only real bearing on the same released, aligned support stack.
        self._bearing = (self._bearing | loaded) & seated & released
        # A sleeping block may retain its contact evidence only while the
        # entire load path below it remains seated and free of the fingers.
        for k in UPPER:
            if not self._bearing.issuperset(self._supports[k]):
                self._bearing.discard(k)
        if not self._bearing.issuperset(UPPER):
            self._bearing.discard("Roof")
        ready = len(self._lifted) == len(self._bearing) == len(self._supports)
        seconds = self._release.update(placed=ready, contact=ready)
        metrics.update(seated=len(seated), lifted=len(self._lifted), supported=len(self._bearing),
                       roof_on_both_walls="Roof" in self._bearing, released=len(released) == len(self._supports),
                       board_motion_mm=shift, stable_seconds=seconds)
        return Outcome(not self._failure and seconds >= limits.stable_s, metrics, self._failure)
