"""Transfer the contact print of a concealed pin, slide the keeper and close the box."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

BOX = "Case/Box"
LID = "Case/Lid"
KEEPER = "Case/Keeper"


class CatchLimits(Config):
    contact_n: PositiveFloat
    transfer_n: PositiveFloat
    support_n: PositiveFloat
    box_mm: PositiveFloat
    stable_s: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat


class CaseConfig(WorkstationConfig):
    assets = {"Case": "jewel_case", "Pad": "inking_pad"}
    success: CatchLimits


def layout(seed):
    offsets = (sample_xy(seed, "case", 9., 13.), sample_xy(seed, "pad", 14., 17.))
    return LayoutKey("case", sample_choice(seed, "box.stud", range(6)), offsets)


def magnetic_force(distance_mm):
    """Estimated combined pull of the two flush magnetic buttons, in newtons."""
    return 5.5/(1.+(distance_mm/2.5)**2)**2


def imprint(face, centre):
    """A thin round transfer on the brass. Coordinates are local to the sliding keeper."""
    from pxr import Vt

    angle = np.arange(32)*np.pi/16
    radii = .0038*(1.+.045*np.cos(5.*angle)+.028*np.sin(11.*angle))
    # At an oblique first touch the stud prints close to the edge of its socket.
    xy = centre + radii[:, None]*np.c_[np.cos(angle), np.sin(angle)]
    xy[:, 1] = np.sign(centre[1])*np.maximum(.0065, np.abs(xy[:, 1]))
    pts = Vt.Vec3fArray.FromNumpy(np.c_[xy, np.full(len(xy), .00013)].astype("float32"))
    face.CreatePointsAttr(pts)
    face.CreateExtentAttr(face.ComputeExtent(pts))
    face.CreateFaceVertexCountsAttr([len(angle)])
    face.CreateFaceVertexIndicesAttr(list(range(len(angle))))
    face.MakeVisible()


def on_pad(point):
    return abs(point[0]) < .016 and abs(point[1]) < .032 and abs(point[2]-.014) < .002


def on_plate(point):
    return abs(point[0]) < .0155 and .0065 < abs(point[1]) < .043 and abs(point[2]) < .002


class SeatBoxLatch(BaseTask):
    Config = CaseConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        from pxr import UsdGeom, UsdShade

        super().setup(stage, seed=seed)
        key = layout(seed)
        for name, (x, y) in zip(("Case", "Pad"), key.offsets_mm, strict=True):
            arrange(self.objects[name], self.config.objects[name], dx_mm=x, dy_mm=y)
        case = self.objects["Case"]
        lid = case.GetChild("Lid")
        select_variant(lid, "Pin", key.variant)
        self._point = local_frame(lid, "Latch") @ [-.142, 0., -.012, 1.]
        self._tab = local_frame(case.GetChild("Keeper"), "Grip")
        self._seat = local_frame(case.GetChild("Box"), "Socket")
        self._face = UsdGeom.Mesh.Define(stage, "/World/Case/Keeper/Print")
        self._face.CreateSubdivisionSchemeAttr("none")
        self._face.MakeInvisible()
        pigment = UsdShade.Material.Get(stage, "/World/Pad/Looks/Vermilion")
        UsdShade.MaterialBindingAPI.Apply(self._face.GetPrim()).Bind(pigment)
        for k in (BOX, LID, KEEPER, "Pad"):
            report_contacts(stage.GetPrimAtPath("/World/"+k))

    def _reset(self, simulation):
        self._body = {k: simulation.scene.rigid_objects["/World/"+k] for k in (BOX, LID, KEEPER, "Pad")}
        self._start = body_pose(self._body[BOX])
        self._lid = Contacts(simulation, "/World/"+LID, "/World/"+BOX, "/World/"+KEEPER, "/World/Pad")
        self._hands = [Contacts(simulation, "/World/"+k) for k in (BOX, KEEPER, "Pad")]
        self._release = StableRelease(simulation, self.config.success, *self._body.values())
        self._ink = False
        self.print_xy = None
        self._failure = None

    def before_step(self):
        """The magnetic pull depends only on face separation. A misplaced pin blocks closure."""
        import torch

        cover = body_pose(self._body[LID])
        button = (cover @ [-.142, 0., 0., 1.])[:3]
        base = body_pose(self._body[BOX])
        seat = (base @ self._seat)[:3, 3]
        gap = seat-button
        distance = np.linalg.norm(gap)
        if distance >= .03:
            return
        force = -magnetic_force(1000.*distance)*base[:3, 2]
        for name, load in ((LID, force), (BOX, -force)):
            body = self._body[name]
            body.root_physx_view.apply_forces_and_torques_at_position(
                force_data=torch.as_tensor(load[None], dtype=torch.float32, device=body.device), torque_data=None,
                position_data=torch.as_tensor(button[None], dtype=torch.float32, device=body.device),
                indices=torch.zeros(1, dtype=torch.int32, device=body.device), is_global=True)

    def _evaluate(self):
        limits = self.config.success
        base, lid, keeper, pad = (body_pose(self._body[k]) for k in (BOX, LID, KEEPER, "Pad"))
        motion = corner_motion_mm(base, self._start, (160., 224., 65.))
        if motion > limits.box_mm:
            self._failure = "box_moved"
        contacts = self._lid.read(limits.contact_n)
        case_n, strike_n, pad_n = contacts.support @ base[:3, 2]
        tip = lid @ self._point
        point = np.linalg.solve(keeper, tip)
        if pad_n > limits.transfer_n and on_pad(np.linalg.solve(pad, tip)):
            self._ink = True
        if self._ink and strike_n > limits.transfer_n and on_plate(point):
            self.print_xy = point[:2].copy()
            imprint(self._face, self.print_xy)
            self._ink = False
        released = contacts.released and all(s.read(limits.contact_n).released for s in self._hands)
        shut = bool(point[2] < -.0115 and abs(point[0]) < .003 and abs(point[1]) < .0025)
        stable = self._release.update(placed=shut and released, contact=case_n > limits.support_n)
        metrics = dict(dyed=self._ink, printed=self.print_xy is not None, pin_height_mm=1000.*point[2],
                       offset_mm=1000.*point[1], closed=shut, released=released, supported=self._release.supported,
                       box_motion_mm=motion, stable_seconds=stable)
        return Outcome(not self._failure and stable >= limits.stable_s, metrics, self._failure)

    def play_once(self, p):
        """Touch the broad ink pad to the underside, then look for the print after a light press."""
        p.look("case and pad")
        home = p.pose("Pad")
        grip = p.rotation("y", -46.) @ p.vertical(0.)
        p.pick("R", "Pad", [-91., 0., 24.], grip, 42., 18., 120.)
        p.look("under the lid")
        lid = p.pose(LID)
        # The felt spans the entire underside of the escutcheon.
        dab = lid.copy()
        dab[:3, 3] += lid[:3, :3] @ [-142., 0., -26.]
        p.guide("R", "Pad", dab, [0., -158., -13.], 2.12, "bring pad")
        p.guide("R", "Pad", dab, [0., 0., -13.], 1.80, "under pin")
        p.guide("R", "Pad", dab, [0., 0., .55], .48, "ink pin")
        p.guide("R", "Pad", dab, [0., 0., -10.], .52, "off pin")
        p.guide("R", "Pad", dab, [0., -158., -13.], 1.88, "clear edge")
        p.guide("R", "Pad", home, [0., 0., 82.], 2.32, "return pad")
        p.guide("R", "Pad", home, [0., 0., 1.], 1., "lay pad")
        p.grip("R", 43., tag="release pad")
        p.move("R", home[:3, 3]+[-91., 0., 193.], rot=grip, linear=True, t=1.24, tag="clear pad")

        def press(check):
            x, y, z = p.fixture(BOX, self._seat)[:3, 3]
            push = p.rotation("y", -26.) @ p.vertical(0.)
            p.move("R", [x+20., y-49., z+125.], rot=push, gap=0., linear=True, t=1.96, tag="reach lid")
            p.move("R", [x+10., y-49., z+(24. if check else 12.)], rot=push, linear=True, t=1.36,
                   wait=.24, tag="try lid" if check else "close box")
            p.move("R", [x+31., y-73., z+122.], rot=push, linear=True, t=1.2, tag="lift hand")

        press(True)
        p.look("lift and inspect")
        p.hold(.52, "check impression")
        if self.print_xy is None:
            raise RuntimeError("No impression on the brass")
        shift = 1000.*self.print_xy[1]
        p.look("keeper in line")
        tab = p.fixture(KEEPER, self._tab)[:3, 3]
        wrist = p.rotation("y", -33.) @ p.vertical(0.)
        p.move("R", tab+[0., 0., 140.], rot=wrist, gap=47., t=1.88, tag="reach tab")
        p.move("R", tab, rot=wrist, linear=True, t=1.04, tag="over tab")
        p.grip("R", 18., tag="pinch tab")
        p.move("R", tab+[0., shift, 0.], rot=wrist, linear=True, t=.76, tag="slide keeper")
        p.grip("R", 44., tag="let go")
        p.move("R", tab+[0., shift, 140.], rot=wrist, linear=True, t=1.08, tag="clear tab")
        press(False)
        p.home("R", t=2.56)
        p.hold(.6, "latched")
