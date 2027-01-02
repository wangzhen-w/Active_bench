"""Top up a stopped compressor. The dipstick retains a film on each broad face."""

from math import exp, pi

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose,
                                  local_frame, report_contacts)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


CASE = "Compressor/Case"
PISTON = "Compressor/Plunger"
BED = "Wiper/Bed"
PADS = ("Wiper/Front", "Wiper/Back")
STICK = "Dipstick"
TABLE = "Table/tabletop"
START_MM = (6., 13., 20., 27., 34.)
# The bottom 4 mm of the well lie below the seated tip. Allow for the rounded corners.
AREA_MM2 = 68.*90. - (4.-pi)*4.**2
BLADE_MM2 = 3.6*24.
OIL_KG_M3 = 870.


class Limits(Config):
    contact_n: PositiveFloat
    seat_load_n: PositiveFloat
    skid_load_n: PositiveFloat
    offset_mm: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: PositiveFloat
    half_band_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class CompressorConfig(WorkstationConfig):
    assets = {"Compressor": "compressor_pump", STICK: "oil_dipstick", "Wiper": "dipstick_wiper"}
    success: Limits


def layout(seed):
    charge = sample_choice(seed, "compressor.charge", START_MM)
    priming = sample_uniform(seed, "compressor.air_ml", 0., 40.)
    offsets = (sample_xy(seed, "compressor.skid", 13., 12.), sample_xy(seed, "wiper", 12., 10.))
    return LayoutKey(priming, charge, offsets)


class OilCircuit:
    """Positive displacement with check valves, a partially filled line and a short drain delay."""

    def __init__(self, start_mm, air_ml):
        self.air_ml = air_ml
        self.volume_ml = (4.*AREA_MM2 + start_mm*(AREA_MM2-BLADE_MM2))*.001
        self.pending_ml = self.dispensed_ml = self.stroke_mm = 0.

    def step(self, travel_mm, dt):
        # With 0.15 mm of check-valve play the piston must move beyond
        # the last opening before more oil can leave, even near a stop.
        travel = max(0., min(travel_mm, 32.))
        down = max(0., travel-.15-self.stroke_mm)
        self.stroke_mm = min(travel, self.stroke_mm+down)
        amount = .001*pi*20.**2*down
        self.dispensed_ml += amount
        self.pending_ml += max(0., amount-self.air_ml)
        self.air_ml = max(0., self.air_ml-amount)
        arrived = self.pending_ml*(1.-exp(-dt/.16))
        self.volume_ml += arrived
        self.pending_ml -= arrived

    def seated_level(self):
        """Equilibrium reading in mm, with all oil in transit drained into the well."""
        return (1000.*(self.volume_ml+self.pending_ml)-4.*AREA_MM2)/(AREA_MM2-BLADE_MM2)

    def surface(self, relative):
        """Free surface in mm above the floor. Estimate displacement with 1 mm shaft slices."""
        h = self.volume_ml*1000./AREA_MM2
        samples = relative[:3, 3]*1000. + np.arange(.5, 76.)[:, None]*relative[:3, 2]
        wet = submerged(samples, h)
        return h + BLADE_MM2*wet.sum()/AREA_MM2, wet


def submerged(xyz, surface_mm):
    x, y, z = np.moveaxis(xyz, -1, 0)
    return (abs(x) < 34.) & (abs(y) < 45.) & (z > 0.) & (z < surface_mm)


def make_mesh(body, name, material):
    from pxr import Sdf, UsdGeom, UsdShade

    mesh = UsdGeom.Mesh.Define(body.GetStage(), body.GetPath().AppendChild(name))
    mesh.CreateSubdivisionSchemeAttr("none")
    if material in ("Soaked", "Saturated"):
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex)
    pigment = UsdShade.Material(body.GetChild("Looks").GetChild(material))
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(pigment)
    return mesh


def draw(mesh, xyz_mm):
    """Separate polygons, coordinates attached to the actual moving part."""
    from pxr import Vt

    if not len(xyz_mm):
        mesh.MakeInvisible()
        return
    n, k = xyz_mm.shape[:2]
    pts = Vt.Vec3fArray.FromNumpy((xyz_mm.reshape(-1, 3)*.001).astype("float32"))
    mesh.GetPointsAttr().Set(pts)
    uv = mesh.GetPrim().GetAttribute("primvars:st")
    if uv:
        texture = (xyz_mm.reshape(-1, 3)[:, 1:]/34.).astype("float32")
        uv.Set(Vt.Vec2fArray.FromNumpy(np.ascontiguousarray(texture)))
    mesh.GetExtentAttr().Set(mesh.ComputeExtent(pts))
    mesh.GetFaceVertexCountsAttr().Set(Vt.IntArray.FromNumpy(np.full(n, k, "int32")))
    mesh.GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(np.arange(n*k, dtype="int32")))
    mesh.MakeVisible()


class Film:
    """Surface coverage in micrometres on each 15 by 56 mm measuring field."""

    def __init__(self):
        # Irregular retained splash from previous operation, independent of the present charge.
        x, y, z = np.meshgrid([-1.86, 1.86], np.arange(-7.25, 7.5, .5), np.arange(.85, 56.6, .5), indexing="ij")
        self.points = np.stack([x, y, z], axis=-1)
        edge = 46. + 3.1*np.sin(y*.71+x) + 2.7*np.cos(1.52*y-.31*x)
        splash = (z < edge) | ((y+1.3*x)**2/2. + (z-53.)**2/4. < 1.)
        self.thickness = np.where(splash, 75., 0.)
        self.absorbed_ul = np.zeros(2)
        self.rim_ul = np.zeros((2, 54))
        self._previous = [None, None]
        self.dirty = True

    def immerse(self, relative, surface_mm, dt):
        """Return the new film volume in ml. Each sample covers 0.25 square mm."""
        if relative[2, 3]*1000. > surface_mm + 60.:
            return 0.
        xyz = self.points @ relative[:3, :3].T + relative[:3, 3]*1000.
        wet = submerged(xyz, surface_mm) & (self.thickness < 75.)
        if not wet.any():
            return 0.
        uptake = np.minimum(75.-self.thickness[wet], 75.*dt/.024)
        self.thickness[wet] += uptake
        self.dirty = True
        return float(uptake.sum())*.25e-6

    def wipe(self, i, relative, normal_n, dt):
        """Only fibres sliding or pressing against a wet site take up its oil."""
        previous, self._previous[i] = self._previous[i], relative
        if normal_n < .006 or previous is None:
            return
        x, y, z = np.moveaxis(self.points @ relative[:3, :3].T + relative[:3, 3]*1000., -1, 0)
        inside = (abs(x) < .62) & (abs(y) < 26.) & (z > 16.) & (z < 75.)
        if not np.any(inside & (self.thickness > .05)):
            return
        # Exponential transfer with an estimated 3 mm e-folding slip at
        # normal load 0.15 N. A stationary pad also blots, more slowly.
        delta = relative[1:3]-previous[1:3]
        slip = np.linalg.norm(self.points[inside] @ delta[:, :3].T + 1000.*delta[:, 3], axis=1)
        pickup = 1.-np.exp(-min(2., (normal_n/.15)**.5)*(slip/3.+dt/.28))
        removed = self.thickness[inside]*pickup
        self.thickness[inside] -= removed
        amount = removed*.25e-3
        self.absorbed_ul[i] += float(amount.sum())
        # Project uptake onto 1 mm columns across the felt. Oil absorbed
        # deeper in the throat is less likely to wick up to the rim.
        near = amount*np.exp((z[inside]-75.)/12.)
        self.rim_ul[i] += np.bincount((y[inside]+27.).astype(int), weights=near, minlength=54)
        self.dirty = True

    def stain(self, side, dark):
        """Estimated capillary spread on the inclined lip of the felt."""
        y = np.arange(-26.5, 27.)
        kernel = np.exp(-.5*(np.arange(-5., 6.)/(1.4 if dark else 2.2))**2)
        load = np.convolve(self.rim_ul[side], kernel/kernel.sum(), mode="same")
        # About 0.22 microlitre per mm of rise in a 1 mm wide strip.
        height = np.clip((load-.28)/.33 if dark else load/.22, 0., 11.)
        height *= .98 + .065*np.sin(2.*y+side)+.035*np.cos(1.14*y)
        cols, = np.where(np.maximum(height[:-1], height[1:]) > .06)
        edges = np.stack([cols, cols+1, cols+1, cols], axis=1)
        z = 75.1 + height[edges]*[0., 0., 1., 1.]
        x = (2*side-1)*((.20 if dark else .31)+(z-75.)*9./13.)
        quads = np.stack([x, y[edges], z], axis=-1)
        return quads[:, ::-1] if side else quads

    def polygons(self, side):
        """Extrude each contiguous wet interval up to the oil edge. Omit optically thin traces."""
        wet = self.thickness[side] > 12.
        edges = np.diff(np.pad(wet.astype("int8"), ((0, 0), (1, 1))), axis=1)
        cols, low = np.where(edges == 1)
        high = np.where(edges == -1)[1]
        y = self.points[side, cols, 0, 1, None] + np.array([-.25, .25, .25, -.25])
        z = .6+.5*np.stack([low, low, high, high], axis=1)
        # Taper the retained film near the printed margins. A narrow rounded
        # bead at the upper edge catches the lights as the stick turns.
        sign = 2*side-1
        edge = np.exp((abs(y)-7.5)/.46)
        x = sign*(1.935-.053*edge)
        z[:, 2:] += .12*edge[:, 2:]
        quads = np.stack([x, y, z], axis=2)
        rim = np.repeat(quads[:, None, [3, 2, 2, 3]], 4, axis=1)
        profile = np.stack([np.arange(4), np.arange(4), np.arange(1, 5), np.arange(1, 5)], axis=1)
        rim[..., 2] -= np.minimum(.8, .2*(high-low))[:, None, None]*(1.-profile/4.)
        rim[..., 0] += sign*np.array([.003, .022, .052, .072, .003])[profile]
        faces = np.vstack([quads, rim.reshape(-1, 4, 3)])
        return faces[:, ::-1] if side == 0 else faces


def read_line(mesh):
    """Measure the visible edge on the exposed face against the scale, to the nearest mm."""
    if mesh.GetVisibilityAttr().Get() == "invisible":
        return 0.
    points = np.asarray(mesh.GetPointsAttr().Get()).reshape(-1, 4, 3)*1000.
    wet = points[np.min(points[:, :, 2], axis=1) < 1.]
    return float(np.rint(np.median(np.max(wet[:, :, 2], axis=1)))) if len(wet) else 0.


def seated(relative, limits):
    shoulder = relative[:3, 3]*1000. + 80.*(relative[:3, 2]-[0., 0., 1.])
    offset = float(np.linalg.norm(shoulder[:2]))
    tilt = tilt_deg(relative)
    # Project the rounded 9 by 29 mm pilot into the 13 by 34 mm slot.
    # Allow 0.15 mm per edge for contact error.
    centre = relative[:2, 3]*1000. + 78.*relative[:2, 2]
    extent = np.abs(relative[:2, :3]) @ [2.5, 12.5, 1.35] + 2.
    inside = (offset < limits.offset_mm and abs(shoulder[2]) < limits.height_mm and tilt < limits.tilt_deg
              and np.all(abs(centre)+extent <= [6.65, 17.15]))
    return bool(inside), dict(offset_mm=offset, shoulder_mm=float(shoulder[2]), tilt_deg=tilt)


class TopUpOil(BaseTask):
    Config = CompressorConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        key = layout(seed)
        self._oil = OilCircuit(key.variant, key.setting)
        for names, (dx, dy) in zip((("Compressor", STICK), ("Wiper",)), key.offsets_mm, strict=True):
            for name in names:
                arrange(self.objects[name], self.config.objects[name], dx_mm=dx, dy_mm=dy)
        self._links = {name: stage.GetPrimAtPath("/World/"+name) for name in (CASE, PISTON, STICK, BED, *PADS)}
        for link in self._links.values():
            report_contacts(link)
        self._well = local_frame(self._links[CASE], "Well")
        self._seat = local_frame(self._links[CASE], "Seat")
        self._full = 1000.*local_frame(self.objects[STICK], "Full")[2, 3]
        self._button = local_frame(self._links[PISTON], "Top")
        self._slit = local_frame(self._links[BED], "Slit")
        self._face = [local_frame(self._links[k], "Face") for k in PADS]
        self._film = Film()
        self._marks = [make_mesh(self.objects[STICK], k, "Film") for k in ("FrontOil", "BackOil")]
        self._blots = [[make_mesh(self._links[k], m, m) for m in ("Soaked", "Saturated")] for k in PADS]
        self._surface = make_mesh(self._links[CASE], "OilSurface", "Oil")
        self._shown = None
        self._display(4.+key.variant)

    def _display(self, level):
        if self._shown is None or abs(level-self._shown) > .04:
            floor = self._well[:3, 3]*1000.
            rectangle = np.array([[-33., -42., level], [33., -42., level], [33., 42., level], [-33., 42., level]])
            draw(self._surface, (floor+rectangle)[None])
            self._shown = level
        if not self._film.dirty:
            return
        for i in range(2):
            draw(self._marks[i], self._film.polygons(i))
            for dark, mesh in enumerate(self._blots[i]):
                draw(mesh, self._film.stain(i, dark))
        self._film.dirty = False

    def _reset(self, simulation):
        self._sim = simulation
        self._dt = simulation.settings.dt
        self._body = {k: simulation.scene.rigid_objects["/World/"+k] for k in self._links}
        filters = {STICK: (CASE, *PADS, BED, PISTON, TABLE), CASE: (TABLE,), PISTON: (CASE,),
                   BED: (TABLE,), **{pad: (BED,) for pad in PADS}}
        self._contact = {k: Contacts(simulation, "/World/"+k, *("/World/"+v for v in filters[k]))
                         for k in self._links}
        self._rest = StableRelease(simulation, self.config.success, self._body[CASE], self._body[STICK], self._body[PISTON])
        self._support = {}
        self._failure = None

    def before_step(self):
        """Buoyancy and estimated face drag on submerged blade slices, with a reaction on the skid."""
        import torch

        blade, case = self._body[STICK], self._body[CASE]
        stick = body_pose(blade)
        well = body_pose(case) @ self._well
        relative = np.linalg.solve(well, stick)
        level, wet = self._oil.surface(relative)
        self._oil.volume_ml -= self._film.immerse(relative, level, self._dt)
        # Refresh the optical layers every 20 ms at the 250 Hz physics rate.
        if (self._sim.physics_steps+1) % 5 == 0:
            self._display(level)
        if not wet.any():
            return
        length = wet.sum()*.001
        point = stick[:3, 3]+stick[:3, 2]*.001*(.5+np.flatnonzero(wet).mean())
        speed = (blade.data.root_lin_vel_w[0]-case.data.root_lin_vel_w[0]).cpu().numpy() @ stick[:3, :3]
        area = np.array([length*.024, length*.0036, BLADE_MM2*1.e-6])
        load = -.5*OIL_KG_M3*(stick[:3, :3] @ (abs(speed)*speed*area))
        load[2] += OIL_KG_M3*9.81*length*area[2]
        for item, force in ((blade, load), (case, -load)):
            item.root_physx_view.apply_forces_and_torques_at_position(
                force_data=torch.tensor(force[None], dtype=torch.float32, device=item.device), torque_data=None,
                position_data=torch.tensor(point[None], dtype=torch.float32, device=item.device),
                indices=torch.zeros(1, dtype=torch.int32, device=item.device), is_global=True)

    def _loaded(self, name, pose, aligned, state, minimum):
        previous = self._support.pop(name, None)
        if not aligned or not state.released or np.linalg.norm(state.support[1:]) > self.config.success.contact_n:
            return False
        if state.support[0, 2] > minimum:
            self._support[name] = pose
        elif previous is not None and not state.support.any():
            # Sleeping contacts persist only at the same actual pose.
            size = (222., 340., 210.) if name == CASE else (48., 48., 138.)
            if corner_motion_mm(pose, previous, size) < .10:
                self._support[name] = previous
        return name in self._support

    def _evaluate(self):
        limits = self.config.success
        pose = {k: body_pose(b) for k, b in self._body.items()}
        state = {k: s.read(limits.contact_n) for k, s in self._contact.items()}
        case, blade = pose[CASE], pose[STICK]
        stroke = 180.-1000.*float(np.linalg.solve(case, pose[PISTON])[2, 3])
        self._oil.step(stroke, self._dt)
        for i, pad in enumerate(PADS):
            relative = np.linalg.solve(pose[pad] @ self._face[i], blade)
            normal_n = abs(float(state[STICK].support[i+1] @ pose[pad][:3, 0]))
            self._film.wipe(i, relative, normal_n, self._dt)
        level = self._oil.seated_level()
        if level > self._full+limits.half_band_mm:
            self._failure = "overfilled"
        inside, metrics = seated(np.linalg.solve(case @ self._seat, blade), limits)
        fitted = self._loaded(STICK, blade, inside, state[STICK], limits.seat_load_n)
        supported = self._loaded(CASE, case, tilt_deg(case) < 1.5, state[CASE], limits.skid_load_n)
        filled = abs(level-self._full) <= limits.half_band_mm and self._oil.pending_ml < .3
        released = all(s.released for s in state.values()) and stroke < .45
        done = fitted and supported and filled and released
        rest = self._rest.update(placed=done, contact=done)
        metrics.update(seated=fitted, supported=supported, released=released, stroke_mm=float(stroke),
                       dispensed_ml=self._oil.dispensed_ml, draining_ml=self._oil.pending_ml, level_mm=level,
                       front_ul=float(self._film.absorbed_ul[0]), back_ul=float(self._film.absorbed_ul[1]),
                       at_mark=bool(filled), stable_s=rest)
        return Outcome(not self._failure and rest >= limits.stable_s, metrics, self._failure)

    def _read(self, p, tag, near, back):
        seat = p.fixture(CASE, self._seat)
        p.guide("R", STICK, seat, (0., 0., 112.), 1.16, "withdraw "+tag)
        p.look(near)
        show = seat.copy()
        show[:3, :3] = seat[:3, :3] @ p.rotation("z", -12.) @ p.rotation("y", 11.)
        show[:3, 3] += [-25., 7., 138.]
        p.guide("R", STICK, show, (0., 0., 0.), .96, "turn "+tag)
        p.hold(.88, tag)
        # Measure the film edge on the exposed face.
        reading = read_line(self._marks[0])
        p.look(back)
        p.guide("R", STICK, seat, (0., 0., 112.), .96, "straighten "+tag)
        self._insert(p, seat, "refit "+tag)
        return reading

    @staticmethod
    def _insert(p, seat, tag):
        p.guide("R", STICK, seat, (0., 0., 50.), .80, "enter "+tag)
        p.guide("R", STICK, seat, (0., 0., .22), .92, tag)

    @staticmethod
    def _press(p, position, rot, depth, tag):
        # The tips project 13.2 mm below the tool centre. Allow 2.8 mm for servo deflection.
        p.move("L", position+[0., 0., 10.4-depth], rot=rot, linear=True, t=.56, wait=.08, tag=tag)
        p.move("L", position+[0., 0., 21.], rot=rot, linear=True, t=.44, wait=.24, tag="release "+tag)

    def play_once(self, p):
        """Take a fresh reading. Allow for the uncertain first delivery before the final press."""
        p.look("find cap")
        grip = p.rotation("y", -48.) @ p.vertical(0)
        p.pick("R", STICK, (0., 0., 114.), grip, 41., 21.5, 250., lift_view="old splash")
        p.hold(.55, "splash on blade")
        p.look("to pads")
        slit = p.fixture(BED, self._slit)
        p.guide("R", STICK, slit, (0., 0., 112.), 1.64, "above wiper")
        p.guide("R", STICK, slit, (0., 0., 64.), .72, "part felt")
        p.guide("R", STICK, slit, (0., 0., 4.), .90, "between pads")
        p.guide("R", STICK, slit, (0., 0., 112.), 1.12, "wipe blade")
        p.look("over filler")
        seat = p.fixture(CASE, self._seat)
        p.guide("R", STICK, seat, (0., 0., 112.), 1.52, "above port")
        self._insert(p, seat, "take sample")
        p.look("see level")
        first = self._read(p, "fresh line", "show scale", "back to port")
        # The 40 ml button and the nominal 6 ml per mm well give a coarse
        # fill estimate. A partly empty hose can hold back nearly one stroke.
        presses = max(1, int((self._full-first+.8)*6./40.))
        p.look("on pump")
        position = p.fixture(PISTON, self._button)[:3, 3]+[-2., 2., 0.]
        press = p.rotation("z", -45.) @ p.rotation("y", -34.) @ p.vertical(0)
        p.move("L", position+[0., 0., 49.], rot=press, gap=0., t=2.56, tag="reach pump")
        p.move("L", position+[0., 0., 21.], rot=press, linear=True, t=.52, tag="over button")
        for i in range(presses):
            self._press(p, position, press, 32., f"pump {i+1}")
        p.look("read again")
        park = position+[0., 145., 21.]
        p.move("L", park, rot=press, linear=True, t=1.84, wait=.32, tag="let oil drain")
        # The retained line can only rise as oil is added.
        second = self._read(p, "check rise", "show again", "back to cap")
        short_mm = self._full-second
        if short_mm > 1.:
            p.look("finish dose")
            p.hold(.52)
            p.move("L", position+[0., 0., 21.], rot=press, linear=True, t=1.84, tag="back at pump")
            self._press(p, position, press, min(32., short_mm*6.*32./40.), "finish pumping")
            p.look("return gauge")
        p.home("L", t=2.40)
        p.grip("R", 42., t=.4, wait=.4, tag="release cap")
        p.move("R", (*seat[:2, 3], 221.), rot=grip, linear=True, t=1.04, tag="clear cap")
        p.look("finish")
        p.home("R", t=2.52, tag="cap seated")
