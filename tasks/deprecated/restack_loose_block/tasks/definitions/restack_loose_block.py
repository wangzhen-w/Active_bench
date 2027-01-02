"""Find a free block by tapping the ends, then complete a turn in a stacking game."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose,
                                  report_contacts, select_variant)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg

BLUE = ("BlueA", "BlueB", "BlueC")
TOP = ("TopA", "TopB", "TopC")
TIMBER = tuple(level+index for level in ("Base", "Second", "Fourth", "Top") for index in "ABC")
BLOCK_MM = (84., 27.2, 22.)


class TowerLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    lift_mm: PositiveFloat
    offset_mm: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: float = Field(gt=0, lt=45)
    heading_deg: float = Field(gt=0, lt=45)
    other_block_mm: PositiveFloat
    tower_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class TowerConfig(WorkstationConfig):
    assets = dict.fromkeys(TIMBER, "beech_stack_block") | dict.fromkeys(BLUE, "blue_stack_block")
    success: TowerLimits


def loose_block(seed):
    return sample_choice(seed, "tower.sanded", BLUE)


def placement(seed):
    shift = sample_xy(seed, "tower.centre", 9., 5.)
    angle = sample_uniform(seed, "tower.heading", -1.8, 1.8)
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    return angle, shift, np.array([[c, -s], [s, c]])


def link(name):
    return name+"/Block" if name in BLUE else name


def yaw(pose):
    return np.degrees(np.arctan2(pose[1, 0], pose[0, 0]))


class RestackLooseBlock(BaseTask):
    Config = TowerConfig

    @staticmethod
    def layout_key(seed):
        # All fifteen pieces share the same rotation. Compare the four outer
        # block centres so that a new answer alone cannot duplicate a start.
        _, shift, rotation = placement(seed)
        centres = ((-28., 0.), (28., 0.), (0., -28.), (0., 28.))
        offsets = tuple(tuple(rotation @ xy - xy + shift) for xy in centres)
        return LayoutKey(setting="tower", variant=loose_block(seed), offsets_mm=offsets)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        self.loose = loose_block(seed)
        pivot = np.array(self.config.objects[BLUE[1]].position[:2])*1000
        angle, shift, rotation = placement(seed)
        for name, prim in self.objects.items():
            spec = self.config.objects[name]
            offset = np.array(spec.position[:2])*1000 - pivot
            x, y = rotation @ offset - offset + shift
            arrange(prim, spec, dx_mm=x, dy_mm=y, yaw_deg=angle)
            if name in BLUE:
                select_variant(prim, "Thickness", "Sanded" if name == self.loose else "Standard")
                prim = prim.GetChild("Block")
            report_contacts(prim)

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._bodies = {k: bodies["/World/"+link(k)] for k in self.objects}
        self._start = {k: body_pose(b) for k, b in self._bodies.items()}
        self._target = Contacts(simulation, "/World/"+link(self.loose), *("/World/"+name for name in TOP))
        self._others = [Contacts(simulation, "/World/"+link(k)) for k in self.objects if k != self.loose]
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._lifted = False
        self._tower_shift = self._blue_shift = 0.

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(b) for k, b in self._bodies.items()}
        moved = {k: corner_motion_mm(poses[k], self._start[k], BLOCK_MM) for k in poses if k != self.loose}
        self._tower_shift = max(self._tower_shift, *(moved[k] for k in TIMBER))
        self._blue_shift = max(self._blue_shift, *(moved[k] for k in BLUE if k != self.loose))
        intact = self._tower_shift <= limits.tower_mm and self._blue_shift <= limits.other_block_mm
        block = poses[self.loose]
        touch = self._target.read(limits.contact_n)
        self._lifted |= bool(touch.pinched and 1000.*(block[2, 3]-self._start[self.loose][2, 3]) >= limits.lift_mm)
        top = poses["TopB"]
        relative = np.linalg.solve(top, block)
        offset = float(np.linalg.norm(relative[:2, 3])*1000.)
        height = float(1000.*relative[2, 3])
        angle = float(abs(yaw(relative) % 180. - 90.))
        tilt = tilt_deg(relative)
        # Crosswise placement can start a new layer at either edge or in the middle.
        # Limit overhang across the ends of the supporting row and along its sides.
        x, y = np.abs(relative[:2, 3]) * 1000.
        half_width = np.abs(relative[0, :2]) @ BLOCK_MM[:2] / 2.
        overhang = max(0., x + half_width - BLOCK_MM[0]/2.)
        aligned = bool(np.hypot(overhang, y) <= limits.offset_mm and abs(height-BLOCK_MM[2]) <= limits.height_mm
                       and angle <= limits.heading_deg and tilt <= limits.tilt_deg)
        released = touch.released and all(view.read(limits.contact_n).released for view in self._others)
        load = float(touch.support.sum(axis=0) @ top[:3, 2])
        placed = self._lifted and aligned and intact and released
        stable = self._release.update(placed=placed, contact=load >= limits.support_n)
        metrics = dict(loose=self.loose, lifted=self._lifted, released=released, supported=self._release.supported,
                       aligned=aligned, offset_mm=offset, heading_deg=angle, tilt_deg=tilt, height_mm=height,
                       tower_shift_mm=self._tower_shift, neighbour_shift_mm=self._blue_shift, stable_seconds=stable)
        return Outcome(stable >= limits.stable_s, metrics)

    def play_once(self, p):
        p.look("blue row")
        pieces = tuple(link(name) for name in BLUE)
        axis = p.pose(pieces[1])[:3, 0]
        up = np.array([0., 0., 1.])
        near = yaw(p.pose(pieces[1]))
        left = p.rotation("z", near-180.) @ p.rotation("y", -52.) @ p.vertical(90.)
        travel = {}
        for i, name in enumerate(pieces):
            start = p.pose(name)[:3, 3]
            point = start + up*11.3 + axis*53.4
            if not i:
                p.move("L", point+axis*14.+up*64., rot=left, t=2.84, tag="reach tower")
            p.move("L", point+axis*14., rot=left, linear=True, t=.72, tag=f"approach {name}")
            # Two small taps let an unloaded block coast visibly farther.
            for _ in range(2):
                point = p.pose(name)[:3, 3] + up*11.3 + axis*53.4
                for mm in (14., 6., 3., -1.5, 4., 10., 14.):
                    q = p.chains["L"].solve(point+axis*mm, seed=p.current("L")[:6], rot=left, continuous=True)
                    p.step(L=np.r_[q, 0.])
                p.hold(.16)
            p.hold(.40, f"tap {name}")
            travel[name] = (start - p.pose(name)[:3, 3]) @ axis
        name = max(travel, key=travel.get)
        p.mark("compare blocks")
        base = p.pose("SecondB")[:3, 3]
        # Line the thin edge of the closed jaws up with the end once more.
        block = p.pose(name)
        slide = p.rotation("z", yaw(block)-180.) @ p.rotation("y", -52.) @ p.vertical(90.)
        end = block[:3, 3] + 42.*block[:3, 0]
        point = end + axis*(53.4 - (end-base) @ axis) + up*11.3
        p.move("L", point+axis*16., rot=slide, linear=True, t=1.6, tag="choose block")
        for mm in (13., 8., .9, -10.5, -10.5, -8., 0., 8., 14., 16.):
            q = p.chains["L"].solve(point+axis*mm, seed=p.current("L")[:6], rot=slide, continuous=True)
            p.step(L=np.r_[q, 0.])
        p.hold(.48, "push end through")
        p.move("L", point+axis*24.+up*48., rot=slide, linear=True, t=.72, tag="withdraw")
        p.look("both hands")
        p.home("L", t=2.56)
        # Reacquire the exposed end, which can yaw as it leaves the stack.
        block = p.pose(name)
        right = p.rotation("z", yaw(block)) @ p.rotation("y", -40.) @ p.vertical(0.)
        exposed = (base-block[:3, 3]) @ axis
        reach = np.clip(58. - exposed, 34., 41.)
        grasp = block[:3, 3] + up*15. - block[:3, 0]*reach
        p.move("R", grasp-block[:3, 0]*22.+up*48., rot=right, gap=31.5, t=2.72, tag="reach end")
        p.move("R", grasp, rot=right, linear=True, t=.84, tag="straddle")
        p.grip("R", 25.6, t=.36, tag="grip end")
        clear = grasp - axis*(130.+(grasp-base) @ axis)
        p.move("R", clear, rot=right, linear=True, t=1.32, tag="pull block free")
        if abs(yaw(block)-near) > 4.:
            # Straighten a skewed piece once it has cleared both neighbours.
            right = p.rotation("z", near) @ p.rotation("y", -40.) @ p.vertical(0.)
            p.move("R", clear, rot=right, linear=True, t=1.04, tag="straighten")
        p.move("R", clear+up*105., rot=right, linear=True, t=1.32, tag="lift")
        goal = p.pose("TopB").copy()
        goal[:3, :3] = p.rotation("z", yaw(goal)-90.)
        goal[:3, 3] += up*22.
        p.guide("R", name, goal, (0., 0., 28.), 2.92, "turn across the grain")
        p.guide("R", name, goal, (0., 0., 1.6), .76, "lay crosswise")
        p.grip("R", 44., t=.40, wait=.28, tag="release")
        tcp = p.chains["R"].fk(p.current("R")[:6])
        p.move("R", tcp[:3, 3]-goal[:3, 0]*54., rot=tcp[:3, :3], linear=True, t=.92, tag="free the ends")
        p.home("R", t=2.4)
        p.look("finished tower")
