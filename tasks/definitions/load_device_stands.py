"""Distribute two loads between two identical-looking spring-backed stands."""

import numpy as np
from pydantic import PositiveFloat
from scipy.spatial.transform import Rotation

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

STANDS = ("Left", "Right")
HEIGHTS = {"Tablet": 154.0, "Phone": 148.0}
NEUTRAL = -25.0


class StandLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    centre_mm: PositiveFloat
    alignment_deg: PositiveFloat
    station_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class StandConfig(WorkstationConfig):
    assets = {
        "Left": "folding_stand",
        "Right": "folding_stand",
        "Phone": "meeting_phone",
        "Tablet": "meeting_tablet",
        "Rack": "device_rack",
    }
    success: StandLimits


def weak_stand(seed):
    return sample_choice(seed, "stand.wear", STANDS)


def lean(frame):
    return float(np.degrees(np.arctan2(frame[0, 2], frame[2, 2])))


def seated(device, shelf, height, limits):
    relative = np.linalg.solve(shelf, device)
    bottom = relative[:3, 3] * 1000.0 - height * 0.5 * relative[:3, 2]
    # The toe at 18 mm, rear pad at 4 mm and the thickness of the glass bound the bottom.
    return bool(
        7.3 < bottom[0] < 14.8
        and abs(bottom[1]) < limits.centre_mm
        and -1.0 < bottom[2] < 3.0
        and abs(lean(device) - NEUTRAL) < limits.alignment_deg
        and abs(lean(shelf) - NEUTRAL) < limits.alignment_deg
        and np.diag(relative[:3, :3]).min() > np.cos(np.radians(limits.alignment_deg))
        and device[1, 1] > np.cos(np.radians(limits.alignment_deg))
    )


class LoadDeviceStands(BaseTask):
    Config = StandConfig

    @staticmethod
    def layout_key(seed):
        stands = sample_xy(seed, "stand.desk", 6.0, 8.0)
        rack = sample_xy(seed, "stand.rack", 7.0, 10.0)
        return LayoutKey(setting="desk", variant=weak_stand(seed), offsets_mm=(stands, rack))

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom, UsdPhysics

        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        stands, rack = layout.offsets_mm
        for name, prim in self.objects.items():
            dx, dy = stands if name in STANDS else rack
            spec = self.config.objects[name]
            arrange(prim, spec, dx_mm=dx, dy_mm=dy)
            if name in HEIGHTS:
                # The configured point is the centre of the slot, at its floor.
                pose = UsdGeom.XformCommonAPI(prim)
                axis = Rotation.from_euler("y", NEUTRAL, degrees=True).as_matrix()[:, 2]
                offset = axis * (HEIGHTS[name] * 0.5 + 0.32) + [0.18 + dx, dy, 0.0]
                pose.SetTranslate(Gf.Vec3d(*(np.asarray(spec.position) + 0.001 * offset)))
                pose.SetRotate(Gf.Vec3f(0.0, NEUTRAL, 0.0))
                report_contacts(prim)
            if name in STANDS:
                report_contacts(prim.GetChild("Back"))
                report_contacts(prim.GetChild("Base"))
        hinge = self.objects[layout.variant].GetChild("Tilt")
        UsdPhysics.DriveAPI.Get(hinge, "angular").GetMaxForceAttr().Set(0.09)

    def _reset(self, simulation):
        rigid = simulation.scene.rigid_objects
        shelves = ["/World/" + name + "/Back" for name in STANDS]
        self._backs = [rigid[k] for k in shelves]
        self._bases = [rigid["/World/" + name + "/Base"] for name in STANDS]
        self._start = [body_pose(b) for b in self._bases]
        self._stand_contacts = [
            (Contacts(simulation, path), Contacts(simulation, "/World/" + name + "/Base"))
            for path, name in zip(shelves, STANDS)
        ]
        self._devices = {key: rigid["/World/" + key] for key in HEIGHTS}
        self._hands = {key: Contacts(simulation, "/World/" + key, *shelves) for key in HEIGHTS}
        self._holds = {
            key: [
                StableRelease(simulation, self.config.success, body, s, b)
                for s, b in zip(self._backs, self._bases)
            ]
            for key, body in self._devices.items()
        }

    def _evaluate(self):
        limits = self.config.success
        backs = [body_pose(b) for b in self._backs]
        # A hand on the second stand must not erase support evidence for a sleeping first device.
        free = [all(s.read(limits.contact_n).released for s in pair) for pair in self._stand_contacts]
        shift = max(
            corner_motion_mm(body_pose(b), p, [178.0, 110.0, 37.0])
            for b, p in zip(self._bases, self._start)
        )
        metrics = {name + "_deg": round(lean(p), 2) for name, p in zip(STANDS, backs)}
        valid = shift < limits.station_motion_mm
        devices = {name: body_pose(obj) for name, obj in self._devices.items()}
        forces = {name: s.read(limits.contact_n) for name, s in self._hands.items()}
        timers = {}
        for name, device in devices.items():
            f = forces[name]
            times = []
            for j, back in enumerate(backs):
                ok = seated(device, back, HEIGHTS[name], limits)
                times.append(
                    self._holds[name][j].update(
                        placed=valid and free[j] and f.released and ok,
                        contact=f.support[j, 2] > limits.support_n,
                    )
                )
            timers[name] = times
            metrics[name + "_on"] = STANDS[np.argmax(times)] if max(times) > 0 else ""
            metrics[name + "_deg"] = round(lean(device), 2)
        duration = max(min(timers["Tablet"][i], timers["Phone"][1 - i]) for i in (0, 1))
        metrics.update(
            stable_s=duration,
            shift_mm=round(float(shift), 2),
            released=all(free) and all(f.released for f in forces.values()),
        )
        return Outcome(bool(duration >= limits.stable_s), metrics)

    def play_once(self, p):
        p.look("hinges")
        side = self.place_device(p, "Tablet", "R", "Right")
        self.place_device(p, "Phone", "L", "Left" if side == "Right" else "Right")
        p.hold(0.8, "check both")

    @staticmethod
    def place_device(p, item, hand, side):
        """Unload slowly with the fingers still around the tablet in case the hinge gives way."""
        angle = 90.0 if hand == "R" else -90.0
        height = HEIGHTS[item]

        def device():
            return p.pose(item)

        def back():
            return p.pose(side + "/Back")

        def hand_over(margin, gap, t, tag, first=False):
            frame = device()
            ref = frame[:3, 3] + (height * 0.5 + margin) * frame[:3, 2]
            p.move(
                hand,
                ref,
                yaw=angle,
                rot=frame[:3, :3] @ p.vertical(angle),
                gap=gap,
                t=t,
                linear=not first,
                tag=tag,
            )

        def guide(offset, t, tag):
            p.guide(hand, item, back(), np.array(offset) + [0.0, 0.0, height * 0.5], t, tag)

        def place():
            guide([28.0, 0.0, 24.0], 1.68, "carry " + item)
            guide([10.5, 0.0, 18.0], 0.72, "over shelf")
            guide([10.5, 0.0, 0.85], 0.76, "seat " + item)

        hand_over(25.0, 22.0, 2.52, "over " + item, True)
        hand_over(-17.0, 22.0, 1.08, "straddle " + item)
        p.grip(hand, 2.2, t=0.52, wait=0.24, tag="grip " + item)
        frame = device()
        p.guide(hand, item, frame, [0.0, 0.0, 53.0], 1.28, "lift " + item)
        place()
        if item == "Tablet":
            p.grip(hand, 44.0, t=0.88, wait=0.48, tag="test load")
            if lean(back()) < NEUTRAL - 2.5:
                hand_over(-17.0, 23.0, 0.52, "catch")
                p.grip(hand, 2.2, t=0.48, wait=0.16, tag="recover")
                guide([11.0, 0.0, 25.0], 0.8, "unload")
                guide([37.0, 0.0, 25.0], 0.72, "past stop")
                side = "Left"
                place()
        p.grip(hand, 28.0, t=0.48, wait=0.32, tag="release " + item)
        hand_over(21.0, 23.0, 0.96, "clear " + item)
        # Clear the top and side edges before rotating the wrist back home.
        sign = -1.0 if hand == "R" else 1.0
        if hand != side[0]:
            p.move(
                hand,
                [-251.0, 0.0, 205.0],
                rot=p.rotation("y", -33.0) @ p.vertical(angle),
                yaw=angle,
                t=0.96,
                linear=True,
                tag="clear neighbour",
            )
        p.move(
            hand,
            [-245.0, sign * 156.0, 212.0],
            rot=p.rotation("y", -32.0) @ p.vertical(angle),
            yaw=angle,
            t=1.9,
            linear=True,
            tag="withdraw " + item,
        )
        p.home(hand, t=2.24)
        return side
