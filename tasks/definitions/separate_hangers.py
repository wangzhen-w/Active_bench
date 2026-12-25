"""Separate two unrestrained hangers. Check the whole frame, including the open hook."""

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
)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange


def layout(seed):
    return sample_choice(seed, "hangers.overlap", ("hooked", "resting", "free"))


class HangerLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    clearance_mm: PositiveFloat
    separation_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class HangerConfig(WorkstationConfig):
    assets = {"Orange": "child_hanger/orange", "Teal": "child_hanger/teal"}
    success: HangerLimits


def rails(prim):
    """Read centres of the rounded ends of all collision segments, in mm."""
    from pxr import UsdGeom

    ends = []
    for child in prim.GetChild("Collision").GetChildren():
        if child.IsA(UsdGeom.Capsule):
            model = UsdGeom.Capsule(child)
            matrix = np.asarray(model.GetLocalTransformation()).T
            half = 0.5 * model.GetHeightAttr().Get() * matrix[:3, 0]
            ends.extend(matrix[:3, 3] + np.array([-half, half]))
    return np.array(ends) * 1000.0


def limits_z(pose, vertices):
    vals = vertices @ pose[2, :3] + pose[2, 3]
    return float(vals.min() - 3.6), float(vals.max() + 3.6)


class SeparateHangers(BaseTask):
    Config = HangerConfig

    @staticmethod
    def layout_key(seed):
        dx, dy = sample_xy(seed, "hangers.position", 16.0, 12.0)
        sx, sy = sample_xy(seed, "hangers.crossing", 1.7, 1.9)
        return LayoutKey(setting=layout(seed), offsets_mm=((dx, dy), (dx + sx, dy + sy)))

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom

        super().setup(stage, seed=seed)
        orange, teal = self.objects["Orange"], self.objects["Teal"]
        key = self.layout_key(seed)
        (dx, dy), (sx, sy) = key.offsets_mm
        specs = self.config.objects
        angle, height = {"hooked": (-20.0, 14.0), "resting": (-20.0, 43.0), "free": (-8.0, 4.5)}[
            key.setting
        ]
        arrange(orange, specs["Orange"], dx_mm=dx, dy_mm=dy)
        UsdGeom.XformCommonAPI(orange).SetRotate(Gf.Vec3f(angle, 0.0, 0.0))
        base = specs["Teal"]
        self._surface = base.position[2] - 0.014
        spec = base.model_copy(update={"position": (*base.position[:2], self._surface + 0.001 * height)})
        arrange(teal, spec, dx_mm=sx, dy_mm=sy)
        self._vertices = rails(orange)
        self._bar = local_frame(orange, "Bar")
        report_contacts(orange)
        report_contacts(teal)

    def _reset(self, simulation):
        self._orange = simulation.scene.rigid_objects["/World/Orange"]
        self._teal = simulation.scene.rigid_objects["/World/Teal"]
        self._hand = Contacts(simulation, "/World/Orange", "/World/Teal")
        self._table = Contacts(simulation, "/World/Teal", "/World/Table/tabletop")
        self._rest = StableRelease(simulation, self.config.success, self._orange, self._teal)
        self._peak = 0.0
        self._supported = False

    def _evaluate(self):
        limits = self.config.success

        def height(body):
            current = body_pose(body)
            current[2, 3] = (current[2, 3] - self._surface) * 1000.0
            return limits_z(current, self._vertices)

        bottom, top = height(self._orange)
        other_low, other_high = height(self._teal)
        self._peak = max(self._peak, other_high)
        hand = self._hand.read(limits.contact_n)
        table = self._table.read(limits.contact_n)
        clear = bottom > limits.clearance_mm and bottom - other_high > limits.separation_mm
        # Sleeping rigid bodies stop reporting contact impulses. Drop remembered
        # support whenever the lowest point loses contact with the tabletop.
        self._supported = bool(
            abs(other_low) < 1.0 and (self._supported or table.support[0, 2] > limits.support_n)
        )
        lower = self._supported and table.released
        apart = np.linalg.norm(hand.support[0]) < limits.contact_n
        rest = self._rest.update(placed=hand.pinched and clear and lower and apart, contact=lower)
        return Outcome(
            bool(rest >= limits.stable_s),
            dict(
                orange_bottom_mm=round(bottom, 2),
                teal_top_mm=round(other_high, 2),
                teal_peak_mm=round(self._peak, 2),
                held=hand.pinched,
                table=bool(lower),
                stable_s=rest,
            ),
        )

    def play_once(self, p):
        p.look("crossing")
        frame = p.fixture("Orange", self._bar)
        contact = frame[:3, 3]
        yaw = np.degrees(np.arctan2(frame[1, 0], frame[0, 0]))
        grasp = contact + [0.0, 0.0, 10.35]
        p.move("R", grasp + [0.0, 0.0, 61.0], yaw=yaw, gap=25.0, t=2.4, tag="over bar")
        p.move("R", grasp, yaw=yaw, t=1.08, linear=True, wait=0.24, tag="align grip")
        p.grip("R", 4.8, t=0.48, wait=0.2, tag="grasp")

        def hold(xyz, t, tag):
            p.move("R", xyz, yaw=yaw, linear=True, t=t, wait=0.28, tag=tag)

        def follows():
            return limits_z(p.pose("Teal"), self._vertices)[1] > 12.0

        hold(grasp + [0.0, 0.0, 43.0], 1.08, "test lift")
        offset = 0.0
        if follows():
            offset = -60.0
            hold(grasp + [offset, 0.0, 39.0], 1.12, "slide clear")
            if follows():
                hold(grasp + [offset, 0.0, 19.0], 0.68, "lower again")
                offset = self.unhook(p, hold, grasp, offset)
        hold([min(grasp[0] + offset, -193.0), grasp[1], 171.0], 1.72, "offer")
        p.hold(0.68, "one hanger")

    @staticmethod
    def unhook(p, hold, grasp, offset):
        """Support the caught rail, shift it towards the opening, then slide the hook out."""
        a = p.pose("Teal")
        spot = a[:3, 3] + a[:3, :3] @ [-40.0, -83.0, 0.0]
        yaw = np.degrees(np.arctan2(-a[1, 0], -a[0, 0]))
        line = spot + [0.0, 0.0, 9.1]

        def left(dz, tag, t=0.72, dx=0):
            p.move("L", line + [dx, 0, dz], yaw=yaw, t=t, linear=True, tag=tag, wait=0.22)

        p.move("L", line + [0.0, 0.0, 54.0], gap=28.0, yaw=yaw, t=2.68, tag="brace")
        left(0.0, "support")
        p.grip("L", 4.65, t=0.44, wait=0.24, tag="grasp teal")
        hold(grasp + [offset - 8.0, 0.0, 19.0], 0.6, "to gap")
        left(35.0, "cross", t=1.08)
        left(45.0, "raise more", t=0.64, dx=15.0)
        hold(grasp + [offset - 45.0, 0.0, 19.0], 1.2, "through mouth")
        left(0.0, "rest", t=1.3, dx=26.0)
        p.grip("L", 26.0, t=0.48, tag="release")
        left(70.0, "clear", t=1.1, dx=26.0)
        p.home("L", t=2.64)
        return offset - 45.0
