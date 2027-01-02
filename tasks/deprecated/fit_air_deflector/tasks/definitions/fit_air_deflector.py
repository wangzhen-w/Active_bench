"""Use a loose till receipt to tell an outlet from a return before fitting the hood."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg

CLIP = "Slip/Clip"
PAPER = ("Slip/Paper", "Slip/End")


class Limits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    lift_mm: PositiveFloat
    offset_mm: PositiveFloat
    yaw_deg: PositiveFloat
    stable_s: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat


class AirConfig(WorkstationConfig):
    assets = {"Floor": "floor_registers", "Slip": "clipped_receipt", "Hood": "vent_deflector"}
    success: Limits


def layout(seed):
    offsets = tuple(sample_xy(seed, key, x, y) for key, x, y in (
        ("registers", 9., 7.), ("clip", 18., 15.), ("hood", 20., 7.)))
    return LayoutKey("air", sample_choice(seed, "duct.supply", range(2)), offsets)


def air_speed(point, supply):
    """Approximate local vertical speed in m/s above a grille, in its own frame.

    A broad outlet stream and shorter-range inflow with a soft edge. The
    calibration represents an ordinary small register, not a CFD solution.
    """
    x, y, z = point
    if z < -.002:
        return 0.
    edge = max(0., min(1., (.061-abs(x))/.022, (.083-abs(y))/.027))
    speed, length = (3.35, .16) if supply else (-2.85, .091)
    return speed*edge/(1.+(max(0., z)/length)**2)


def normal_load(normal, relative_velocity):
    """Signed pressure drag on a 46 × 57 mm piece of paper. SI units."""
    speed = normal @ relative_velocity
    return .5*1.2*1.14*.046*.057*speed*abs(speed)*normal


def covers(pose, limits):
    offset = 1000*np.linalg.norm(pose[:2, 3])
    error = abs(np.degrees(np.arctan2(pose[1, 0], pose[0, 0])))
    good = (offset < limits.offset_mm and abs(pose[2, 3]) < .0016 and error < limits.yaw_deg
            and tilt_deg(pose) < 2.)
    return bool(good), dict(offset_mm=float(offset), yaw_error_deg=float(error))


class FitAirDeflector(BaseTask):
    Config = AirConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        key = layout(seed)
        self.outlet = key.variant
        for k, (x, y) in zip(("Floor", "Slip", "Hood"), key.offsets_mm, strict=True):
            arrange(self.objects[k], self.config.objects[k], dx_mm=x, dy_mm=y)
        self.ports = [local_frame(self.objects["Floor"], "Vent"+str(i)) for i in range(2)]
        for k in ("Hood", "Floor", CLIP, *PAPER):
            report_contacts(stage.GetPrimAtPath("/World/"+k))

    def _bind(self, simulation):
        import torch

        self._body = {k: simulation.scene.rigid_objects["/World/"+k] for k in ("Floor", "Hood", CLIP, *PAPER)}
        device = self._body["Hood"].root_physx_view.get_transforms().device
        self._index = torch.zeros(1, dtype=torch.int32, device=device)

    def settle(self, simulation, steps):
        self._bind(simulation)
        for _ in range(steps):
            self.before_step()
            simulation.step()

    def _reset(self, simulation):
        self._bind(simulation)
        self._contacts = {k: Contacts(simulation, "/World/"+k) for k in self._body if k != "Hood"}
        self._contacts["Hood"] = Contacts(simulation, "/World/Hood", "/World/Floor")
        self._start = {k: body_pose(v) for k, v in self._body.items()}
        self._release = StableRelease(simulation, self.config.success, *self._body.values())
        self._lifted = False
        self._failure = None

    def before_step(self):
        """Pressure acts on the two free paper sections and the inside of the hood."""
        import torch

        floor = body_pose(self._body["Floor"])
        ports = [floor @ frame for frame in self.ports]
        hood = body_pose(self._body["Hood"])
        direction = floor[:3, 2]

        def apply(body, force, centre):
            forces = torch.as_tensor(force[None], dtype=torch.float32, device=self._index.device)
            point = torch.as_tensor(centre[None], dtype=torch.float32, device=self._index.device)
            body.root_physx_view.apply_forces_and_torques_at_position(
                force_data=forces, torque_data=None, position_data=point, indices=self._index, is_global=True)

        outlet = ports[self.outlet][:3, 3]
        delta = hood[:3, :3].T @ (outlet-hood[:3, 3])
        overlap = max(0., 1.-abs(delta[0])/.093)*max(0., 1.-abs(delta[1])/.14)
        diverted = overlap*max(0., 1.-abs(delta[2])/.072)*max(0., hood[:3, 2] @ direction)
        if diverted:
            # Momentum change at the curved outlet. Effective open fraction about 60%.
            force = 1.2*.088*.124*.60*3.35**2*diverted*(direction-hood[:3, 0])
            apply(self._body["Hood"], force, hood[:3, 3]+.036*hood[:3, 2])
        for key in PAPER:
            body = self._body[key]
            pose = body_pose(body)
            centre = pose[:3, 3]+.023*pose[:3, 0]
            velocity = -body.data.root_lin_vel_w[0].detach().cpu().numpy().astype(float)
            for i, grille in enumerate(ports):
                rel = grille[:3, :3].T @ (centre-grille[:3, 3])
                speed = air_speed(rel, i == self.outlet)
                if i == self.outlet:
                    speed *= 1.-diverted
                velocity += speed*direction
            apply(body, normal_load(pose[:3, 2], velocity), centre)

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(v) for k, v in self._body.items()}
        floor = poses["Floor"]
        if corner_motion_mm(floor, self._start["Floor"], (192, 388, 33)) > 6.:
            self._failure = "floor_displaced"
        contacts = {k: view.read(limits.contact_n) for k, view in self._contacts.items()}
        hood = contacts["Hood"]
        if hood.pinched and 1000*(poses["Hood"][2, 3]-self._start["Hood"][2, 3]) > limits.lift_mm:
            self._lifted = True
        fit, metrics = covers(np.linalg.solve(floor @ self.ports[self.outlet], poses["Hood"]), limits)
        # Keep both apertures free of the test strip and its clamp.
        clear = True
        for frame in self.ports:
            for k in (CLIP, *PAPER):
                rel = np.linalg.solve(floor @ frame, poses[k])
                centre = rel[:3, 3]+(.023*rel[:3, 0] if k in PAPER else 0.)
                if abs(centre[0]) < .08 and abs(centre[1]) < .098:
                    clear = False
        released = all(c.released for c in contacts.values())
        stable = self._release.update(placed=fit and self._lifted and released and clear,
                                      contact=hood.support[0] @ floor[:3, 2] > limits.support_n)
        metrics.update(fitted=fit, lifted=self._lifted, paper_clear=clear, released=released,
                       supported=self._release.supported, stable_seconds=stable)
        return Outcome(not self._failure and stable >= limits.stable_s, metrics, self._failure)

    def play_once(self, p):
        rot = p.rotation("y", -20.) @ p.vertical(0)
        rest = p.pose(CLIP)
        p.look("paper clip")
        p.pick("R", CLIP, [0., -6., 43.], rot, 60., 25., 172., lift_view="see the paper")
        grilles = [p.fixture("Floor", f) for f in self.ports]
        rise = []
        for i, frame in enumerate(grilles):
            p.guide("R", CLIP, frame, [-69., 0., 62.], 1.92, f"test grille {i}")
            p.hold(.68, f"read paper {i}")
            tail = p.pose(PAPER[-1])
            corner = tail[:3, 3]+46.*tail[:3, 0]
            rise.append(corner[2]-p.pose(PAPER[0])[2, 3])
        p.look("deflector grip")
        p.guide("R", CLIP, rest, [0, 0, 113], 2.76, "return slip")
        p.guide("R", CLIP, rest, [0, 0, 1.5], 1.12, "lower clip")
        p.grip("R", 60., tag="leave paper")
        p.move("R", rest[:3, 3]+[0., -6., 164.], rot=rot, linear=True, t=1.16)
        p.home("R", t=2.44)
        rot = p.rotation("y", -32.) @ p.vertical(0)
        p.pick("L", "Hood", [0., 10., 72.], rot, 48., 25., 188., lift_view="see both vents")
        outlet = grilles[int(np.argmax(rise))]
        p.guide("L", "Hood", outlet, [0, 0, 56.], 2.92, "centre hood")
        p.guide("L", "Hood", outlet, [0, 0, 1.4], .94, "fit deflector")
        p.grip("L", 45., tag="let go")
        p.move("L", outlet[:3, 3]+[0., 10., 148.], rot=rot, linear=True, t=.92)
        p.home("L", t=2.64)
        p.hold(.6, "clear return")
