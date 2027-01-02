"""Read a dipped water test strip and save the appropriate descaling setting."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease,
                                  body_pose, local_frame, report_contacts)
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, tilt_deg


LEVELS = (1, 2, 3, 4)
CASE = "Machine/Case"
KEYS = ("Machine/Plus", "Machine/Accept")
GREEN = np.array([.032, .328, .117])
RED = np.array([.75, .012, .042])


class SetupLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    press_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class MachineConfig(WorkstationConfig):
    assets = {"Machine": "espresso_machine", "Cup": "water_tumbler",
              "Strip": "hardness_tester", "Holder": "test_strip_holder"}
    success: SetupLimits


def mineral_content(seed):
    return sample_choice(seed, "tap.hardness", LEVELS)


def submerged(points, level):
    """Samples in the local frame of the 79 mm bore, above the 10 mm floor."""
    return ((np.sum(points[..., :2]**2, axis=-1) < .0395**2)
            & (points[..., 2] > .010) & (points[..., 2] < level))


class Reagent:
    """Separate uptake and development on each patch of the paper indicator."""

    def __init__(self, centres):
        sites = np.array([(0., y, z) for y in (-.004, 0., .004) for z in (-.004, 0., .004)])
        self.points = np.asarray(centres)[:, None, :] + sites
        self.soak_s = np.zeros(4)
        self.develop_s = np.zeros(4)
        self.colours = np.tile(GREEN, (4, 1))

    def step(self, relative, level, hardness, dt):
        local = self.points @ relative[:3, :3].T + relative[:3, 3]
        wet = submerged(local, level).mean(axis=1)
        # A one-second dip wets the fibre bed. Only saturated patches react.
        self.soak_s += dt*wet
        self.develop_s += dt*((self.soak_s >= 1.) & (wet < .1))
        # Accelerate the colour kinetics. The first pads react slightly faster.
        progress = np.clip((self.develop_s-1.98-.38*np.arange(4))/1.08, 0., 1.)
        reacted = progress*(np.arange(4) < hardness)
        self.colours = GREEN + reacted[:, None]*(RED-GREEN)


class Panel:
    """The machine commits exactly what was displayed, including a mistaken level."""

    def __init__(self, initial):
        self.level = initial
        self.saved = None
        self.down = set()

    def update(self, key, travel, touched, threshold):
        if travel < .38:
            self.down.discard(key)
        elif touched and travel >= threshold and key not in self.down:
            self.down.add(key)
            if key == KEYS[0]:
                self.level = self.level % len(LEVELS) + 1
                self.saved = None
            else:
                self.saved = self.level
            return True
        return False


def colour_input(prim, name):
    from pxr import UsdShade
    shader = prim.GetChild("Looks").GetChild(name).GetChild("Surface")
    return UsdShade.Shader(shader).GetInput("diffuseColor")


def paint(shader, colour):
    from pxr import Gf
    shader.Set(Gf.Vec3f(*colour))


class SetWaterHardness(BaseTask):
    Config = MachineConfig

    @staticmethod
    def layout_key(seed):
        return LayoutKey(sample_choice(seed, "machine.setting", LEVELS), mineral_content(seed), (
            sample_xy(seed, "coffee.machine", 9., 10.), sample_xy(seed, "coffee.cup", 13., 11.),
            sample_xy(seed, "coffee.tray", 11., 12.)))

    def _show_display(self):
        for i, light in enumerate(self.bars):
            paint(light, (1., .41, .022) if i+1 == self.panel.level else (.035, .062, .073))
        paint(self.status, (.2, 1., .44) if self.panel.saved else (.017, .055, .053))

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        self.panel = Panel(layout.setting)
        self.hardness = layout.variant
        for names, (dx, dy) in zip((("Machine",), ("Cup",), ("Holder", "Strip")), layout.offsets_mm):
            for name in names:
                arrange(self.objects[name], self.config.objects[name], dx_mm=dx, dy_mm=dy)
        self.links = {k: self.objects[k] for k in ("Cup", "Strip", "Holder")}
        for key in (CASE, *KEYS):
            self.links[key] = self.objects["Machine"].GetChild(key.split("/")[1])
        for link in self.links.values():
            report_contacts(link)
        self.bars = [colour_input(self.links[CASE], f"Bar{i}") for i in range(4)]
        self.status = colour_input(self.links[CASE], "Status")
        self._show_display()
        self.pads = [colour_input(self.links["Strip"], f"Pad{i}") for i in range(4)]
        points = [local_frame(self.links["Strip"], f"Patch{i}")[:3, 3] for i in range(4)]
        self.reagent = Reagent(points)
        self._shown = self.reagent.colours.copy()
        self.level = local_frame(self.links["Cup"], "Level")
        self.slot = local_frame(self.links["Holder"], "Slot")

    def _reset(self, simulation):
        import torch

        self.sim = simulation
        self.bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.links}
        self.probes = {k: Contacts(simulation, "/World/"+k,
                                   "/World/Holder" if k == "Strip" else "/World/Table/tabletop")
                       for k in self.links}
        self.rest = {k: StableRelease(simulation, self.config.success, body)
                     for k, body in self.bodies.items() if k not in KEYS}
        self.buttons = StableRelease(simulation, self.config.success, *(self.bodies[k] for k in KEYS))
        self.starts = {k: body_pose(self.bodies[k])[2, 3] for k in (CASE, "Holder", "Cup")}
        self.failure = None
        # The 62 mm blade is sampled in 2 mm slices. At full depth the meniscus
        # rises by less than half a millimetre, so the free surface is held fixed.
        self.blade = np.zeros((31, 3))
        self.blade[:, 2] = .001*np.arange(1, 62, 2)
        self.index = torch.zeros(1, dtype=torch.int32, device=self.bodies["Strip"].data.root_link_pose_w.device)

    def _water_forces(self, cup, strip):
        """Apply buoyancy and estimated quadratic face drag, with a reaction on the cup."""
        import torch

        sites = self.blade @ strip[:3, :3].T + strip[:3, 3]
        wet = submerged((sites-cup[:3, 3]) @ cup[:3, :3], self.level[2, 3])
        if not wet.any():
            return
        centre = sites[wet].mean(axis=0)
        length = wet.sum()*.002
        cross_section = .0018*.018
        blade = self.bodies["Strip"]
        cup_body = self.bodies["Cup"]
        v = (blade.data.root_lin_vel_w[0]-cup_body.data.root_lin_vel_w[0]).cpu().numpy() @ strip[:3, :3]
        drag = -.5*998.*np.abs(v)*v*np.array([length*.018, length*.0018, cross_section])
        load = strip[:3, :3] @ drag + [0., 0., 998.*9.81*length*cross_section]
        where = torch.as_tensor(centre[None], dtype=torch.float32, device=self.index.device)
        for item, force in ((blade, load), (cup_body, -load)):
            item.root_physx_view.apply_forces_and_torques_at_position(
                force_data=torch.as_tensor(force[None], dtype=torch.float32, device=self.index.device),
                torque_data=None, position_data=where, indices=self.index, is_global=True)

    def before_step(self):
        cup = body_pose(self.bodies["Cup"])
        strip = body_pose(self.bodies["Strip"])
        self._water_forces(cup, strip)
        self.reagent.step(np.linalg.solve(cup, strip), self.level[2, 3], self.hardness, self.sim.settings.dt)
        if (self.sim.physics_steps+1) % self.sim.settings.render_interval == 0:
            for i, colour in enumerate(self.reagent.colours):
                if not np.array_equal(colour, self._shown[i]):
                    paint(self.pads[i], colour)
                    self._shown[i] = colour

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(body) for k, body in self.bodies.items()}
        states = {k: sensor.read(limits.contact_n) for k, sensor in self.probes.items()}
        # At the spill angle the liquid surface first meets the inner lip.
        if tilt_deg(poses["Cup"]) > np.degrees(np.arctan((.085-self.level[2, 3])/.0395)):
            self.failure = "spilled_water"

        travel = []
        for k in KEYS:
            relative = np.linalg.solve(poses[CASE], poses[k])
            travel.append(194.-1000*relative[2, 3])
            if self.panel.update(k, travel[-1], states[k].touched, limits.press_mm):
                self._show_display()
        released = all(states[k].released for k in KEYS)
        times = [self.buttons.update(placed=released and max(travel) < .38, contact=not self.panel.down)]
        for k, z in self.starts.items():
            flat = tilt_deg(poses[k]) < 1.5 and abs(poses[k][2, 3]-z) < .001
            times.append(self.rest[k].update(placed=flat and states[k].released,
                                             contact=states[k].support[0, 2] > limits.support_n))
        offset = np.linalg.solve(poses["Holder"] @ self.slot, poses["Strip"])
        stored = np.linalg.norm(offset[:3, 3]) < .0038 and tilt_deg(offset) < 5.
        times.append(self.rest["Strip"].update(placed=stored and states["Strip"].released,
                                               contact=states["Strip"].support[0, 2] > limits.support_n))
        stable = min(times)
        confirmed = self.panel.saved is not None
        metrics = dict(level=self.panel.level, confirmed=confirmed, stored=stored, stable_seconds=stable,
                       plus_mm=travel[0], ok_mm=travel[1], red_squares=int(sum(c[0] > c[1] for c in self._shown)))
        success = self.panel.saved == self.hardness and stable >= limits.stable_s
        return Outcome(not self.failure and success, metrics, self.failure)

    def _press(self, p, name, approach):
        r = p.rotation("y", -34.) @ p.vertical(0)
        centre = p.pose(name)[:3, 3]
        if approach:
            p.move("L", centre+[-3, 0, 68.], rot=r, gap=0., t=2.42, tag="over keypad")
        p.move("L", centre+[-3, 0, 28.], rot=r, linear=True, t=.62, tag="approach key")
        p.move("L", centre+[-3, 0, 13.45], rot=r, linear=True, t=.48, wait=.16, tag="click")
        p.move("L", centre+[-3, 0, 38.], rot=r, linear=True, t=.52, tag="release key")

    def play_once(self, p):
        p.look("find strip")
        rot = p.rotation("y", -36.) @ p.vertical(0)
        p.pick("R", "Strip", (0, 0, 93.), rot, 38., 15.8, 229.)
        cup = p.fixture("Cup", self.level)
        edge = cup.copy()
        edge[:3, :3] = cup[:3, :3] @ p.rotation("z", 57.)
        p.guide("R", "Strip", edge, (0, 0, 56.), 1.92, "over cup")
        p.guide("R", "Strip", edge, (0, 0, -55.), 1., "immerse")
        p.hold(1.08, "dip")
        p.look("inspect strip")
        p.guide("R", "Strip", edge, (0, 0, 45.), 1.04, "withdraw")
        read = cup.copy()
        read[:3, :3] = read[:3, :3] @ p.rotation("z", -21.) @ p.rotation("y", 8.)
        p.guide("R", "Strip", read, (-4., -16., 56.), 1.56, "face strip")
        p.hold(1.04, "develop")
        p.hold(1.44, "read strip")
        # Use only the colours now on the exposed strip and the lit menu value.
        level = sum(pad.Get()[0] > pad.Get()[1] for pad in self.pads)
        p.guide("R", "Strip", cup, (0, 0, 56.), .92, "straighten")
        home = p.fixture("Holder", self.slot)
        p.guide("R", "Strip", home, (0, 0, 99.), 1.52, "carry back")
        p.guide("R", "Strip", home, (0, 0, 54.), .76, "engage slot")
        p.guide("R", "Strip", home, (0, 0, 1.2), .94, "lower tester")
        p.grip("R", 38., tag="let go")
        p.look("turn to machine")
        p.move("R", (*home[:2, 3], 216.), rot=rot, linear=True, t=1., tag="clear tester")
        p.home("R", t=2.4)
        p.look("inspect controls")
        p.hold(2.68, "read setting")
        if not level:
            raise ValueError("No red patches developed on the strip")
        initial = self.panel.level
        for i in range((level-initial) % 4):
            self._press(p, KEYS[0], approach=i == 0)
        self._press(p, KEYS[1], approach=initial == level)
        p.home("L", t=2.44)
        p.look("confirm setting")
        p.hold(3.1, "saved")
