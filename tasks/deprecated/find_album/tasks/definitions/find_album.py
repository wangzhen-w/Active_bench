"""Browse a CD file and load the requested disc into the open player."""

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
    local_frame,
    report_contacts,
    select_variant,
)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

SLEEVES = tuple(f"Sleeve{i}" for i in range(10))
DISCS = tuple(f"Disc{i}" for i in range(10))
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
    player_motion_mm: PositiveFloat
    center_mm: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: PositiveFloat
    support_n: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class AlbumConfig(WorkstationConfig):
    assets = {
        "Bin": "cd_browser",
        "Player": "cd_player",
        **dict.fromkeys(SLEEVES, "cd_sleeve"),
        **dict.fromkeys(DISCS, "compact_disc"),
    }
    success: AlbumLimits


def lowest(frame):
    half = np.abs(frame[2, :3]) @ [5.2, 70.9, 62.5]
    return float(frame[2, 3] - half)


def shelved(others):
    """Check the bottom edge and facing of every sleeve, even with the stack split in two."""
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


def in_pocket(pose):
    """The disc can spin inside its own sleeve. It cannot leave it or turn face down."""
    return bool(pose[0, 0] > 0.999 and np.all(np.abs(pose[:3, 3]) < [1.1, 1.0, 2.0]))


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
        for sleeve, disc, artist in zip(SLEEVES, DISCS, self._inventory):
            select_variant(self.objects[sleeve], "sleeve", artist)
            select_variant(self.objects[disc], "label", artist)
            for name in (sleeve, disc):
                UsdGeom.XformCommonAPI(self.objects[name]).SetRotate(Gf.Vec3f(0.0, 18.8, 0.0))
            report_contacts(self.objects[disc])
        self._seat = local_frame(self.objects["Player"], "Seat")

    def _reset(self, simulation):
        rigid = simulation.scene.rigid_objects
        self._bin = rigid["/World/Bin"]
        self._player = rigid["/World/Player"]
        self._start = body_pose(self._bin)
        self._player_start = body_pose(self._player)
        self._sleeves = [rigid["/World/" + name] for name in SLEEVES]
        self._discs = [rigid["/World/" + name] for name in DISCS]
        self._target = self._inventory.index("MIRA")
        self._hand = Contacts(simulation, "/World/" + DISCS[self._target], "/World/Player")
        self._rest = StableRelease(
            simulation, self.config.success, self._bin, self._player, *self._sleeves, *self._discs
        )
        self._lifted = False

    def _evaluate(self):
        limits = self.config.success
        frame, player = body_pose(self._bin), body_pose(self._player)
        transform = np.linalg.inv(frame)
        sleeves = [transform @ body_pose(b) for b in self._sleeves]
        discs = [transform @ body_pose(b) for b in self._discs]
        for pose in (*sleeves, *discs):
            pose[:3, 3] *= 1000.0
        in_order = shelved(sleeves) and all(
            in_pocket(np.linalg.solve(sleeve, disc))
            for i, (sleeve, disc) in enumerate(zip(sleeves, discs)) if i != self._target
        )
        moved = corner_motion_mm(frame, self._start, (274.0, 164.0, 107.0))
        # The origin is the centre of the housing. The drawer extends
        # forwards to -265 mm, so centre the bounding box on the assembly.
        bbox = np.eye(4)
        bbox[0, 3] = -0.0775
        shift = corner_motion_mm(player @ bbox, self._player_start @ bbox, (375.0, 228.0, 133.0))
        hand = self._hand.read(limits.contact_n)
        # The bottom of a tilted circular disc must clear the top of the file.
        target = discs[self._target]
        radius_z = 60.0 * np.linalg.norm(target[2, 1:3]) + 0.6 * abs(target[2, 0])
        if hand.pinched and target[2, 3] - radius_z > 107.0 + limits.margin_mm:
            self._lifted = True

        seat = player @ self._seat
        disc = np.linalg.solve(seat, body_pose(self._discs[self._target]))
        offset = float(1000 * np.linalg.norm(disc[:2, 3]))
        height = float(1000 * disc[2, 3])
        label_up = bool(disc[2, 0] >= np.cos(np.radians(limits.tilt_deg)))
        seated = label_up and offset <= limits.center_mm and abs(height - 0.6) <= limits.height_mm
        ready = (
            self._lifted
            and seated
            and hand.released
            and in_order
            and moved <= limits.bin_motion_mm
            and shift <= limits.player_motion_mm
        )
        support = float(hand.support[0] @ seat[:3, 2])
        rest = self._rest.update(placed=ready, contact=support >= limits.support_n)
        return Outcome(
            rest >= limits.stable_s,
            dict(
                in_order=in_order,
                lifted=self._lifted,
                label_up=label_up,
                offset_mm=round(offset, 2),
                height_mm=round(height, 2),
                seated=seated,
                released=hand.released,
                supported=self._rest.supported,
                bin_shift_mm=round(moved, 2),
                player_shift_mm=round(shift, 2),
                stable_s=rest,
            ),
        )

    def play_once(self, p):
        """Use the exposed cover at each split to decide which half to search."""
        p.look("alphabet")
        low, high = 1, len(SLEEVES) - 2
        current = 0
        for j in range(4):
            if low > high:
                raise RuntimeError("Shelf order lost")
            wanted = (low + high + 1) // 2
            self.flip(p, current, wanted, first=j == 0)
            poses = [p.pose(name) for name in SLEEVES]
            current = opening(poses)
            if current == 0:
                raise RuntimeError("No sleeve exposed")
            # Move aside before inspecting the new name.
            p.move(
                "R",
                [-110.0, -303.0, 184.0],
                yaw=90.0,
                rot=p.rotation("y", -29.0) @ p.vertical(90.0),
                t=1.28,
                linear=True,
                wait=0.48,
                tag="read " + str(j),
            )
            label = self.objects[SLEEVES[current]].GetVariantSet("sleeve").GetVariantSelection()
            if label == "MIRA":
                # Tilt that sleeve forward to expose the rim of the CD.
                self.flip(p, current, current + 1)
                self.load(p, current)
                return
            if label < "MIRA":
                low = max(low, current + 1)
            else:
                high = min(high, current - 1)
        raise RuntimeError("Could not expose requested cover")

    @staticmethod
    def flip(p, current, wanted, first=False):
        forward = wanted > current
        name = SLEEVES[wanted - 1 if forward else wanted]
        pose = p.pose(name)
        top = pose[:3, 3] + 62.5 * pose[:3, 2]
        foot = pose[:3, 3] - 62.5 * pose[:3, 2]
        rot = p.rotation("y", -25.0) @ p.vertical(90.0)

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
        press(top + [sign * 8.5, -36.0, 36.0], 2.4 if first else 1.28, "over row", first)
        press(top + [sign * 8.5, -36.0, -6.0], 0.8, "meet rim")
        press([foot[0] + sign * 27.0, top[1] - 36.0, 128.0], 0.6, "start turn")
        press([foot[0] - sign * 13.0, top[1] - 36.0, 127.0], 0.72, "to vertical")
        press([foot[0] - sign * 38.0, top[1] - 36.0, 121.0], 0.56, "seat")
        press([foot[0] - sign * 38.0, top[1] - 36.0, 163.0], 0.76, "clear")
        p.hold(0.32, "split row")

    def load(self, p, index):
        """Pinch the exposed rim, slide out along the pocket, then lower label up."""
        name = DISCS[index]
        sleeve = p.pose(SLEEVES[index])
        axis = sleeve[:3, 2]
        angle = np.degrees(np.arctan2(axis[0], axis[2]))
        rot = p.rotation("y", angle) @ p.vertical(90.0)
        top = p.pose(name)[:3, 3] + axis * 60
        p.move("R", top + axis * 30, yaw=90, rot=rot, gap=8, t=1.2, linear=True, tag="over CD")
        p.move("R", top + axis * 4.5, yaw=90, rot=rot, t=0.84, linear=True, tag="engage rim")
        p.grip("R", 0, t=0.36, wait=0.2, tag="pinch disc")
        p.look("tray")
        p.move("R", top + axis * 146, yaw=90, rot=rot, t=1.96, linear=True, tag="extract")
        if not self._lifted:
            raise RuntimeError("Disc did not clear the sleeve under pinch")

        seat = p.fixture("Player", self._seat)
        turn = np.degrees(np.arctan2(seat[1, 0], seat[0, 0]))
        flat = seat[:3, :3] @ p.rotation("y", -90) @ p.vertical(90)
        # Rotate the disc gradually as it clears the file and approaches the angled drawer.
        clear = p.rotation("z", turn * 0.36) @ p.rotation("y", -44) @ p.vertical(90)
        tilt = p.rotation("z", turn * 0.76) @ p.rotation("y", -67) @ p.vertical(90)
        above = seat[:3, 3] + seat[:3, :3] @ [-64, 0, 43]
        p.move("R", [-123, -10, 224], yaw=90, rot=clear, t=1.52, linear=True, tag="clear file")
        p.move("R", [8, 97, 176], yaw=90, rot=tilt, t=1.84, linear=True, tag="turn label up")
        p.move("R", above, yaw=90, rot=flat, t=2.10, linear=True, tag="over tray")

        # Correct any tilt acquired during extraction, leaving the disc free
        # to spin about its normal. The target frame has +X pointing up.
        goal = seat.copy()
        goal[:3, 0] = seat[:3, 2]
        edge = np.cross(goal[:3, 0], p.pose(name)[:3, 1])
        goal[:3, 2] = edge / np.linalg.norm(edge)
        goal[:3, 1] = np.cross(goal[:3, 2], goal[:3, 0])
        p.guide("R", name, goal, (1.35, 0, 0), 1.12, "seat disc")
        p.grip("R", 8, t=0.4, wait=0.24, tag="release disc")
        tcp = p.chains["R"].fk(p.current("R")[:6])
        # Back out through the finger cutout before lifting above the lip.
        back = tcp[:3, 3] - 27 * seat[:3, 0]
        high = tcp[:3, 3] - 31 * seat[:3, 0] + (0, 0, 66)
        p.move("R", back, yaw=90, rot=tcp[:3, :3], t=0.68, linear=True, tag="clear tray")
        p.move("R", high, yaw=90, rot=flat, t=1.1, linear=True, tag="lift hand")
        p.home("R", t=2.56)
