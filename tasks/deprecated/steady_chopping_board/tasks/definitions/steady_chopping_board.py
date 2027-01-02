"""Find the unloaded foot of a kitchen board with the thin blade of an offset spatula."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


class Limits(Config):
    contact_n: PositiveFloat
    load_n: PositiveFloat
    height_mm: PositiveFloat
    edge_tolerance_mm: PositiveFloat
    motion_mm: PositiveFloat
    tilt_deg: PositiveFloat
    stable_s: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat


class BoardConfig(WorkstationConfig):
    assets = {"Board": "chopping_block", "Spatula": "offset_spatula", "Shim": "board_shim"}
    success: Limits


def layout(seed):
    offsets = tuple(sample_xy(seed, key, x, y) for key, x, y in (
        ("cutting", 8., 9.), ("offset", 15., 12.), ("shim", 16., 12.)))
    return LayoutKey("front", sample_choice(seed, "front.pad", range(2)), offsets)


def reactions(points, pads, normal_forces):
    """Sum the vertical support at each physical pad. Ignore the rim and body."""
    loads = np.zeros(4)
    for site, load in zip(points, normal_forces, strict=True):
        if -.002 < site[2] < .005:
            match = np.max(abs(pads-site[:2]), axis=1) < .014
            loads[match] += load
    return loads


def covers_foot(relative, limits):
    """Project the short rubber pad into the plane of the shim's flat surface."""
    # The Flat frame is at x=62 mm. The handle ends at 14 and the taper starts at 78.
    centre = relative[:3, :3].T @ (np.array([0., 0., 3.2]) - 1000.*relative[:3, 3])
    half = 12. * np.abs(relative[:2, :2]).sum(axis=0)
    extent = np.abs(centre[:2] - (-16., 0.)) + half
    return bool(np.all(extent <= np.array([32., 15.5]) + limits.edge_tolerance_mm)
                and abs(centre[2]) < limits.height_mm and tilt_deg(relative) < 2.)


class SteadyChoppingBoard(BaseTask):
    Config = BoardConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        key = layout(seed)
        self._short = key.variant
        board = self.objects["Board"]
        select_variant(board, "Feet", key.variant)
        for k, (x, y) in zip(("Board", "Spatula", "Shim"), key.offsets_mm, strict=True):
            arrange(self.objects[k], self.config.objects[k], dx_mm=x, dy_mm=y)
            report_contacts(self.objects[k])
        self._feet = [local_frame(board, f"Foot{i}{j}") for i in range(2) for j in range(2)]
        self._pads = np.array([m[:2, 3] for m in self._feet])
        self._edge = local_frame(self.objects["Spatula"], "Edge")
        self._flat = local_frame(self.objects["Shim"], "Flat")

    def _reset(self, simulation):
        self._dt = simulation.settings.dt
        self._body = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        self._start = {k: body_pose(b) for k, b in self._body.items()}
        self._contacts = {k: Contacts(simulation, "/World/"+k) for k in ("Board", "Spatula")}
        self._contacts["Shim"] = Contacts(simulation, "/World/Shim", "/World/Table/tabletop")
        self._support = simulation.context.physics_sim_view.create_rigid_contact_view(
            "/World/Board", filter_patterns=["/World/Table/tabletop", "/World/Shim"], max_contact_data_count=96)
        self._stable = StableRelease(simulation, self.config.success, *self._body.values(), speed_window_s=.08)
        self._picked = False
        self._failure = None
        self._loads_at_rest = (0., 0.)
        self._loaded_pose = None

    def _loads(self, board):
        force, points, normals, _, counts, starts = self._support.get_contact_data(dt=self._dt)
        loads = []
        for j in range(2):
            start, count = int(starts[0, j]), int(counts[0, j])
            sl = slice(start, start+count)
            pos = (points[sl].cpu().numpy()-board[:3, 3]) @ board[:3, :3]
            fz = np.abs((force[sl, 0]*normals[sl, 2]).cpu().numpy())
            loads.append(reactions(pos, self._pads, fz))
        return loads

    def _evaluate(self):
        limits = self.config.success
        board, shim, blade = (body_pose(self._body[k]) for k in ("Board", "Shim", "Spatula"))
        motion = corner_motion_mm(board, self._start["Board"], (194., 274., 55.))
        if motion > limits.motion_mm:
            self._failure = "board_displaced"
        contacts = {k: view.read(limits.contact_n) for k, view in self._contacts.items()}
        if contacts["Shim"].pinched and shim[2, 3]-self._start["Shim"][2, 3] > .012:
            self._picked = True
        relative = np.linalg.solve(board @ self._feet[self._short], shim @ self._flat)
        offset = 1000*np.linalg.norm(relative[:2, 3])
        height = 1000*relative[2, 3]
        fitted = covers_foot(relative, limits)
        table, packing = self._loads(board)
        firm = (min(np.delete(table, self._short)) > limits.load_n and packing[self._short] > limits.load_n
                and contacts["Shim"].support[0, 2] > limits.load_n)
        released = all(view.released for view in contacts.values())
        stored = corner_motion_mm(blade, self._start["Spatula"], (180., 28., 39.)) < 25.
        flat = tilt_deg(board) < limits.tilt_deg
        # A sleeping assembly can stop reporting forces. Three live feet or a
        # change of pose invalidates its last verified four-point support.
        if firm:
            self._loaded_pose = board, shim
        elif self._loaded_pose is not None:
            last_board, last_shim = self._loaded_pose
            if (max(table.max(), packing.max()) > limits.contact_n
                    or corner_motion_mm(board, last_board, (194., 274., 55.)) > .2
                    or corner_motion_mm(shim, last_shim, (108., 31., 38.)) > .2):
                self._loaded_pose = None
        placed = fitted and released and stored and flat and self._loaded_pose is not None
        stable = self._stable.update(placed=placed, contact=firm)
        if firm or not self._stable.supported:
            self._loads_at_rest = float(packing[self._short]), float(min(np.delete(table, self._short)))
        metrics = dict(placed=bool(fitted), lifted=self._picked, packed_load_n=self._loads_at_rest[0],
                       other_min_n=self._loads_at_rest[1], offset_mm=float(offset),
                       height_mm=float(height), released=released, spatula_back=stored, motion_mm=motion,
                       supported=self._stable.supported, stable_seconds=stable)
        return Outcome(not self._failure and stable >= limits.stable_s, metrics, self._failure)

    def _try_blade(self, p, seat, index, name):
        """Advance gently and stop as soon as the leading edge stops moving."""
        p.guide("R", "Spatula", seat, [-128., 0., 22.], 1.48, "line up "+name)
        p.guide("R", "Spatula", seat, [-128., 0., 1.], .7, "lower blade")
        start = p.chains["R"].fk(p.current("R")[:6])
        def insertion():
            x = p.fixture("Spatula", self._edge)[0, 3]
            return x-p.fixture("Board", self._feet[index])[0, 3]

        # Read travel against the foot itself so a nudge to the board cannot
        # be mistaken for the blade entering a gap.
        tip = insertion()
        for i in range(81):
            goal = start[:3, 3]+[.71*(i+1), 0., 0.]
            now = p.current("R")
            q = p.chains["R"].solve(goal, seed=now[:6], rot=start[:3, :3], continuous=True)
            p.step(R=np.r_[q, now[6]])
            x = insertion()
            if x-tip < .46 and i > 3:
                break
            tip = x
        p.hold(.44, name)
        depth = insertion()
        p.move("R", start[:3, 3], rot=start[:3, :3], linear=True, t=.84, tag="withdraw")
        return depth

    def play_once(self, p):
        counter = p.pose("Spatula")
        feet = [p.fixture("Board", f) for f in self._feet[:2]]
        for seat in feet:
            seat[:3, :3] = np.eye(3)
            seat[2, 3] = 0.
        rot = p.rotation("y", -20.) @ p.vertical(0)
        p.look("find spatula")
        p.pick("R", "Spatula", [-13, 0., 26.], rot, 44., 19., 132., lift_view="first foot")
        # Bring the low blade around the overhanging edge before descending.
        p.guide("R", "Spatula", counter, [-87., 0., 52.], 1.04, "clear board edge")
        right = self._try_blade(p, feet[0], 0, "check right")
        p.look("second foot")
        left = self._try_blade(p, feet[1], 1, "check left")
        target = feet[int(left > right)]
        p.look("take shim")
        p.guide("R", "Spatula", feet[1], [-120., 0., 56.], .92, "raise blade")
        p.guide("R", "Spatula", counter, [-37., 0., 71.], 2.96, "return blade")
        p.guide("R", "Spatula", counter, [0., 0., 1.6], 1.12, "put back")
        p.grip("R", 44., tag="release spatula")
        p.move("R", counter[:3, 3]+[-13., 0., 136.], rot=rot, linear=True, t=1.12)
        p.home("R", t=2.5)
        rot = p.rotation("y", -26.) @ p.vertical(0)
        p.pick("L", "Shim", [0., 0., 24.], rot, 46., 19., 126., lift_view="fit shim")
        p.guide("L", "Shim", target, [-131., 0., 79.], 2.76, "ahead of foot")
        p.guide("L", "Shim", target, [-131., 0., .36], 1.1, "meet counter")
        p.guide("L", "Shim", target, [-62., 0., .12], 1.88, "pack foot")
        p.grip("L", 44., tag="let go")
        p.move("L", target[:3, 3]+[-62., 0., 133.], rot=rot, linear=True, t=1.12)
        p.home("L", t=2.5)
        p.hold(.48, "four supports")
