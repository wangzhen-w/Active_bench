"""Match two concealed numbers with one oriented, released domino."""

from itertools import permutations, product

import numpy as np
from pydantic import PositiveFloat, field_validator
from scipy.spatial.transform import Rotation

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Config, Cue, Outcome, StableRelease, TaskConfig
from tasks.core.base_task import body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts

SLOTS = ("TileA", "TileB", "TileC", "TileD")
PAIRS = tuple(product((1, 4), (2, 5)))
ORDERS = tuple(permutations(PAIRS))
TILE_MM = np.array([80., 40., 16.])


class Success(Config):
    lift_mm: PositiveFloat
    contact_n: PositiveFloat
    support_n: PositiveFloat
    gap_mm: tuple[PositiveFloat, PositiveFloat]
    height_mm: PositiveFloat
    rotation_deg: PositiveFloat
    board_motion_mm: PositiveFloat
    other_tile_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat

    @field_validator("gap_mm")
    @classmethod
    def fits(cls, size):
        if np.any(size < TILE_MM[:2]):
            raise ValueError("The gap must fit an 80 x 40 mm tile")
        return size


class DominoConfig(TaskConfig):
    success: Success

    @field_validator("objects")
    @classmethod
    def required_objects(cls, objects):
        if set(objects) != {"Board", *SLOTS}:
            raise ValueError("Expected Board and four dominoes named TileA through TileD")
        return objects

    @field_validator("cue")
    @classmethod
    def both_ends(cls, cue: Cue):
        if cue.paths and (not cue.require_all or len(cue.paths) != 2):
            raise ValueError("Measure both ends independently")
        return cue


def layout(seed):
    pair = sample_choice(seed, "domino.pair", PAIRS)
    reverse = sample_choice(seed, "domino.reverse", (False, True))
    order = sample_choice(seed, "domino.order", ORDERS)
    yaws = [sample_choice(seed, f"domino.yaw.{i}", (-90, 90)) for i in range(len(SLOTS))]
    return pair, reverse, order, yaws


def placement(gap, tile, limits):
    relative = np.linalg.inv(gap) @ tile
    offset = 1000 * relative[:3, 3]
    angle = float(np.degrees(Rotation.from_matrix(relative[:3, :3]).magnitude()))
    span = np.abs(relative[:2, :3]) @ TILE_MM
    inside = np.all(2 * np.abs(offset[:2]) + span <= limits.gap_mm)
    seated = bool(inside and abs(offset[2]) <= limits.height_mm and angle <= limits.rotation_deg)
    return seated, dict(x_mm=float(offset[0]), y_mm=float(offset[1]), height_mm=float(offset[2]), rotation_deg=angle)


def _corners(width, depth):
    return np.array([(x/2000, y/2000, 0., 1.) for x, y in product((-width, width), (-depth, depth))]).T


BOARD_CORNERS = _corners(292, 82)
TILE_CORNERS = _corners(*TILE_MM[:2])


def _motion_mm(current, start, corners):
    # Corner travel captures both translation and rotation about the centre.
    return float(1000 * np.linalg.norm((current-start) @ corners, axis=0).max())


class CompleteDominoChain(BaseTask):
    Config = DominoConfig

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        pair, reverse, order, yaws = layout(seed)
        self.ends = pair[::-1] if reverse else pair
        self.slot = SLOTS[order.index(pair)]
        board = self.objects["Board"]
        select_variant(board, "Near", self.ends[0])
        select_variant(board, "Far", self.ends[1])
        self._gap = local_frame(board, "Gap")
        if reverse:
            self._gap = self._gap @ np.diag([-1., -1., 1., 1.])
        for slot, numbers, yaw in zip(SLOTS, order, yaws):
            tile = self.objects[slot]
            select_variant(tile, "First", numbers[0])
            select_variant(tile, "Second", numbers[1])
            UsdGeom.XformCommonAPI(tile).SetRotate(Gf.Vec3f(0, 0, yaw + self.config.objects[slot].yaw))
            report_contacts(tile)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._board = bodies["/World/Board"]
        self._board_start = body_pose(self._board)
        self._tile = bodies["/World/" + self.slot]
        self._start_z = body_pose(self._tile)[2, 3]
        others = [bodies["/World/" + slot] for slot in SLOTS if slot != self.slot]
        self._others = [(body, body_pose(body)) for body in others]
        self._contacts = Contacts(simulation, "/World/" + self.slot, "/World/Board")
        self._lifted = False
        self._failure = None
        self._release = StableRelease(simulation, self.config.success, self._board, self._tile)

    def play_once(self, p):
        """Read both ends of the chain before choosing and orienting a tile."""
        p.look("right pips")
        p.look("left pips")
        p.look("read candidates")
        gap = p.fixture("Board", self._gap)
        tile = p.pose(self.slot)
        x, y, _ = tile[:3, 3]
        dx, dy, _ = gap[:3, 3]
        side = "L" if y > 0 else "R"
        # Close on the two long edges. The gripper is symmetric, so the wrist
        # can make a half-turn from either end of its range without regrasping.
        yaw = -90 if side == "L" else 90
        turn = tile[:2, 0] @ gap[:2, 0] < 0
        if turn:
            yaw = -yaw
        p.move(side, (x, y, 93), yaw, gap=54, t=2.52, tag="select tile")
        p.move(side, (x, y, 18.25), yaw, t=0.92, wait=0.20, linear=True, tag="descend")
        p.grip(side, 35.64, t=0.48, wait=0.20, tag="grasp")
        p.move(side, (x, y, 102), yaw, t=1.16, wait=0.20, linear=True, tag="lift")
        if turn:
            p.move(side, (x, 0.5 * y, 102), 0, t=1.32, linear=True, tag="turn")
            yaw = -yaw
        p.move(side, (dx, dy, 102), yaw, t=1.64, linear=True, tag="over board")
        # Correct small slip in the pads before entering the narrow gap.
        held = p.pose(self.slot)
        target = np.array([dx, dy, 102]) + gap[:3, 3] - held[:3, 3]
        target[2] += 1.0
        p.move(side, target, yaw, t=1.28, wait=0.20, linear=True, tag="lower tile")
        p.grip(side, 54, t=0.48, tag="release")
        p.move(side, (dx, dy, 102), yaw, t=1.0, linear=True, tag="clear")
        p.home(side, t=2.56)

    def _evaluate(self):
        limits = self.config.success
        board, tile = body_pose(self._board), body_pose(self._tile)
        board_mm = _motion_mm(board, self._board_start, BOARD_CORNERS)
        other_mm = max(_motion_mm(body_pose(b), start, TILE_CORNERS) for b, start in self._others)
        if board_mm > limits.board_motion_mm:
            self._failure = "board_moved"
        elif other_mm > limits.other_tile_motion_mm:
            self._failure = "other_tile_moved"

        seated, metrics = placement(board @ self._gap, tile, limits)
        contact = self._contacts.read(limits.contact_n)
        if contact.pinched and tile[2, 3] > self._start_z + .001 * limits.lift_mm:
            self._lifted = True
        elapsed = self._release.update(placed=self._lifted and contact.released and seated,
                                       contact=float(contact.support[0, 2]) >= limits.support_n)
        metrics.update(ends=f"{self.ends[0]}-{self.ends[1]}", slot=self.slot, board_motion_mm=board_mm,
                       other_motion_mm=other_mm, lifted=self._lifted, seated=seated, released=contact.released,
                       supported=self._release.supported, stable_seconds=elapsed)
        return Outcome(self._failure is None and elapsed >= limits.stable_s, metrics, self._failure)
