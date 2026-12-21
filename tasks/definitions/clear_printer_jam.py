"""Release a folded label strip from the roller that still traps its backing."""

from itertools import product
from math import atan2, degrees, pi

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import (
    BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant,
)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm


class JamLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    open_deg: float = Field(gt=0, le=102)
    closed_deg: float = Field(gt=0, lt=5)
    lift_mm: float = Field(gt=31)
    station_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class PrinterConfig(WorkstationConfig):
    assets = {"Printer": "label_printer", "Cover": "label_printer_cover",
              "Paper": "jammed_labels", "Tray": "paper_scrap_tray"}
    success: JamLimits


def layout(seed):
    roller = sample_choice(seed, "printer.roller", ("infeed", "outfeed"))
    strip = sample_choice(seed, "printer.strip_mm", (-31, 31))
    tray = sample_choice(seed, "printer.tray_mm", (-206, 206))
    return roller, strip, tray


def _hinge(stage, printer, cover):
    from pxr import Gf, UsdPhysics

    joint = UsdPhysics.RevoluteJoint.Define(stage, cover.GetPath().AppendChild("Hinge"))
    joint.CreateBody0Rel().SetTargets([printer.GetPath()])
    joint.CreateBody1Rel().SetTargets([cover.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(*local_frame(printer, "Pivot")[:3, 3]))
    joint.CreateLocalPos1Attr(Gf.Vec3f(*local_frame(cover, "Pivot")[:3, 3]))
    joint.CreateAxisAttr("Y")
    joint.CreateLowerLimitAttr(0.)
    joint.CreateUpperLimitAttr(102.)
    joint.CreateCollisionEnabledAttr(False)
    bearing = UsdPhysics.DriveAPI.Apply(joint.GetPrim(), "angular")
    bearing.CreateTypeAttr("force")
    bearing.CreateDampingAttr(.06*pi/180)  # Viscous hinge drag in N m s/degree.


# Contact envelope in millimetres, including the low tongue and upper overhang.
DRAW_MM = 17.
LINER = tuple(product((-8., 43.), (-15.5, 15.5), (0., 3.)))
PAPER = np.asarray([(*point, 1000.) for point in (
    *LINER,
    *product((-9., 9.), (-19., 19.), (3., 44.)),
    *product((-44., 44.), (-19., 19.), (34., 40.)),
)]).T


def in_tray(paper_from_floor):
    """Accept either side up. All folds must be inside the 138 by 120 mm pocket."""
    x, y, z = (paper_from_floor @ PAPER)[:3]
    return bool(np.abs(x).max() <= 69.5 and np.abs(y).max() <= 60.5 and abs(z.min()) <= 1.2)


class ClearPrinterJam(BaseTask):
    Config = PrinterConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.roller, strip, tray = layout(seed)
        self._toward_roller = 1 if self.roller == "infeed" else -1
        specs = self.config.objects
        if specs["Printer"].position != specs["Cover"].position or specs["Printer"].yaw != specs["Cover"].yaw:
            raise ValueError("Printer and cover must share the closed pose")
        # Only the backing changes. The exposed fold, barcode and texture
        # retain the same pose for either jam at this strip location.
        paper = self.objects["Paper"]
        select_variant(paper, "roller", self.roller)
        x, y = sample_xy(seed, "printer.chassis", 16, 15)
        for key in ("Printer", "Cover"):
            arrange(self.objects[key], specs[key], dx_mm=x, dy_mm=y)
        # The folded stack can skew slightly within the feed guides. Both
        # edges of the backing must still fit between the rollers after a draw.
        skew = sample_uniform(seed, "printer.skew", -6., 6.)
        lateral = strip + sample_uniform(seed, "printer.margin", -15., 15.)
        arrange(paper, specs["Paper"], dx_mm=x, dy_mm=y+lateral, yaw_deg=skew)
        tx, ty = sample_xy(seed, "printer.bin", 25, 15)
        arrange(self.objects["Tray"], specs["Tray"], dx_mm=tx, dy_mm=tray+ty)
        printer, cover = self.objects["Printer"], self.objects["Cover"]
        _hinge(stage, printer, cover)
        self._pivot = local_frame(printer, "Pivot")
        self._tab = local_frame(cover, "Tab")
        self._deck = local_frame(printer, "Deck")
        self._floor = local_frame(self.objects["Tray"], "Floor")
        self._backing = local_frame(paper, "Backing")
        self._end = self._backing @ local_frame(paper, "End")
        for prim in self.objects.values():
            report_contacts(prim)

    def _reset(self, simulation):
        self._bodies = {name: simulation.scene.rigid_objects["/World/"+name] for name in self.objects}
        self._start = {name: body_pose(body) for name, body in self._bodies.items()}
        self._contacts = {name: Contacts(simulation, "/World/"+name) for name in ("Printer", "Cover", "Tray")}
        self._contacts["Paper"] = Contacts(simulation, "/World/Paper", "/World/Tray")
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._operated = self._opened = self._grasped = self._freed = self._extracted = self._supported = False
        self._draw = self._lift = 0.
        self._failure = None

    def play_once(self, p):
        """Inspect the underside of the fold, draw the liner flat and lift the scrap clear."""
        self._move_cover(p, 96.)
        tray = p.fixture("Tray", self._floor)
        side = "L" if tray[1, 3] > 0 else "R"
        # Look in from the side opposite the working hand. Rise just enough
        # to frame both the grip and the trapped end as the hand approaches.
        p.look("under rollers" if side == "R" else "under rollers right")
        paper = p.pose("Paper")
        end = p.fixture("Paper", self._end)
        printer = p.pose("Printer")
        axis = printer[:3, 0]
        trapped = np.sign(axis @ (end[:3, 3] - printer[:3, 3]))
        p.look("watch crease" if side == "R" else "watch crease right")
        yaw = degrees(atan2(paper[1, 0], paper[0, 0]))
        rot = p.rotation("z", yaw) @ p.rotation("y", -27) @ p.vertical(0)
        grip = paper[:3, 3] + (0, 0, 40) - 5 * rot[:, 2]
        p.move(side, grip + (0, 0, 70), rot=rot, gap=53, t=2.56, tag="above crease")
        p.move(side, grip, rot=rot, t=1.08, linear=True, tag="crease")
        p.grip(side, 36, t=.36, tag="pinch labels")
        # Centre both the long liner end and the opposite edge of the
        # accordion in the 58 mm throat, including the sampled skew.
        shifted = grip - axis * trapped * DRAW_MM
        p.move(side, shifted, rot=rot, linear=True, t=.84, tag="liner free")
        high = shifted + (0, 0, 78)
        p.move(side, high, rot=rot, linear=True, t=1.08, tag="paper clear")
        p.look("follow tray" if side == "R" else "follow tray right")
        above = np.array([*tray[:2, 3], high[2]])
        p.move(side, above, rot=rot, t=1.96, linear=True, tag="over scrap tray")
        seat = above + tray[:3, 3] - p.pose("Paper")[:3, 3]
        # Slow the last few millimetres so the liner settles on the tray
        # floor while supported between the pads, before releasing the grip.
        p.move(side, seat + (0, 0, 6), rot=rot, t=1.2, wait=0, linear=True, tag="inside tray")
        p.move(side, seat, rot=rot, t=.44, linear=True, tag="set down")
        p.grip(side, 53, t=.4, wait=.28, tag="release labels")
        p.move(side, above, rot=rot, t=1., linear=True, tag="empty hand")
        homes = {arm: np.r_[p.chains[arm].home, 0.] for arm in ("L", "R")}
        p.interpolate(homes, t=2.44, wait=.12, tag="hands clear")
        self._move_cover(p, 1.)

    def _move_cover(self, p, target):
        frame, cover = p.pose("Printer"), p.pose("Cover")
        relative = frame[:3, :3].T @ cover[:3, :3]
        angle = degrees(atan2(relative[0, 2], relative[2, 2]))
        opening = target > angle
        pivot = p.fixture("Printer", self._pivot)[:3, 3]
        tab = p.fixture("Cover", self._tab)[:3, 3]
        rot = p.rotation("y", -34.) @ p.vertical(0)
        grip = tab - 5 * rot[:, 2]
        # Descend vertically at the near edge so the wrist clears the
        # camera pedestal. Follow the lid almost to its stops before release.
        approach = (0 if opening else -16, 0, 34)
        p.move("R", grip + approach, rot=rot, gap=50., t=2.6, tag="approach cover")
        p.move("R", grip, rot=rot, t=1., linear=True, tag="at tab")
        p.grip("R", 31.5, t=.36, tag="grip tab")
        p.swing("R", pivot, target-angle, 3., "open cover" if opening else "close cover", swivel=True)
        p.grip("R", 50., t=.4, wait=.32, tag="release tab")
        above = pivot + p.rotation("y", target-angle) @ (tab-pivot) - 5 * rot[:, 2]
        retreat = (-40 if opening else 0, 0, 36)
        p.move("R", above + retreat, rot=rot, t=.92, linear=True, tag="clear cover")
        p.home("R", t=2.6)

    def _evaluate(self):
        limits = self.config.success
        poses = {name: body_pose(body) for name, body in self._bodies.items()}
        printer, tray, paper = poses["Printer"], poses["Tray"], poses["Paper"]
        motion = corner_motion_mm(printer, self._start["Printer"], (120, 212, 76))
        tray_motion = corner_motion_mm(tray, self._start["Tray"], (144, 126, 24))
        if motion > limits.station_motion_mm:
            self._failure = "printer_moved"
        elif tray_motion > limits.station_motion_mm:
            self._failure = "tray_moved"

        contacts = {name: c.read(limits.contact_n) for name, c in self._contacts.items()}
        lid = np.linalg.solve(printer, poses["Cover"])
        angle = degrees(atan2(lid[0, 2], lid[2, 2]))
        if contacts["Cover"].touched and angle > limits.closed_deg:
            self._operated = True
        if self._operated and angle >= limits.open_deg:
            self._opened = True

        # A jammed end is 43 mm from centre. The open passage between the tyres
        # is ±29 mm. Check its entire width before crediting a lift.
        relative = np.linalg.solve(printer @ self._deck, paper)
        end = relative @ self._end
        x = self._toward_roller * 1000 * end[0, 3]
        tail = (relative @ self._backing) @ PAPER[:, :len(LINER)]
        pinched = contacts["Paper"].pinched
        if self._opened and pinched:
            over_deck = np.abs(tail[1]).max() <= 83 and tail[2].min() >= -1
            if over_deck and x > 29 and tail[2].max() < 9:
                self._grasped = True
            if self._grasped and over_deck and not self._extracted and tail[2].max() < 20:
                self._draw = max(self._draw, float(43-x))
                if np.abs(tail[0]).max() <= 29:
                    self._freed = True
            if self._freed:
                self._lift = max(self._lift, float(tail[2].min()))
                if self._lift >= limits.lift_mm:
                    self._extracted = True

        inside = in_tray(np.linalg.solve(tray @ self._floor, paper @ self._backing))
        if not inside or not contacts["Paper"].released:
            self._supported = False
        elif self._extracted and float(contacts["Paper"].support[0] @ tray[:3, 2]) >= limits.support_n:
            self._supported = True
        closed = abs(angle) <= limits.closed_deg
        released = all(contact.released for contact in contacts.values())
        stable = self._release.update(placed=closed and released and self._supported, contact=self._supported)
        metrics = dict(roller=self.roller, lid_deg=angle, opened=self._opened, closed=closed,
                       pinched=pinched, grasped=self._grasped, draw_mm=self._draw, freed=self._freed,
                       lift_mm=self._lift, extracted=self._extracted, inside=inside, supported=self._supported,
                       released=released, stable_seconds=stable, printer_motion_mm=motion, tray_motion_mm=tray_motion)
        return Outcome(self._failure is None and stable >= limits.stable_s, metrics, self._failure)
