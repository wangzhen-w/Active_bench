"""Deliver a single sign blank without confusing total thickness with piece thickness."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm


def layout(seed):
    return sample_choice(seed, "acrylic.solid", ("Left", "Right"))


class BlankLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    flat_deg: PositiveFloat
    tray_motion_mm: PositiveFloat
    height_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class BlankConfig(WorkstationConfig):
    assets = {
        "Mat": "cutting_mat",
        "Tray": "engraving_tray",
        "Blank": "acrylic_blank/6",
        "Lower": "acrylic_blank/3",
        "Upper": "acrylic_blank/3",
    }
    success: BlankLimits


def within(relative, thickness, half_size):
    """Contain the entire projection, including the corners and any tilt."""
    extent = np.abs(relative[:2, :3]) @ [60.0, 37.5, 0.5 * thickness]
    return bool((1000.0 * np.abs(relative[:2, 3]) + extent <= half_size).all())


def bedded(relative, limits):
    return (
        within(relative, 6.0, [74.5, 60.0])
        and abs(relative[2, 2]) > np.cos(np.radians(limits.flat_deg))
        and abs(1000.0 * relative[2, 3] - 11.0) < limits.height_mm
    )


def exposed_layer(before, after):
    """Positive evidence requires a moving edge and a second edge left behind."""
    moved = after[1] - before[1]
    separated = after[1] - after[0]
    return moved > 7.0 and separated > 5.0


class SelectAcrylicSheet(BaseTask):
    Config = BlankConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        specs = self.config.objects
        for name in ("Mat", "Tray"):
            dx, dy = sample_xy(seed, "acrylic." + name, 5.0, 10.0)
            arrange(self.objects[name], specs[name], dx_mm=dx, dy_mm=dy)
        for side, sign in (("Left", 1), ("Right", -1)):
            dx, dy = sample_xy(seed, "acrylic." + side, 5.0, 14.0)
            for name in ("Blank",) if layout(seed) == side else ("Lower", "Upper"):
                arrange(
                    self.objects[name],
                    specs[name],
                    dx_mm=dx,
                    dy_mm=109.0 * sign + dy - 1000.0 * specs[name].position[1],
                )
        for prim in self.objects.values():
            report_contacts(prim)

    def _reset(self, simulation):
        self._bodies = {k: simulation.scene.rigid_objects["/World/" + k] for k in self.objects}
        self._sensors = {
            name: Contacts(simulation, "/World/" + name, "/World/Tray")
            for name in ("Blank", "Lower", "Upper")
        }
        self._tray = body_pose(self._bodies["Tray"])
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())

    def _evaluate(self):
        limits = self.config.success
        pose = {name: body_pose(body) for name, body in self._bodies.items()}
        contact = {name: sensor.read(limits.contact_n) for name, sensor in self._sensors.items()}
        relative = np.linalg.solve(pose["Tray"], pose["Blank"])
        target = bedded(relative, limits)
        on_mat = True
        for name in ("Lower", "Upper"):
            r = np.linalg.solve(pose["Mat"], pose[name])
            on_mat &= (
                within(r, 3.0, [140.0, 200.0])
                and 4.5 < r[2, 3] * 1000.0 < 10.0
                and abs(r[2, 2]) > np.cos(np.radians(limits.flat_deg))
            )
        motion = corner_motion_mm(pose["Tray"], self._tray, [173.0, 135.0, 16.0])
        released = all(s.released for s in contact.values())
        placed = target and on_mat and motion < limits.tray_motion_mm and released
        rest = self._rest.update(placed=placed, contact=contact["Blank"].support[0, 2] > limits.support_n)
        return Outcome(
            bool(rest >= limits.stable_s),
            dict(
                blank_in_tray=bool(target),
                remainder=bool(on_mat),
                released=released,
                tray_shift_mm=float(motion),
                stable_s=rest,
            ),
        )

    @staticmethod
    def push_edge(p, arm, profile):
        """Touch the upper half of the edge, then return to the same wrist view."""
        x, _, y = profile

        def reach(offset, z, t, tag, wait=0.16):
            p.move(arm, [x + offset, y, z], linear=True, t=t, wait=wait, tag=tag + " " + arm)

        # The mat is 4 mm thick. The fingertips reach 12.57 mm below the TCP.
        reach(-79.0, 49.0, 0.56, "line up")
        reach(-79.0, 20.77, 0.76, "set height")
        reach(-41.0, 20.77, 0.92, "push")
        reach(-57.0, 49.0, 0.56, "check", wait=0.36)

    def play_once(self, p):
        """A single unsplit edge is inconclusive. Stop as soon as a second layer is exposed."""
        p.look("cut edges")

        def edges(sign):
            # Only compare the outer silhouette, even with multiple coincident pieces.
            xy = np.array([p.pose(n)[:2, 3] for n in ("Blank", "Lower", "Upper")])
            xy = xy[sign * xy[:, 1] > 0.0]
            return xy[:, 0].min(), xy[:, 0].max(), xy[:, 1].mean()

        signs = (1, -1)
        poses = [edges(s) for s in signs]
        arms = ("L", "R")
        start = {
            s: np.r_[p.chains[s].solve([a - 79.0, y, 78.0]), 0.02] for s, (a, b, y) in zip(arms, poses)
        }
        p.interpolate(start, t=2.5, wait=0.16, tag="above both")
        p.pair(*([a - 57.0, y, 49.0] for a, b, y in poses), t=0.8, tag="compare edges")
        for i in (1, 0):
            before = poses[i]
            self.push_edge(p, arms[i], before)
            poses[i] = edges(signs[i])
            if exposed_layer(before, poses[i]):
                split = i
                break
        else:
            raise RuntimeError("No second layer exposed")
        arm = arms[1 - split]
        p.home(arms[split], t=2.2)
        x, _, y = poses[1 - split]
        p.move(arm, [x, y, 47.0], gap=87.0, linear=True, t=1.28, tag="select one")
        p.move(arm, [x, y, 17.8], linear=True, t=0.8, wait=0.24, tag="meet edges")
        p.grip(arm, 72.6, t=0.4, wait=0.24, tag="edge grip")
        p.move(arm, [x, y, 49.0], linear=True, t=0.88, wait=0.24, tag="lift")
        dest = p.pose("Tray")
        p.guide(arm, "Blank", dest, [0.0, 0.0, 42.0], 2.0, "over liner")
        p.guide(arm, "Blank", dest, [0.0, 0.0, 12.2], 0.88, "lower")
        p.grip(arm, 86.0, t=0.48, wait=0.24, tag="set down")
        p.move(arm, dest[:3, 3] + [0.0, 0.0, 84.0], linear=True, t=0.96, tag="clear")
        p.home(arm, t=2.4)
