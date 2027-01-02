"""Check a slice partway through toasting, finish browning it and serve it flat."""

import numpy as np
from pydantic import Field, PositiveFloat, field_validator

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose,
                                  local_frame, report_contacts)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, tilt_deg

CASE = "Toaster/Housing"
RACK = "Toaster/Carriage"
RIM_POINTS = np.array([(-39., -50.), (39., -50.), (44., -46.), (49., 31.), (46., 42.),
                       (36., 49.), (-36., 49.), (-46., 42.), (-49., 31.), (-44., -46.)])


class ToastLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    golden: tuple[float, float]
    edge_mm: PositiveFloat
    height_mm: PositiveFloat
    tilt_deg: float = Field(gt=0., lt=45.)
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat

    @field_validator("golden")
    @classmethod
    def edible_band(cls, band):
        if not 0. < band[0] < band[1] < 1.:
            raise ValueError("Expected a golden interval between pale (0) and burnt (1)")
        return band


class ToastConfig(WorkstationConfig):
    assets = {"Toaster": "slot_toaster", "Slice": "sandwich_slice", "Plate": "breakfast_plate"}
    success: ToastLimits


def shade(progress):
    """Linear RGB multipliers for both exposed faces. The crust has its own material."""
    knots = (0., .2, .4, .6, .75, .88, 1.)
    channels = ((1., 1., 1., .98, .89, .64, .07),
                (.97, .86, .66, .42, .29, .17, .02),
                (.93, .69, .39, .14, .047, .018, .005))
    return tuple(float(np.interp(progress, knots, values)) for values in channels)


def in_slot(rack_mm, slice_pose):
    """A bottom switch and a bread sensor close the heating circuit."""
    x, y, z = 1000*slice_pose[:3, 3]
    return bool(rack_mm < 6. and abs(x) < 5. and abs(y) < 18. and 70. < z < 85.
                and abs(slice_pose[0, 0]) > .97)


def on_plate(relative, limits):
    """The slice's outline must fit inside the flat well and its transition to the rim."""
    centre = relative[:3, 3]*1000
    edges = centre[:2] + RIM_POINTS @ relative[:2, 1:3].T
    radius = float(np.linalg.norm(edges, axis=1).max())
    height = float(centre[2])
    tilt = float(np.degrees(np.arccos(np.clip(abs(relative[2, 0]), 0., 1.))))
    placed = radius <= limits.edge_mm and abs(height-9.5) <= limits.height_mm and tilt <= limits.tilt_deg
    return placed, dict(edge_mm=radius, height_mm=height, tilt_deg=tilt)


class ToastBread(BaseTask):
    Config = ToastConfig

    @staticmethod
    def layout_key(seed):
        return LayoutKey(setting=sample_choice(seed, "toast.start", (.03, .19, .35, .47)),
                         variant=sample_choice(seed, "toast.rate", (.036, .051, .066)),
                         offsets_mm=(sample_xy(seed, "toast.origin", 14., 12.),
                                     sample_xy(seed, "toast.dish", 15., 12.)))

    def setup(self, stage, *, seed):
        from pxr import UsdShade

        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        for name in self.objects:
            x, y = layout.offsets_mm[1 if name == "Plate" else 0]
            arrange(self.objects[name], self.config.objects[name], dx_mm=x, dy_mm=y)
        toaster, bread = self.objects["Toaster"], self.objects["Slice"]
        housing, rack = toaster.GetChild("Housing"), toaster.GetChild("Carriage")
        for prim in (housing, rack, bread, self.objects["Plate"]):
            report_contacts(prim)

        self._rim = local_frame(housing, "Slot")
        self._bottom = local_frame(toaster, "Carriage")[2, 3]
        self._lever = local_frame(rack, "Lever")
        self._grip = local_frame(bread, "Grip")
        self._half_height = -local_frame(bread, "Base")[2, 3]
        self._well = local_frame(self.objects["Plate"], "Well")
        self._colour = UsdShade.Shader.Get(stage, "/World/Slice/Looks/Crumb/diffuseColor").GetInput("scale")
        self._coils = UsdShade.Shader.Get(stage, "/World/"+CASE+"/Looks/Element/Surface").GetInput("emissiveColor")
        self._lamp = housing.GetChild("Pilot").GetAttribute("inputs:intensity")
        self._glow, self._rating = self._coils.Get(), self._lamp.Get()
        self._initial, self._rate = layout.setting, layout.variant
        self._progress = self._initial
        self._paint()

    def _paint(self):
        from pxr import Gf
        self._colour.Set(Gf.Vec4f(*shade(self._progress), 1.))

    def _power(self, on):
        from pxr import Gf
        self._powered = on
        self._coils.Set(self._glow if on else Gf.Vec3f(0.))
        self._lamp.Set(self._rating if on else 0.)

    def _reset(self, simulation):
        self._sim = simulation
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in (CASE, RACK, "Plate", "Slice")}
        self._sensors = {k: Contacts(simulation, "/World/"+k, "/World/Plate" if k == "Slice"
                                     else "/World/Table/tabletop") for k in self._bodies}
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._table = {k: body_pose(self._bodies[k])[2, 3] for k in (CASE, "Plate")}
        self._supported = dict.fromkeys(self._table, False)
        self._lifted = False
        self._failure = None
        self._progress = self._initial
        self._power(True)
        self._paint()

    def before_step(self):
        case = body_pose(self._bodies[CASE])
        rack = np.linalg.solve(case, body_pose(self._bodies[RACK]))
        bread = np.linalg.solve(case, body_pose(self._bodies["Slice"]))
        on = in_slot(1000*(rack[2, 3]-self._bottom), bread)
        sim = self._sim
        if on:
            # Heating is accelerated. Use the time actually spent in the closed
            # circuit, including interrupted cycles, on both matching faces.
            self._progress += self._rate * sim.settings.dt
        if on != self._powered or (on and (sim.physics_steps+1) % sim.settings.render_interval == 0):
            self._paint()
        if on != self._powered:
            self._power(on)

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(body) for k, body in self._bodies.items()}
        states = {k: sensor.read(limits.contact_n) for k, sensor in self._sensors.items()}
        if self._progress > limits.golden[1]:
            self._failure = "overdone"
        golden = limits.golden[0] <= self._progress <= limits.golden[1]
        above = np.linalg.solve(poses[CASE] @ self._rim, poses["Slice"])
        self._lifted |= bool(states["Slice"].pinched and above[2, 3] >= self._half_height)
        for k, z in self._table.items():
            flat = tilt_deg(poses[k]) < 3. and abs(poses[k][2, 3]-z) < .0015
            self._supported[k] = bool(flat and states[k].released and
                                      (self._supported[k] or states[k].support[0, 2] >= limits.support_n))
        seated, metrics = on_plate(np.linalg.solve(poses["Plate"] @ self._well, poses["Slice"]), limits)
        released = all(s.released for s in states.values())
        placed = (self._lifted and golden and seated and released and all(self._supported.values())
                  and not self._powered)
        load = float(states["Slice"].support[0] @ poses["Plate"][:3, 2])
        duration = self._rest.update(placed=placed, contact=load >= limits.support_n)
        rack_mm = 1000.*(np.linalg.solve(poses[CASE], poses[RACK])[2, 3]-self._bottom)
        metrics.update(browning=self._progress, golden=golden, powered=self._powered, rack_mm=float(rack_mm),
                       lifted=self._lifted, flat=seated, released=released, plate_down=self._supported["Plate"],
                       toaster_down=self._supported[CASE], supported=self._rest.supported, stable_seconds=duration)
        return Outcome(self._failure is None and duration >= limits.stable_s, metrics, self._failure)

    def play_once(self, p):
        """Look at a raised slice, return it if pale and serve once it has browned."""
        p.look("watch the lever")
        lever = p.fixture(RACK, self._lever)[:3, 3]
        left = p.rotation("x", -30.) @ p.vertical(90.)
        p.move("L", lever+[0, 0, 65.], rot=left, gap=47., t=2.32, tag="reach handle")
        p.move("L", lever, rot=left, linear=True, t=.76, tag="at lever")
        p.grip("L", 27.4, t=.36, tag="take lever")
        p.look("inspect the slice")
        previous = None
        inspection = 0
        while True:
            inspection += 1
            p.move("L", lever+[0, 0, 82.], rot=left, linear=True, t=1.12, wait=.56,
                   tag=f"check colour {inspection}")
            # Judge the tint visible on the exposed crumb. Start with a short
            # estimate for a fast toaster and use the change since the last peek
            # to estimate the next interval. Raising the rack cuts the heat.
            if p.pose("Slice")[2, 3] <= p.fixture(CASE, self._rim)[2, 3]:
                raise ValueError("The slice did not rise above the toaster rim")
            green = self._colour.Get()[1]
            if green <= .4:
                break
            pace = .078 if previous is None else (previous[0]-green)/previous[1]
            if pace <= 0.:
                raise ValueError("The slice did not darken after lowering the rack")
            wait = round(float(np.clip((green-.33)/pace, 1., 6.5)), 1)
            previous = green, wait
            p.move("L", lever+[0, 0, 1.], rot=left, linear=True, t=1.04, wait=wait, tag="toast a little longer")
        p.mark("golden")
        p.look("follow the slice")
        grip = p.fixture("Slice", self._grip)[:3, 3]
        right = p.rotation("x", 43.) @ p.vertical(90.)
        high = (*grip[:2], 247.)
        p.move("R", high, rot=right, gap=40., t=2.32, tag="over the slot")
        p.move("R", grip, rot=right, linear=True, t=.84, tag="straddle the slice")
        p.grip("R", 16.6, tag="pinch toast")
        p.move("R", high, rot=right, linear=True, t=1.04, tag="lift clear")
        p.grip("L", 46., t=.36, wait=.2, tag="let go of lever")
        p.look("over the plate")
        plate = p.fixture("Plate", self._well)
        turn = p.rotation("y", -16.) @ right
        p.move("R", (grip[0], -96., 247.), rot=turn, linear=True, t=1.44, tag="clear toaster")
        plate[:3, :3] = p.rotation("z", -12.) @ p.rotation("y", -43.)
        plate[:3, 3] += (8., 8., 104.)
        p.guide("R", "Slice", plate, (0, 0, 0), 1.64, "tip toward plate")
        plate[:3, 3] += (0., 0., -58.)
        p.guide("R", "Slice", plate, (0, 0, 0), .92, "lower the edge")
        p.grip("R", 49., t=.45, wait=.28, tag="release toast")
        p.look("check breakfast")
        tcp = p.chains["R"].fk(p.current("R")[:6])
        p.move("R", tcp[:3, 3]+(-15., -48., 31.), rot=tcp[:3, :3], linear=True, t=.84, tag="clear toast")
        home = {side: np.r_[p.chains[side].home, 0.] for side in ("L", "R")}
        p.interpolate(home, t=2.56, wait=.48, tag="breakfast")
