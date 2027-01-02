"""Find a weeping irrigation fitting and close its tap while the other plant stays watered."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease,
                                  body_pose, local_frame, report_contacts)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, tilt_deg


BODY = "Station/Body"
TAPS = ("Station/Left", "Station/Right")
POTS = ("PotA", "PotB")


class IrrigationLimits(Config):
    contact_n: PositiveFloat
    wick_n: PositiveFloat
    support_n: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class IrrigationConfig(WorkstationConfig):
    assets = {"Station": "irrigation_station", "Tray": "towel_tray", "Pad": "sponge_wand",
              **{k: "herb_pot" for k in POTS}}
    success: IrrigationLimits


def leaking_side(seed):
    return sample_choice(seed, "irrigation.seep", (0, 1))


def discharge(cos_angle):
    """Approximate steady flow from projected port area. The seat seals the last five degrees."""
    seat = np.cos(np.deg2rad(85.))
    return np.sqrt(np.clip((cos_angle-seat)/(1.-seat), 0., 1.))


def in_tray(relative):
    """The handle and both ends of the pad must fit inside the shallow rim."""
    corners = np.array([(-.105, -.012), (-.105, .012), (-.029, -.082), (-.029, .082),
                        (.029, -.082), (.029, .082)])
    xy = corners @ relative[:2, :2].T + relative[:2, 3] + [.038, 0.]
    return bool((np.abs(xy) < [.0805, .0935]).all() and abs(relative[2, 3]) < .002 and tilt_deg(relative) < 3.)


def sample_wick(points, loads, pad, seam, threshold):
    """Filter contact sites in both moving frames. Only the paper face can take up water."""
    local = (points-pad[:3, 3]) @ pad[:3, :3]
    joint = (points-seam[:3, 3]) @ seam[:3, :3]
    wet = ((loads >= threshold) & (np.abs(joint) < [.0045, .009, .004]).all(axis=1)
           & (np.abs(local-[0., 0., .026]) < [.028, .079, .004]).all(axis=1))
    if not wet.any():
        return None
    return np.average(local[wet, :2], weights=loads[wet], axis=0)


class WetPrint:
    """Local water uptake in the paper. The wetted area grows with the transferred volume."""

    def __init__(self, prim):
        from pxr import Sdf, UsdGeom, UsdShade

        self.spots = []
        self.mesh = UsdGeom.Mesh.Define(prim.GetStage(), prim.GetPath().AppendChild("Damp"))
        self.mesh.CreateSubdivisionSchemeAttr("none")
        self.mesh.MakeInvisible()
        self.uv = UsdGeom.PrimvarsAPI(self.mesh).CreatePrimvar(
            "st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex)
        paper = UsdShade.Material(prim.GetChild("Looks").GetChild("Wet"))
        UsdShade.MaterialBindingAPI.Apply(self.mesh.GetPrim()).Bind(paper)
        self.height = local_frame(prim, "Face")[2, 3] + .00011
        self.dirty = False

    def wick(self, xy, volume):
        if volume <= 0.:
            return
        for i, (centre, dose) in enumerate(self.spots):
            if np.linalg.norm(centre-xy) < .003:
                total = min(.53, dose+volume)
                self.dirty |= total > dose
                self.spots[i] = (centre, total)
                return
        self.spots.append((xy, min(.53, volume)))
        self.dirty = True

    def update(self):
        if not self.dirty:
            return
        from pxr import Vt

        n = 48
        angle = np.arange(n)*(2*np.pi/n)
        roughness = 1.+.071*np.sin(5*angle)+.064*np.sin(7*angle+1.38)+.043*np.cos(15*angle)
        disc = np.c_[np.cos(angle), np.sin(angle)]
        unit = np.vstack([[0., 0.], disc*[.83, 1.]*roughness[:, None]])
        polygons = [xy + .022*np.sqrt(dose)*unit for xy, dose in self.spots]
        xy = np.clip(np.vstack(polygons), [-.027, -.078], [.027, .078])
        pts = np.c_[xy, np.full(len(xy), self.height)]
        points = Vt.Vec3fArray.FromNumpy(pts.astype("float32"))
        self.mesh.GetPointsAttr().Set(points)
        self.mesh.GetExtentAttr().Set(self.mesh.ComputeExtent(points))
        grid = np.arange(len(xy), dtype="int32").reshape(-1, n+1)
        centre = np.repeat(grid[:, :1], n, axis=1)
        faces = np.stack([centre, grid[:, 1:], np.roll(grid[:, 1:], -1, axis=1)], axis=-1)
        self.mesh.GetFaceVertexCountsAttr().Set([3]*(n*len(self.spots)))
        self.mesh.GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(faces.ravel()))
        coords = np.tile(np.vstack([[.5, .5], .5+.5*disc]), (len(self.spots), 1))
        self.uv.Set(Vt.Vec2fArray.FromNumpy(coords.astype("float32")))
        self.mesh.MakeVisible()
        self.dirty = False


class Dripper:
    """Show each outlet's accumulated flow and the short free fall to the soil."""

    def __init__(self, body, outlet, i):
        from pxr import UsdGeom, UsdShade

        self.nozzle = outlet[:3, 3]
        self.charge = .3 + .45*i
        self.age = None
        sphere = UsdGeom.Sphere.Define(body.GetStage(), body.GetPath().AppendChild(f"Water{i}"))
        water = UsdShade.Material(body.GetChild("Looks").GetChild("Drop"))
        UsdShade.MaterialBindingAPI.Apply(sphere.GetPrim()).Bind(water)
        sphere.CreateRadiusAttr(1.)
        self.position = sphere.AddTranslateOp()
        self.scale = sphere.AddScaleOp()
        self.draw()

    def step(self, flow, dt):
        self.charge += dt*flow/.54
        if self.charge >= 1.:
            self.charge -= 1.
            self.age = 0.
        if self.age is not None:
            self.age += dt
            if .003+.5*9.81*self.age**2 > self.nozzle[2]-.0518:
                self.age = None

    def draw(self):
        from pxr import Gf
        if self.age is not None:
            r = .0027
            z = .003+.5*9.81*self.age**2
        else:
            r = .0027*np.cbrt(max(.00001, self.charge))
            z = .72*r
        self.position.Set(Gf.Vec3d(*(self.nozzle-[0., 0., z])))
        self.scale.Set(Gf.Vec3f(r, r, 1.16*r))


class IsolateLeak(BaseTask):
    Config = IrrigationConfig

    @staticmethod
    def layout_key(seed):
        angles = tuple(sample_choice(seed, k+".orientation", (-11., 11.)) for k in POTS)
        offsets = (sample_xy(seed, "station", 9., 8.), sample_xy(seed, "paper.tray", 12., 7.),
                   *(sample_xy(seed, k+".pos", 3., 3.) for k in POTS))
        return LayoutKey(angles, leaking_side(seed), offsets)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        self.leak = layout.variant
        for names, (dx, dy) in zip((("Station",), ("Tray", "Pad")), layout.offsets_mm):
            for name in names:
                arrange(self.objects[name], self.config.objects[name], dx_mm=dx, dy_mm=dy)
        x, y = layout.offsets_mm[0]
        for key, yaw, (dx, dy) in zip(POTS, layout.setting, layout.offsets_mm[2:]):
            arrange(self.objects[key], self.config.objects[key], dx_mm=x+dx, dy_mm=y+dy, yaw_deg=yaw)
        self.links = {k: self.objects[k] for k in (*POTS, "Tray", "Pad")}
        for key in (BODY, *TAPS):
            self.links[key] = self.objects["Station"].GetChild(key.split("/")[1])
        for link in self.links.values():
            report_contacts(link)
        self.seams = [local_frame(self.links[BODY], f"Seam{i}") for i in range(2)]
        self.outlets = [local_frame(self.links[BODY], f"Emitter{i}") for i in range(2)]
        self.drops = [Dripper(self.links[BODY], outlet, i) for i, outlet in enumerate(self.outlets)]
        self.rest_pose = local_frame(self.links["Tray"], "Rest")
        self.paper = WetPrint(self.links["Pad"])
        self.initial_loads = {}

    def settle(self, simulation, steps):
        # The planted pots often sleep before the first action. Capture real
        # bearing forces as the objects land, including the pad on its tray.
        limits = self.config.success
        keys = (*POTS, "Tray", BODY, "Pad")
        sensors = {k: Contacts(simulation, "/World/"+k,
                               "/World/Tray" if k == "Pad" else "/World/Table/tabletop")
                   for k in keys}
        for _ in range(steps):
            simulation.step()
            for key, sensor in sensors.items():
                state = sensor.read(limits.contact_n)
                if state.released and state.support[0, 2] > limits.support_n:
                    pose = body_pose(simulation.scene.rigid_objects["/World/"+key])
                    self.initial_loads[key] = (pose[:3, 3], state.support[0, 2])

    def _reset(self, simulation):
        self.sim = simulation
        self.dt = simulation.settings.dt
        self.bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.links}
        self.probes = {k: Contacts(simulation, "/World/"+k,
                                   "/World/Tray" if k == "Pad" else "/World/Table/tabletop")
                       for k in self.links}
        self.sensor = simulation.context.physics_sim_view.create_rigid_contact_view(
            "/World/Pad", filter_patterns=["/World/"+BODY], max_contact_data_count=96)
        self.rest = {k: StableRelease(simulation, self.config.success, body)
                     for k, body in self.bodies.items() if k not in TAPS}
        self.handles = StableRelease(simulation, self.config.success, *(self.bodies[k] for k in TAPS))
        self.starts = {k: body_pose(self.bodies[k])[2, 3] for k in (BODY, "Tray", *POTS)}
        for k, (xyz, load) in self.initial_loads.items():
            pose = body_pose(self.bodies[k])
            unmoved = np.linalg.norm(pose[:3, 3]-xyz) < .0002 and tilt_deg(pose) < 1.5
            self.rest[k].update(placed=unmoved, contact=load > self.config.success.support_n)
        self.failure = None

    def before_step(self):
        if 2*(self.sim.physics_steps+1) % self.sim.settings.render_interval == 0:
            self.paper.update()
            for drop in self.drops:
                drop.draw()

    def _blot(self, pad, seam, flow):
        if flow <= 0.:
            return
        loads, sites, _, _, counts, starts = self.sensor.get_contact_data(dt=self.dt)
        count = int(counts[0, 0])
        if count:
            start = int(starts[0, 0])
            region = slice(start, start+count)
            xy = sample_wick(sites[region].cpu().numpy(), np.abs(loads[region, 0].cpu().numpy()),
                             pad, seam, self.config.success.wick_n)
            if xy is not None:
                self.paper.wick(xy, flow*self.dt)

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(body) for k, body in self.bodies.items()}
        states = {k: sensor.read(limits.contact_n) for k, sensor in self.probes.items()}
        flows = []
        for tap, pot, outlet, drop in zip(TAPS, POTS, self.outlets, self.drops):
            cosine = poses[BODY][:3, 0] @ poses[tap][:3, 0]
            flows.append(float(discharge(cosine)))
            drop.step(flows[-1], self.dt)
            target = np.linalg.solve(poses[pot], poses[BODY] @ outlet)
            if np.linalg.norm(target[:2, 3]) > .038 or tilt_deg(poses[pot]) > 8.:
                self.failure = "pot_out_of_reach"
        self._blot(poses["Pad"], poses[BODY] @ self.seams[self.leak], flows[self.leak])
        if flows[1-self.leak] < .85:
            self.failure = "interrupted_good_branch"

        released = all(states[k].released for k in TAPS)
        isolated = flows[self.leak] == 0. and flows[1-self.leak] > .95
        times = [self.handles.update(placed=released and isolated, contact=isolated)]
        for k, z in self.starts.items():
            flat = tilt_deg(poses[k]) < 1.5 and abs(poses[k][2, 3]-z) < .001
            times.append(self.rest[k].update(placed=flat and states[k].released,
                                             contact=states[k].support[0, 2] > limits.support_n))
        stored = in_tray(np.linalg.solve(poses["Tray"] @ self.rest_pose, poses["Pad"]))
        times.append(self.rest["Pad"].update(placed=stored and states["Pad"].released,
                                             contact=states["Pad"].support[0, 2] > limits.support_n))
        stable = min(times)
        metrics = dict(left_flow=flows[0], right_flow=flows[1], stored=stored,
                       wet=bool(self.paper.spots), stable_seconds=stable)
        return Outcome(not self.failure and stable >= limits.stable_s, metrics, self.failure)

    def _close(self, p, index):
        side = ("L", "R")[index]
        lever = p.pose(TAPS[index])
        start = lever[:3, :3] @ p.rotation("y", -39.) @ p.vertical(0)
        finish = p.rotation("z", (-89., 89.)[index]) @ start
        centre = lever[:3, 3]+[0., 0., 4.]
        p.move(side, centre+[0., 0., 48.], gap=38., rot=start, t=2.44, tag="over valve")
        p.move(side, centre, rot=start, linear=True, t=.84, tag="align handle")
        p.grip(side, 15.5, tag="take handle")
        p.move(side, centre, rot=finish, linear=True, t=2.44, tag="turn tap")
        p.grip(side, 38., tag="let go")
        p.move(side, centre+[0., 0., 48.], rot=finish, linear=True, t=.88, tag="release tap")
        p.home(side, t=2.52)

    def play_once(self, p):
        p.look("approach fittings")
        start = p.rotation("y", -6.) @ p.vertical(0)
        p.pick("R", "Pad", (-74., 0., 15.5), start, 43., 20., 112.)
        # Reach between the two pots, then press the clean paper to both unions.
        centre = p.fixture(BODY, self.seams[0])
        centre[:3, 3] = .5*(centre[:3, 3]+p.fixture(BODY, self.seams[1])[:3, 3])
        p.guide("R", "Pad", centre, (-121., -323., -17.), 1.32, "around pot")
        p.look("look underneath")
        p.guide("R", "Pad", centre, (-121., 0., -37.), 2.28, "between pots")
        p.guide("R", "Pad", centre, (0., 0., -37.), 1.48, "under fittings")
        p.guide("R", "Pad", centre, (0., 0., -24.6), .64, "blot seams")
        p.hold(.6, "absorb")
        p.look("inspect towel")
        p.guide("R", "Pad", centre, (0., 0., -39.), .60, "lower pad")
        p.guide("R", "Pad", centre, (-121., 0., -39.), 1.32, "draw out")
        p.hold(.72, "wet print")
        points = np.asarray(self.paper.mesh.GetPointsAttr().Get())
        if not points.size or points.ndim != 2:
            raise ValueError("No wet mark on the paper")
        side = int(points[:, 1].mean() < 0.)
        p.look("shutoff")
        p.guide("R", "Pad", centre, (-121., -323., -17.), 2.28, "clear pot")
        home = p.fixture("Tray", self.rest_pose)
        p.guide("R", "Pad", home, (0., 0., 61.), 1.36, "over tray")
        p.guide("R", "Pad", home, (0., 0., .9), .92, "lower into tray")
        p.grip("R", 43., tag="let go of pad")
        p.move("R", (*p.tcp("R")[:2, 3], 112.), rot=start, linear=True, t=1., tag="clear tray")
        p.home("R", t=2.48)
        self._close(p, side)
        p.look("check taps")
        p.hold(3.32, "one tap closed")
