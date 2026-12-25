"""Browse a sorted crate. Cases move solely by gravity, contact and friction."""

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
    select_variant,
)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

CASES = tuple("Case" + str(i) for i in range(10))
BEFORE = ("ARLO", "BEX", "COAST", "DOVE", "ECHO", "FERN", "JUN", "KITE")
AFTER = ("NORTH", "PIER", "REEF", "SAWA", "TIDE")


def stock(seed):
    """Keep the outside covers and fill level constant. Only the interior inventory varies."""
    index = sample_choice(seed, "albums.before", range(3, 8))

    def pick(names, count):
        keys = {n: sample_choice(seed, "shelf." + n, range(512)) for n in names}
        return sorted(sorted(names, key=keys.get)[:count])

    return ("ALBA", *pick(BEFORE, index - 1), "MIRA", *pick(AFTER, 8 - index), "VALE")


class AlbumLimits(Config):
    contact_n: PositiveFloat
    margin_mm: PositiveFloat
    bin_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class AlbumConfig(WorkstationConfig):
    assets = {"Bin": "cd_browser", **dict.fromkeys(CASES, "jewel_case")}
    success: AlbumLimits


def lowest(frame):
    half = np.abs(frame[2, :3]) @ [5.2, 70.9, 62.5]
    return float(frame[2, 3] - half)


def shelved(others):
    """Check the bottom edge and facing of every case, even with the stack split in two."""
    prev = -np.inf
    for frame in others:
        bottom = frame[:3, 3] - 62.5 * frame[:3, 2]
        if not (
            frame[0, 0] > 0.38
            and frame[2, 2] > 0.38
            and abs(bottom[0]) < 102.0
            and abs(bottom[1]) < 7.0
            and 9.4 < lowest(frame) < 15.0
            and bottom[0] > prev + 5.0
        ):
            return False
        prev = bottom[0]
    return True


def opening(positions):
    """Locate the exposed face from gaps between upper edges, in physical row order."""
    gaps = np.diff([pose[0, 3] + 62.5 * pose[0, 2] for pose in positions])
    return int(np.argmax(gaps)) + 1 if gaps.max() > 34.0 else 0


class FindAlbum(BaseTask):
    Config = AlbumConfig

    @staticmethod
    def layout_key(seed):
        offset = sample_xy(seed, "albums.box", 7.0, 16.0)
        return LayoutKey(setting="bin", variant=stock(seed), offsets_mm=(offset,))

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        key = self.layout_key(seed)
        self._inventory = key.variant
        dx, dy = key.offsets_mm[0]
        for name, prim in self.objects.items():
            arrange(prim, self.config.objects[name], dx_mm=dx, dy_mm=dy)
        for name, artist in zip(CASES, self._inventory):
            case = self.objects[name]
            select_variant(case, "sleeve", artist)
            UsdGeom.XformCommonAPI(case).SetRotate(Gf.Vec3f(0.0, 18.8, 0.0))
            report_contacts(case)

    def _reset(self, simulation):
        rigid = simulation.scene.rigid_objects
        self._bin = rigid["/World/Bin"]
        self._start = body_pose(self._bin)
        self._bodies = [rigid["/World/" + name] for name in CASES]
        self._target = self._inventory.index("MIRA")
        self._hand = Contacts(simulation, "/World/" + CASES[self._target], "/World/Bin")
        self._rest = StableRelease(simulation, self.config.success, self._bin, *self._bodies)

    def _evaluate(self):
        limits = self.config.success
        frame = body_pose(self._bin)
        transform = np.linalg.inv(frame)
        cases = [transform @ body_pose(b) for b in self._bodies]
        for M in cases:
            M[:3, 3] *= 1000.0
        target = cases.pop(self._target)
        floor = lowest(target)
        in_order = shelved(cases)
        moved = corner_motion_mm(frame, self._start, (274.0, 164.0, 107.0))
        hand = self._hand.read(limits.contact_n)
        clear = floor > 107.0 + limits.margin_mm and np.linalg.norm(hand.support[0]) < limits.contact_n
        ready = hand.pinched and clear and moved < limits.bin_motion_mm and in_order
        rest = self._rest.update(placed=ready, contact=hand.pinched)
        return Outcome(
            bool(rest >= limits.stable_s),
            dict(
                in_order=in_order,
                clear=bool(clear),
                grasped=hand.pinched,
                lowest_mm=round(floor, 2),
                bin_shift_mm=round(float(moved), 2),
                stable_s=rest,
            ),
        )

    def play_once(self, p):
        """Transcribe only the visible sleeve at the gap produced by the hand."""
        p.look("alphabet")
        low, high = 1, len(CASES) - 2
        current = 0
        for j in range(4):
            if low > high:
                raise RuntimeError("Shelf order lost")
            wanted = (low + high + 1) // 2
            self.flip(p, current, wanted, first=j == 0)
            poses = [p.pose(name) for name in CASES]
            current = opening(poses)
            if current == 0:
                raise RuntimeError("No sleeve exposed")
            # Move aside before inspecting the new name.
            p.move(
                "R",
                [-123.0, -215.0, 184.0],
                yaw=90.0,
                rot=p.rotation("y", -29.0) @ p.vertical(90.0),
                t=1.08,
                linear=True,
                wait=0.48,
                tag="read " + str(j),
            )
            label = self.objects[CASES[current]].GetVariantSet("sleeve").GetVariantSelection()
            if label == "MIRA":
                # File the target forwards, then straddle its top edge.
                self.flip(p, current, current + 1)
                self.grip(p, CASES[current])
                return
            if label < "MIRA":
                low = max(low, current + 1)
            else:
                high = min(high, current - 1)
        raise RuntimeError("Could not expose requested cover")

    @staticmethod
    def flip(p, current, wanted, first=False):
        forward = wanted > current
        name = CASES[wanted - 1 if forward else wanted]
        pose = p.pose(name)
        top = pose[:3, 3] + 62.5 * pose[:3, 2]
        foot = pose[:3, 3] - 62.5 * pose[:3, 2]
        angle = -25.0
        rot = p.rotation("y", angle) @ p.vertical(90.0)

        def press(point, t, tag, initial=False):
            p.move(
                "R",
                point - rot @ [0, 16.4, 12.57],
                yaw=90.0,
                rot=rot,
                gap=30.0,
                t=t,
                linear=not initial,
                tag=tag,
            )

        sign = 1 if forward else -1
        press(top + [sign * 8.5, -20.0, 36.0], 2.4 if first else 1.28, "over row", first)
        press(top + [sign * 8.5, -20.0, -6.0], 0.8, "meet rim")
        press([foot[0] + sign * 27.0, top[1] - 20.0, 128.0], 0.6, "start turn")
        press([foot[0] - sign * 13.0, top[1] - 20.0, 127.0], 0.72, "to vertical")
        press([foot[0] - sign * 38.0, top[1] - 20.0, 121.0], 0.56, "seat")
        press([foot[0] - sign * 38.0, top[1] - 20.0, 163.0], 0.76, "clear")
        p.hold(0.32, "split row")

    @staticmethod
    def grip(p, name):
        pose = p.pose(name)
        top = pose[:3, 3] + 62.5 * pose[:3, 2]
        angle = np.degrees(np.arctan2(pose[0, 2], pose[0, 0]))
        rot = p.rotation("y", angle) @ p.vertical(90.0)
        axis = pose[:3, 2]
        # Only the thin tips fit easily between jewel cases. Bias towards the open side.
        top = top + pose[:3, 0] * 0.55
        p.move("R", top + axis * 30.0, yaw=90.0, rot=rot, gap=12.0, t=1.45, linear=True, tag="over CD")
        p.move("R", top + axis * 7.65, yaw=90.0, rot=rot, t=1.16, linear=True, wait=0.24, tag="engage")
        p.grip("R", 7.4, t=0.52, wait=0.24, tag="grip album")
        p.move("R", top + axis * 55.0, yaw=90.0, rot=rot, t=1.12, linear=True, tag="extract")
        p.move(
            "R",
            top + axis * 145.0,
            yaw=90.0,
            rot=p.rotation("y", -40.0) @ p.vertical(90.0),
            t=1.72,
            linear=True,
            tag="offer",
        )
        p.hold(0.56, "show")
