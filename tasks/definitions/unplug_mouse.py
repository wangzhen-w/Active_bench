"""Follow the motion of a wired mouse through crossed USB leads."""

from itertools import permutations

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.base_task import LayoutKey, select_variant
from tasks.core.cable_surface import attach_cable_surfaces
from tasks.core.contact_sensors import Contacts
from tasks.core.settling import settle_bodies
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm
from tasks.definitions.insert_usb import Insertion, rear_labels


class Limits(Config):
    depth_mm: tuple[PositiveFloat, PositiveFloat]
    lateral_mm: PositiveFloat
    vertical_mm: PositiveFloat
    rotation_deg: PositiveFloat
    station_motion_mm: PositiveFloat
    clearance_mm: PositiveFloat
    settle_mm: PositiveFloat
    contact_n: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class DesktopConfig(WorkstationConfig):
    assets = {"Desk": "wired_desktop"}
    success: Limits


def connections(seed):
    """Device at each physical bay, independent of the printed port numbers."""
    return "".join(sample_choice(seed, "usb.connections", permutations("MKW")))


def desktop_offset(seed):
    return sample_xy(seed, "desktop", 7., 11.)


CABLES = ("Lead0", "Lead1", "Lead2", "CasePower", "ScreenPower", "Video")


class UnplugMouse(BaseTask):
    Config = DesktopConfig

    @staticmethod
    def layout_key(seed):
        return LayoutKey(connections(seed), rear_labels(seed), (desktop_offset(seed),))

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        desk = self.objects["Desk"]
        x, y = desktop_offset(seed)
        arrange(desk, self.config.objects["Desk"], dx_mm=x, dy_mm=y,
                yaw_deg=sample_uniform(seed, "desktop.yaw", -1.8, 1.8))
        self.order = connections(seed)
        self.mouse = self.order.index("M")
        select_variant(desk, "connections", self.order)
        pc = desk.GetChild("PC")
        labels = rear_labels(seed)
        select_variant(pc, "wiring", "ports_" + "".join(labels))
        self._mouths = [local_frame(pc, "Port"+key) for key in labels]
        plug = desk.GetChild("Plug0")
        self._tip = local_frame(plug, "Tip")
        self._foot = local_frame(plug, "GripCentre")
        self._foot[2, 3] -= .0042
        for i in range(3):
            report_contacts(desk.GetChild(f"Plug{i}"))

    def settle(self, simulation, steps):
        # Circular sections can twist around their own axis without moving the wire.
        cables = tuple("/World/Desk/"+name+"_" for name in CABLES)
        tracking = {path: 0. for path in simulation.scene.rigid_objects if path.startswith(cables)}
        tiles = {name + "_": .03 if name.startswith("Lead") else .039 for name in CABLES}
        attach_cable_surfaces(simulation, self.objects["Desk"], tiles, jacket="Jacket", direction=1)
        settle_bodies(simulation, 2 * steps, tracking, tolerance_mm=.145, timeout_s=15.)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._pc = bodies["/World/Desk/PC"]
        self._start = body_pose(self._pc)
        self._plugs = [bodies[f"/World/Desk/Plug{i}"] for i in range(3)]
        self._contact = Contacts(simulation, f"/World/Desk/Plug{self.mouse}", "/World/Table/tabletop")
        self._stable = StableRelease(simulation, self.config.success, self._pc)
        self._rest = None
        self._held = False
        self._failure = None

    def _evaluate(self):
        limits = self.config.success
        pc = body_pose(self._pc)
        # The fitted front panel and downturned video connector each add 19 mm.
        motion = corner_motion_mm(pc, self._start, (178., 120., 140.))
        mouths = [pc @ frame for frame in self._mouths]
        plugs = [body_pose(body) for body in self._plugs]
        tips = [pose @ self._tip for pose in plugs]
        seats = [Insertion.measure(mouth, tip) for mouth, tip in zip(mouths, tips)]
        others = [s for i, s in enumerate(seats) if i != self.mouse]
        if not all(s.seated(limits) for s in others):
            self._failure = "wrong_plug"
        elif motion > limits.station_motion_mm:
            self._failure = "case_moved"

        tip = tips[self.mouse][:3, 3]
        clearance = min(np.linalg.norm(tip-mouth[:3, 3]) for mouth in mouths)*1000
        contact = self._contact.read(limits.contact_n)
        clear = clearance >= limits.clearance_mm
        # Test the plug's whole envelope over the settling interval. A pinched
        # plug does not carry evidence of support into a later free fall.
        foot = plugs[self.mouse] @ self._foot
        if (self._rest is None or self._held != contact.pinched
                or corner_motion_mm(foot, self._rest, (56., 16., 8.4)) > limits.settle_mm):
            self._rest = foot
            self._held = contact.pinched
            still = False
        else:
            still = True
        placed = still and clear and not self._failure and (contact.released or contact.pinched)
        support = contact.pinched or contact.support[0, 2] >= limits.contact_n
        elapsed = self._stable.update(placed=placed, contact=support)
        metrics = dict(connections=self.order, case_motion_mm=motion, clearance_mm=float(clearance),
                       depth_mm=seats[self.mouse].depth_mm, other_depth_mm=min(s.depth_mm for s in others),
                       clear=bool(clear), pinched=contact.pinched, stable_seconds=elapsed)
        return Outcome(elapsed >= limits.stable_s, metrics, self._failure)

    @staticmethod
    def _leads(p):
        """Project the first tabletop run of each lead into the head camera."""
        lens = p.chains["C"].fk(p.current("C"))
        # A hanging length can swing when its neighbour brushes it. Follow
        # the bends on the desk where the pull straightens the slack.
        points = np.array([[p.pose(f"Desk/Lead{i}_{j:02}")[:3, 3] for j in range(10, 20)]
                           for i in range(3)])
        local = (points-lens[:3, 3]) @ lens[:3, :3]
        return local[..., :2] / -local[..., 2:3]

    def play_once(self, p):
        mouse = p.pose("Desk/Mouse")
        rot = mouse[:3, :3] @ p.vertical(0.)
        centre = mouse[:3, 3] + [0., 0., 17.]
        p.move("R", centre+[0., 0., 86.], rot=rot, gap=72., t=2.16, tag="above mouse")
        p.move("R", centre, rot=rot, t=1.08, linear=True, tag="lower to mouse")
        p.grip("R", 60.2, t=.48, tag="hold mouse")

        p.look("watch leads")
        before = self._leads(p)
        # Each route has different slack. Stop as soon as one bend
        # responds instead of pulling a taut lead against its socket.
        probe = centre.copy()
        for phase in ("take up slack", "slide mouse", "draw a little further"):
            probe += np.array([-22., -31., 0.])
            p.move("R", probe, rot=rot, t=.72, wait=.12, linear=True, tag=phase)
            motion = np.linalg.norm(self._leads(p)-before, axis=2).mean(axis=1)
            if motion.max() >= .04:  # about twelve pixels in the head image
                break
        p.hold(.24, "trace lead")
        bay = int(motion.argmax())
        p.grip("R", 71., t=.44, tag="release mouse")
        p.move("R", probe+[0., 0., 86.], rot=rot, t=1.08, linear=True, tag="clear mouse")
        p.home("R", t=1.92)
        p.look("inspect plugs")
        self._extract(p, bay)
        p.look("check sockets")

    @staticmethod
    def _extract(p, bay):
        basis = p.pose("Desk/PC")[:3, :3]

        def grasp_point():
            plug = p.pose(f"Desk/Plug{bay}")
            return plug[:3, 3] + 4.6*plug[:3, 0] + 9.1*basis[:, 2]

        def downward(degrees):
            return basis @ p.rotation("y", degrees) @ p.vertical(0.)

        # Grasp the ribs just behind the moulded logo. The wrist leans
        # over the lid while both pads stay clear of the panel and shield.
        centre = grasp_point()
        p.move("L", centre+[0., 0., 91.], rot=downward(-33.), gap=19.2, t=2.52, tag="above plug")
        p.move("L", centre+[0., 0., 30.], rot=downward(-20.), t=1.2, linear=True, tag="align with back")
        p.move("L", centre, rot=downward(-12.7), t=.64, linear=True, tag="straddle housing")
        # Pull straight until the shield clears the socket. On a slip the
        # pads close past the 15.6 mm ribs. Re-centre on the housing before
        # applying a little more preload, without lifting the adjacent leads.
        for retry, gap in enumerate((10.8, 9.5)):
            if retry:
                p.grip("L", 19.2, t=.28, tag="release ribs")
                basis = p.pose("Desk/PC")[:3, :3]
                centre = grasp_point()
                p.move("L", centre, rot=downward(-12.7), t=.4, linear=True, tag="realign")
            p.grip("L", gap, t=.44, tag="grip housing")
            p.move("L", centre+18.*basis[:, 0], rot=downward(-12.7), t=.12, linear=True, tag="unplug")
            if np.abs(p.fingers("L")).sum() >= 14.:
                break
        else:
            p.grip("L", 19.2, t=.28, tag="let go")
            return
        p.move("L", centre+basis @ [34., 0., 25.], rot=downward(-23.), t=.76, linear=True, tag="separate plug")
        # Clear the row sideways before coming up. Going straight up with
        # crossed leads can hook a neighbouring loop around the strain relief.
        case = p.pose("Desk/PC")[:3, 3]
        p.move("L", case+basis @ [119., -73., 146.], rot=downward(-25.), t=.84, linear=True, tag="clear leads")
        p.move("L", case+basis @ [44., -99., 180.], rot=downward(-26.), t=.8, linear=True, tag="over corner")
        rest = case + basis @ [-116., -180., 23.]
        p.move("L", (*rest[:2], 180.), rot=downward(-22.), t=1.0, linear=True, tag="aside")
        p.move("L", rest, rot=downward(-11.), t=1.64, linear=True, tag="lower plug")
        p.grip("L", 27., t=.44, wait=.4, tag="release plug")
        p.move("L", rest+[0., 0., 138.], rot=downward(-25.), t=1.6, linear=True, tag="clear plug")
        if retry:
            # Leave the elbow clear of the returning camera even on a
            # second pull, when there is less time to park the arm.
            home = np.r_[p.chains["L"].home, 0.]
            p.joint("L", .7*p.current("L") + .3*home, t=.72, tag="draw back")
        else:
            p.home("L", t=2.4)
