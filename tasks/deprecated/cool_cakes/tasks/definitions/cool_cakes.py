"""Check the inside of individual cakes and cool only those that are baked through."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease,
                                  body_pose, local_frame, report_contacts)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, tilt_deg


CAKES = ("Near", "Far")
PICKS = ("ProbeA", "ProbeB")
SUPPORTS = ("Tray", "Rack")


class CoolingLimits(Config):
    contact_n: PositiveFloat
    test_load_n: PositiveFloat
    support_n: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class BakeryConfig(WorkstationConfig):
    assets = {"Tray": "baking_sheet", "Rack": "wire_cooling_rack", "Block": "probe_block",
              **{name: "mini_loaf" for name in CAKES}, **{name: "cake_probe" for name in PICKS}}
    success: CoolingLimits


def centres(seed):
    # At least one tin needs moving. Two can be ready in the same batch.
    return sample_choice(seed, "loaves", ((False, True), (True, False), (True, True)))


def wet_sites(sites):
    """The ellipsoid of wet batter is wholly enclosed by baked sponge."""
    scaled = (sites - [0., 0., .029]) / [.032, .017, .015]
    return np.sum(scaled**2, axis=1) < 1.


class Batter:
    """Accumulate a thin coating along the actual, moving metal shaft."""

    def __init__(self, prim):
        from pxr import UsdGeom, UsdShade

        self.sites = np.zeros((31, 3))
        self.sites[:, 2] = .001*np.arange(.5, 61., 2.)
        self.cover = np.zeros(len(self.sites))
        self.mesh = UsdGeom.Mesh.Define(prim.GetStage(), prim.GetPath().AppendChild("Residue"))
        self.mesh.CreateSubdivisionSchemeAttr("none")
        self.mesh.MakeInvisible()
        material = UsdShade.Material(prim.GetChild("Looks").GetChild("Batter"))
        UsdShade.MaterialBindingAPI.Apply(self.mesh.GetPrim()).Bind(material)
        self.dirty = False

    def coat(self, relative, dt):
        local = self.sites @ relative[:3, :3].T + relative[:3, 3]
        wet = wet_sites(local)
        if np.any(wet & (self.cover < 1.)):
            self.cover[wet] = np.minimum(1., self.cover[wet]+dt/.08)
            self.dirty = True

    def update(self):
        if not self.dirty:
            return
        from pxr import Vt

        # A soft, uneven layer follows the probe. Uncoated sections lie
        # inside the steel. Taper both ends, including the bead on the tip.
        n = 16
        theta = np.arange(n)[None, :]*(2*np.pi/n)
        z = np.r_[-.0018*self.cover[0], self.sites[:, 2], .061]
        u = z[:, None]
        wet = np.r_[0., self.cover, 0.][:, None]
        thickness = .0023+.00055*np.sin(721.*u+2*theta)+.00033*np.cos(1240.*u-3*theta)
        radius = np.minimum(.00174, np.maximum(.0, u)*.41) + wet*thickness
        radius[0] = radius[-1] = .00004
        pts = np.stack([radius*np.cos(theta), radius*np.sin(theta), u+np.zeros_like(theta)], axis=2)
        points = Vt.Vec3fArray.FromNumpy(pts.reshape(-1, 3).astype("float32"))
        self.mesh.GetPointsAttr().Set(points)
        self.mesh.GetExtentAttr().Set(self.mesh.ComputeExtent(points))
        if not self.mesh.GetFaceVertexCountsAttr().HasAuthoredValueOpinion():
            grid = np.arange(pts.shape[0]*n).reshape(-1, n)
            right = np.roll(grid, -1, axis=1)
            quads = np.stack([grid[:-1], right[:-1], right[1:], grid[1:]], axis=-1)
            self.mesh.GetFaceVertexCountsAttr().Set([4]*(quads.size//4))
            self.mesh.GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(quads.ravel().astype("int32")))
        self.mesh.MakeVisible()
        self.dirty = False

    def coated(self):
        return bool(np.any(self.cover > .12))


def on_surface(relative, name):
    # Check the pan's entire flat base, in the current frame of the support.
    spans = np.array([.0445, .027])
    bounds = np.array([.140, .071]) if name == "Tray" else np.array([.135, .062])
    projected = np.abs(relative[:2, :2]) @ spans + np.abs(relative[:2, 3])
    return bool((projected <= bounds).all() and abs(relative[2, 3]) < .002 and tilt_deg(relative) < 3.)


class CoolCakes(BaseTask):
    Config = BakeryConfig

    @staticmethod
    def layout_key(seed):
        return LayoutKey(tuple(sample_choice(seed, k+".orientation", (0., 180.)) for k in CAKES), centres(seed), (
            sample_xy(seed, "bakery.tray", 11., 7.), sample_xy(seed, "bakery.wire", 10., 7.),
            sample_xy(seed, "bakery.tools", 12., 9.), *(sample_xy(seed, k+".pos", 6., 7.) for k in CAKES)))

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        self.ready = layout.variant
        for names, (dx, dy) in zip((("Tray",), ("Rack",), ("Block", *PICKS)), layout.offsets_mm):
            for name in names:
                arrange(self.objects[name], self.config.objects[name], dx_mm=dx, dy_mm=dy)
        x, y = layout.offsets_mm[0]
        for key, yaw, (dx, dy) in zip(CAKES, layout.setting, layout.offsets_mm[3:]):
            arrange(self.objects[key], self.config.objects[key], dx_mm=x+dx, dy_mm=y+dy, yaw_deg=yaw)
        self.centre = local_frame(self.objects["Near"], "Centre")
        self.holes = [local_frame(self.objects["Block"], f"Rest{i}") for i in range(2)]
        self.shelves = [local_frame(self.objects["Rack"], f"Rest{i}") for i in range(2)]
        # Both shelves are part of a single continuous grid.
        rack = self.shelves[0].copy()
        rack[0, 3] = 0.
        self.surface = {"Tray": local_frame(self.objects["Tray"], "Surface"), "Rack": rack}
        self.batter = {key: Batter(self.objects[key]) for key in PICKS}
        for prim in self.objects.values():
            report_contacts(prim)

    def _reset(self, simulation):
        self.dt = simulation.settings.dt
        self.sim = simulation
        self.bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        supports = {k: ("/World/Table/tabletop",) for k in ("Tray", "Rack", "Block")}
        supports.update({k: tuple("/World/"+s for s in SUPPORTS) for k in CAKES})
        supports.update({k: ("/World/Block", "/World/Near", "/World/Far") for k in PICKS})
        self.contacts = {k: Contacts(simulation, "/World/"+k, *paths) for k, paths in supports.items()}
        self.rest = {k: StableRelease(simulation, self.config.success, body) for k, body in self.bodies.items()}
        self.z = {k: body_pose(self.bodies[k])[2, 3] for k in ("Tray", "Rack", "Block")}
        self.failure = None

    def before_step(self):
        if (self.sim.physics_steps+1) % self.sim.settings.render_interval == 0:
            for residue in self.batter.values():
                residue.update()

    def _evaluate(self):
        limits = self.config.success
        pose = {k: body_pose(body) for k, body in self.bodies.items()}
        states = {k: sensor.read(limits.contact_n) for k, sensor in self.contacts.items()}
        times = []
        for k, z in self.z.items():
            flat = tilt_deg(pose[k]) < 1.5 and abs(pose[k][2, 3]-z) < .001
            times.append(self.rest[k].update(placed=flat and states[k].released,
                                             contact=states[k].support[0, 2] > limits.support_n))

        stored = 0
        for key in PICKS:
            state = states[key]
            for i, name in enumerate(CAKES):
                if not self.ready[i] and np.linalg.norm(state.support[1+i]) >= limits.test_load_n:
                    self.batter[key].coat(np.linalg.solve(pose[name], pose[key]), self.dt)
            relative = np.linalg.solve(pose["Block"], pose[key])
            d = min(np.linalg.norm(hole[:3, 3]-relative[:3, 3]) for hole in self.holes)
            inside = d < .006 and tilt_deg(relative) < 6.
            times.append(self.rest[key].update(placed=inside and state.released,
                                               contact=state.support[0, 2] > limits.support_n))
            stored += int(times[-1] >= limits.stable_s)

        where = {}
        for name, baked in zip(CAKES, self.ready):
            if tilt_deg(pose[name]) > 55.:
                self.failure = "tipped_tin"
            where[name] = "free"
            for station in SUPPORTS:
                relative = np.linalg.solve(pose[station] @ self.surface[station], pose[name])
                if on_surface(relative, station):
                    where[name] = station
            target = SUPPORTS[int(baked)]
            support = states[name].support[int(baked)] @ pose[target][:3, 2]
            times.append(self.rest[name].update(placed=where[name] == target and states[name].released,
                                                contact=support > limits.support_n))
        metrics = dict(near=where["Near"], far=where["Far"], stored=stored, stable_seconds=min(times),
                       coated=sum(b.coated() for b in self.batter.values()))
        return Outcome(not self.failure and min(times) >= limits.stable_s, metrics, self.failure)

    def _sample(self, p, i, cake, pick):
        rot = p.rotation("y", -34.) @ p.vertical(0)
        p.pick("R", pick, (0, 0, 94.), rot, 39., 15.7, 229.)
        # The split can run in either direction. Keep the shaft upright.
        top = p.fixture(cake, self.centre)
        top[:3, :3] = p.rotation("z", 47.*i)
        p.guide("R", pick, top, (0, 0, 57.), 1.28, "over cake")
        p.guide("R", pick, top, (0, 0, 4.), .80, "at crust")
        p.guide("R", pick, top, (0, 0, -25.5), .64, "probe centre")
        p.hold(.24)
        p.look(("first tip", "second tip")[i])
        p.guide("R", pick, top, (0, 0, 39.), .84, "withdraw")
        read = p.pose("Tray")
        read[:3, :3] = read[:3, :3] @ p.rotation("y", 6.)
        p.guide("R", pick, read, (-42.+25.*i, -5., 109.), 1.16 if i else .92, "show tip")
        p.hold(.56, "read "+pick)
        clean = not self.batter[pick].coated()
        p.look(("second cake", "cooling rack")[i])
        slot = p.fixture("Block", self.holes[i])
        p.guide("R", pick, slot, (0, 0, 96.), 1.56, "above block")
        p.guide("R", pick, slot, (0, 0, 51.), .68, "insert point")
        p.guide("R", pick, slot, (0, 0, .7), .92, "store tester")
        p.grip("R", 38., tag="release tester")
        p.move("R", (*slot[:2, 3], 208.), rot=rot, linear=True, t=1., tag="clear tester")
        return clean

    def play_once(self, p):
        p.look("survey tins")
        clean = [self._sample(p, i, cake, pick) for i, (cake, pick) in enumerate(zip(CAKES, PICKS))]
        for i, cake in enumerate(CAKES):
            if clean[i]:
                p.transfer(cake, "Rack", self.shelves[i], side="R", height=23., opening=77., pinch=54.,
                           high=154., drop=1.1, tilt=-33.)
        p.look("cooled")
        p.hold(3.32, "cool on rack")
