"""Recover a lost remote from the shallow gap underneath a heavy stereo."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


def layout(seed):
    return (sample_choice(seed, "remote.depth_mm", (0, 11)),
            sample_choice(seed, "remote.offset_mm", (-64, 0, 64)),
            sample_choice(seed, "remote.handle_mm", (-13, 13)))


class RecoveryLimits(Config):
    contact_n: PositiveFloat
    pull_mm: PositiveFloat
    clear_mm: PositiveFloat
    tool_gap_mm: PositiveFloat
    support_n: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: float = Field(gt=0, lt=15)
    station_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class RecoveryConfig(WorkstationConfig):
    assets = {"Stereo": "desktop_stereo", "Remote": "stereo_remote", "Hook": "retrieval_hook"}
    success: RecoveryLimits


def clearance_mm(front_from_remote):
    """Distance from the whole remote to the stereo's front plane, including yaw."""
    x = 1000 * front_from_remote[0, 3]
    axis = front_from_remote[0, :3]
    return float(-x - np.abs(axis[:2]) @ [47., 19.5] - 19. * max(0., axis[2]))


def tool_gap_mm(remote_from_hook):
    """Planar separating gaps for the handle, shaft and return, preserving the open elbow."""
    rotation = remote_from_hook[:2, :2]
    origin = 1000 * remote_from_hook[:2, 3]
    axes = np.vstack([np.eye(2), rotation.T])
    extent = np.abs(axes) @ [47., 19.5]
    gaps = []
    for centre, half in [((0, 0), (44, 15)), ((176, 0), (132, 4)), ((312, 26), (4, 30))]:
        delta = origin + rotation @ centre
        gaps.append(np.max(np.abs(axes @ delta) - extent - np.abs(axes @ rotation) @ half))
    return float(min(gaps))


class RecoverRemote(BaseTask):
    Config = RecoveryConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        dx, dy, handle = layout(seed)
        specs = self.config.objects
        x, y = sample_xy(seed, "remote.stereo", 20, 28)
        rx, ry = sample_xy(seed, "remote.case", 4, 9)
        # The toe projects 316 mm forward. Even in the nearest layout it
        # must clear the stereo's front edge as the wrist lifts and returns.
        hx, hy = sample_xy(seed, "remote.hook", 14, 12)
        arrange(self.objects["Stereo"], specs["Stereo"], dx_mm=x, dy_mm=y)
        arrange(self.objects["Remote"], specs["Remote"], dx_mm=x+dx+rx, dy_mm=y+dy+ry)
        arrange(self.objects["Hook"], specs["Hook"], dx_mm=hx, dy_mm=handle+hy)
        self._front = local_frame(self.objects["Stereo"], "FrontEdge")
        self._face = local_frame(self.objects["Hook"], "PullFace")
        report_contacts(self.objects["Hook"])
        report_contacts(self.objects["Remote"])

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._stereo = bodies["/World/Stereo"]
        self._hook = bodies["/World/Hook"]
        self._remote = bodies["/World/Remote"]
        self._start = body_pose(self._stereo)
        self._frontmost = body_pose(self._remote)[0, 3]
        self._pulled = 0.
        self._failure = None
        self._tool = Contacts(simulation, "/World/Hook", "/World/Table/tabletop")
        self._target = Contacts(simulation, "/World/Remote", "/World/Hook", "/World/Table/tabletop")
        self._tool_rest = StableRelease(simulation, self.config.success, self._hook)
        self._remote_rest = StableRelease(simulation, self.config.success, self._remote, self._stereo)

    def play_once(self, p):
        """Find the gap, slide the crook beside the case and pull from behind."""
        tool = p.pose("Hook")
        toe = self._face[:3, 3] * 1000
        grip = tool[:3, 3] + [8., 0., 18.]
        high = grip + [0., 0., 66.]
        p.move("R", high, gap=46, t=2.48, tag="over handle")
        p.move("R", grip, linear=True, t=.96, tag="grip pads")
        p.grip("R", 26.6, t=.48, tag="hold hook")

        # Watch the handle until both jaws have purchase. Now sight along
        # the tabletop to choose the free path beside the remote.
        p.look("under the stereo")
        x, y, _ = p.pose("Remote")[:3, 3]
        p.move("R", grip + (0, 0, 13), linear=True, t=.56, tag="lift hook")

        # Re-measure the cantilevered tool after each move to compensate for droop.
        def guide(xyz, duration, tag):
            target = np.eye(4)
            target[:3, 3] = xyz
            p.guide("R", "Hook", target, (0, 0, 0), duration, tag)

        # Pass the 56 mm return alongside the 39 mm wide case with 12.5 mm to spare.
        beside = y - 88.
        behind = x + 47. + 14. - toe[0]
        aligned = y - toe[1]
        shift = p.pose("Stereo")[0, 3] - 1000*self.config.objects["Stereo"].position[0]
        guide((-298. + shift, beside, 3.), 1.76, "line up beside case")
        guide((behind, beside, 2.5), 1.84, "pass far end")
        guide((behind, aligned, 2.5), .92, "hook behind remote")
        p.look("watch recovery")
        # Brake before closing the last 3.5 mm so the hook takes up
        # the load without knocking the remote forward.
        guide((x + 50.5 - toe[0], aligned, 2.5), .48, "approach the case")
        guide((x + 47. - toe[0], aligned, 2.5), .52, "meet the case")
        # Bring the pull face 53 mm past the front edge, then back off 12 mm before lifting.
        guide((-328. + shift, aligned, 2.5), 2.88, "pull clear")
        guide((-316. + shift, aligned, 2.5), .44, "unhook")
        guide((-316. + shift, aligned, 41.), .76, "clear remote")
        guide((*tool[:2, 3], 41.), 1.64, "return tool")
        guide((*tool[:2, 3], 4.), .80, "lower hook")
        guide((*tool[:2, 3], .08), .48, "set down")
        p.grip("R", 46, wait=.2, tag="release hook")
        p.move("R", high, linear=True, t=.88, tag="withdraw")
        p.home("R", t=2.48)

    def _evaluate(self):
        limits = self.config.success
        stereo, remote, hook = map(body_pose, (self._stereo, self._remote, self._hook))
        shift = corner_motion_mm(stereo, self._start, (174, 416, 156))
        if shift > limits.station_motion_mm:
            self._failure = "stereo_moved"
        tool = self._tool.read(limits.contact_n)
        target = self._target.read(limits.contact_n)

        # Only credit new forward progress during a pull by the held tool. Repeated
        # short strokes over the same patch of table cannot accumulate distance.
        x = min(self._frontmost, remote[0, 3])
        if tool.pinched and target.released and target.support[0, 0] < -limits.contact_n:
            self._pulled += 1000 * (self._frontmost - x)
        self._frontmost = x

        front = stereo @ self._front
        clear = clearance_mm(np.linalg.solve(front, remote))
        gap = tool_gap_mm(np.linalg.solve(remote, hook))

        # The remote can already be asleep while the tool is being put back.
        # Keep independent support histories and require both releases to overlap.
        def on_table(obj):
            return (abs(1000 * (obj[2, 3] - self._start[2, 3])) <= limits.height_mm
                    and tilt_deg(obj) <= limits.tilt_deg)

        tool_s = self._tool_rest.update(placed=tool.released and on_table(hook),
                                        contact=tool.support[0, 2] >= limits.support_n)
        remote_s = self._remote_rest.update(placed=target.released and on_table(remote) and clear >= limits.clear_mm,
                                            contact=target.support[1, 2] >= limits.support_n)
        released = bool(tool.released and target.released and gap >= limits.tool_gap_mm)
        stable = min(tool_s, remote_s) if released else 0.
        metrics = dict(stereo_motion_mm=shift, pulled_mm=float(self._pulled), clearance_mm=clear,
                       tool_gap_mm=gap, released=released, tool_supported=self._tool_rest.supported,
                       remote_supported=self._remote_rest.supported, stable_seconds=stable)
        success = self._failure is None and stable >= limits.stable_s and self._pulled >= limits.pull_mm
        return Outcome(success, metrics, self._failure)
