"""Find a lost hex nut and fasten the blades of a pair of dressmaking shears."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg


PITCH_MM = 1.0
# Positions in table mm, then barrel yaw and downward pitch in degrees.
# Sweep three overlapping strips. The front rim clears the loose part on
# both return crossings, including when it lies under the centre of the lamp.
SEARCH = (
    ((-307., 174., 38., -28., 14.), 1.88, "start beam"),
    ((-307., -87., 38., -28., 14.), 2.84, "near pass"),
    ((-265., -107., 36., -16., 5.), .80, "raise beam"),
    ((-265., 109., 36., -16., 5.), 2.24, "middle pass"),
    ((-220., 40., 35., 0., 1.), .88, "reach further"),
    ((-220., -137., 35., 0., 1.), 1.84, "compare shadows"),
)


def light_for_shadow(x, y):
    """Bring the beam back to the shadow without crowding the camera arm."""
    fraction = np.clip((-x-87.)/74., 0., 1.)
    yaw, pitch = -28.*fraction, 14.*fraction
    a, b = np.radians([yaw, pitch])
    lens = 59.4*np.cos(b)
    lamp_x = np.clip(x-(80.+lens)*np.cos(a), -307., -218.)
    reach = (x-lamp_x)/np.cos(a)-lens
    lamp_y = y-(x-lamp_x)*np.tan(a)
    lamp_z = 22.5 + 59.4*np.sin(b) + .1*max(0., reach-100.)
    return lamp_x, lamp_y, lamp_z, yaw, pitch


class RecoveryLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat
    turns: PositiveFloat
    travel_mm: PositiveFloat
    lift_mm: PositiveFloat
    axis_mm: PositiveFloat
    tilt_deg: PositiveFloat
    seat_mm: PositiveFloat
    station_motion_mm: PositiveFloat


class RepairConfig(WorkstationConfig):
    assets = {"Nut": "pivot_nut", "Cloth": "folded_wool", "Torch": "inspection_torch",
              "Pivot": "shear_pivot", "Blade": "shear_blade", "Machine": "sewing_machine",
              "Tape": "tailor_tape", "Chalk": "tailor_chalk"}
    success: RecoveryLimits


def azimuth(pose):
    return np.arctan2(pose[1, 0], pose[0, 0])


class Engagement:
    """Measure net clockwise turns and advance along the M8 x 1 pivot."""

    def __init__(self):
        self.last = None
        self.start_z = 0.
        self.turns = self.travel_mm = 0.

    def update(self, relative):
        x, y, z = 1000 * relative[:3, 3]
        if np.hypot(x, y) > .7 or tilt_deg(relative) > 6. or not -.4 < z < 3.2:
            self.last = None
            self.turns = self.travel_mm = 0.
            return
        angle = azimuth(relative)
        if self.last is not None:
            delta = self.last - angle
            self.turns += float(np.arctan2(np.sin(delta), np.cos(delta)) / (2*np.pi))
            self.travel_mm = float(self.start_z - z)
        # Reset at a new entry or on losing the lead. Allow clearance between
        # flanks but no credit for spinning in place or just pushing down.
        entering = abs(self.turns) < .005 and self.travel_mm > .01
        if self.last is None or entering or abs(self.turns * PITCH_MM - self.travel_mm) > .38:
            self.turns = self.travel_mm = 0.
            self.start_z = z
        self.last = angle


class RecoverScrew(BaseTask):
    Config = RepairConfig

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        # Leave room for the right gripper to lift vertically. The furthest
        # reachable point on each strip lies 485 mm from the (-450, -300)
        # shoulder. The near edge leaves room to rake the cloth with the lamp.
        nut = self.config.objects["Nut"]
        dy = sample_uniform(seed, "Nut.y", -107., 115.)
        lateral = 1000*nut.position[1] + dy + 300.
        far = np.sqrt(485.**2 - lateral**2) - 450.
        dx = sample_uniform(seed, "Nut.x", -121., far - 1000*nut.position[0])
        yaw = sample_uniform(seed, "Nut.yaw", -30., 30.)
        arrange(self.objects["Nut"], nut, dx_mm=dx, dy_mm=dy, yaw_deg=yaw)
        for key, width, depth, rotation in (("Cloth", 4, 12, .65), ("Torch", 16, 22, 0.),
                                            ("Tape", 14, 16, 8.), ("Chalk", 12, 15, 18.)):
            x, y = sample_xy(seed, key, width, depth)
            angle = sample_uniform(seed, key+".yaw", -rotation, rotation)
            arrange(self.objects[key], self.config.objects[key], dx_mm=x, dy_mm=y, yaw_deg=angle)
        x, y = sample_xy(seed, "shears", 10, 9)
        yaw = sample_uniform(seed, "shears.yaw", -4., 4.)
        for name in ("Pivot", "Blade"):
            arrange(self.objects[name], self.config.objects[name], dx_mm=x, dy_mm=y, yaw_deg=yaw)
        for name in ("Nut", "Pivot", "Blade"):
            report_contacts(self.objects[name])
        self.seat = local_frame(self.objects["Pivot"], "Seat")
        self.face = local_frame(self.objects["Blade"], "Seat")
        torch = self.objects["Torch"]
        self._height = local_frame(torch, "Switch")[2, 3]
        self._light = torch.GetChild("Barrel").GetChild("Beam").GetAttribute("inputs:intensity")
        self._emitter = stage.GetPrimAtPath("/World/Torch/Barrel/Looks/Lamp/Surface").GetAttribute(
            "inputs:emissiveColor")

    def _reset(self, simulation):
        bodies = simulation.scene.rigid_objects
        self._nut, self._blade, self._pivot = [bodies["/World/"+key] for key in ("Nut", "Blade", "Pivot")]
        self._nut_contact = Contacts(simulation, "/World/Nut", "/World/Blade")
        self._blade_contact = Contacts(simulation, "/World/Blade", "/World/Pivot")
        self._pivot_contact = Contacts(simulation, "/World/Pivot")
        self._release = StableRelease(simulation, self.config.success, self._nut, self._blade, self._pivot)
        self._home = body_pose(self._pivot)
        self._initial_z = body_pose(self._nut)[2, 3]
        self._lifted = False
        self._thread = Engagement()
        self._bearing = 0.
        self._torch = bodies["/World/Torch/Barrel"]
        self._switch = bodies["/World/Torch/Switch"]
        self._pressed = False
        self._clicks = 0

    def before_step(self):
        """Toggle once on the downstroke, then wait for the button to spring back."""
        from pxr import Gf

        barrel = body_pose(self._torch)
        height = barrel[:3, 2] @ (body_pose(self._switch)[:3, 3]-barrel[:3, 3])
        travel = self._height - height
        if travel < .00036:
            self._pressed = False
        elif travel >= .00145 and not self._pressed:
            self._pressed = True
            self._clicks += 1
            on = not self._light.Get()
            # An unnormalised 3.1 mm disk gives about 63 cd on axis.
            self._light.Set(8.4e6 if on else 0.)
            self._emitter.Set(Gf.Vec3f(5., 4.9, 4.7) if on else Gf.Vec3f(0.))

    def _evaluate(self):
        limits = self.config.success
        nut = body_pose(self._nut)
        pivot = body_pose(self._pivot)
        blade = body_pose(self._blade) @ self.face
        stud = pivot @ self.seat
        rel = np.linalg.solve(stud, nut)
        bore = np.linalg.solve(stud, blade)
        gap = float(1000 * np.linalg.solve(blade, nut)[2, 3])
        axis = float(1000 * np.linalg.norm(rel[:2, 3]))
        self._lifted |= bool(1000 * (nut[2, 3] - self._initial_z) >= limits.lift_mm)
        self._thread.update(rel)
        engaged = self._thread.turns >= limits.turns and self._thread.travel_mm >= limits.travel_mm
        aligned = axis <= limits.axis_mm and tilt_deg(rel) <= limits.tilt_deg and abs(gap) <= limits.seat_mm
        motion = corner_motion_mm(pivot, self._home, (300, 130, 14))
        seated = (np.linalg.norm(bore[:2, 3])*1000 < 1.2 and abs(bore[2, 3])*1000 < limits.seat_mm
                  and tilt_deg(bore) < 1. and motion <= limits.station_motion_mm)
        head = self._nut_contact.read(limits.contact_n)
        blade_touch = self._blade_contact.read(limits.contact_n)
        released = head.released and blade_touch.released and self._pivot_contact.read(limits.contact_n).released
        pressure = float(head.support[0] @ blade[:3, 2])
        support = float(blade_touch.support[0] @ pivot[:3, 2])
        seconds = self._release.update(placed=self._lifted and engaged and aligned and seated and released,
                                       contact=min(pressure, support) >= limits.support_n)
        # Sleeping rigid bodies no longer report forces. Keep a representative
        # bearing load for this uninterrupted supported release only.
        if not self._release.supported:
            self._bearing = 0.
        elif pressure >= limits.support_n:
            self._bearing = pressure
        metrics = dict(turns=self._thread.turns, travel_mm=self._thread.travel_mm, lifted=self._lifted,
                       axis_error_mm=axis, seat_gap_mm=gap, tilt_deg=tilt_deg(rel), blade_seated=bool(seated),
                       station_motion_mm=motion, released=released, supported=self._release.supported,
                       bearing_n=self._bearing, stable_seconds=seconds, switch_clicks=self._clicks,
                       light_on=bool(self._light.Get()))
        return Outcome(seconds >= limits.stable_s, metrics)

    @staticmethod
    def _click(p, *, on):
        button = p.pose("Torch/Switch")[:3, 3]
        p.move("L", button+[0, 0, 43], gap=0., t=2.24 if on else 1.32, tag="reach button")
        p.move("L", button+[0, 0, 18], t=.52, linear=True, tag="over button")
        p.move("L", button+[0, 0, 12.7], t=.32, wait=.16, linear=True, tag="switch on" if on else "switch off")
        p.move("L", button+[0, 0, 46], t=.6, wait=.28, linear=True, tag="release button")

    def play_once(self, p):
        p.look("look over table")
        self._click(p, on=True)
        torch = p.pose("Torch/Barrel")
        grip = p.rotation("y", -13) @ p.vertical(0)
        p.pick("L", "Torch/Barrel", (-9, 0, 4.), grip, 42., 23.1, 76.)
        p.look("raking light")

        def illuminate(point, seconds, tag):
            x, y, z, yaw, pitch = point
            frame = np.eye(4)
            frame[:3, :3] = p.rotation("z", yaw) @ p.rotation("y", pitch)
            frame[:3, 3] = x, y, z
            p.guide("L", "Torch/Barrel", frame, (0, 0, 0), seconds, tag)

        # Finish the whole search before using ground truth for the close pass.
        for point, seconds, tag in SEARCH:
            illuminate(point, seconds, tag)
        spot = light_for_shadow(*p.pose("Nut")[:2, 3])
        illuminate(spot, 2.52, "shadow")
        p.hold(.8)
        # Keep the elbow behind the camera wrist on the way back to the torch rest.
        illuminate((-240., max(70., spot[1]), 39., 0., 0.), 1.88, "clear camera")
        p.guide("L", "Torch/Barrel", torch, (0, 0, 21.), 1.28, "return light")
        p.guide("L", "Torch/Barrel", torch, (0, 0, .6), .68, "lower light")
        p.grip("L", 40., t=.44, tag="release light")
        p.move("L", (*p.tcp("L")[:2, 3], 92.), rot=grip, linear=True, t=.94, tag="clear light")
        self._click(p, on=False)
        p.home("L", t=2.08)
        p.look("close look")
        self._fasten(p)
        p.look("check pivot")

    def _fasten(self, p):
        height, pinch = 15.1, 12.1
        seat = p.fixture("Pivot", self.seat)
        grasp = (np.degrees(azimuth(p.pose("Nut")))+30.) % 60. - 30.
        start = 88.
        p.pick("R", "Nut", (0, 0, height), p.vertical(grasp), 27., pinch, 38.)
        pos = seat[:3, 3]
        p.move("R", pos+[0, 0, 64.], yaw=start, t=2.6, linear=True, tag="over stud")
        p.look("side of stud")
        phase = azimuth(np.linalg.solve(seat, p.pose("Nut"))) % (2*np.pi)
        target = seat.copy()
        target[:3, :3] = seat[:3, :3] @ p.rotation("z", np.degrees(phase))
        p.guide("R", "Nut", target, (0, 0, 7.), 1.24, "align nut")
        entry_mm = 2. + PITCH_MM * phase/(2*np.pi)
        p.guide("R", "Nut", target, (0, 0, entry_mm), .8, "start thread")
        # Regrip after half a turn on the opposite pair of flats. Stay just
        # short of 180 degrees so the Cartesian interpolator has a unique arc.
        turns_left = entry_mm / PITCH_MM + .07
        # Take up axial play against the thread flank as we begin turning.
        # Otherwise the nut can tip when the pads open for the first time.
        take_up = .105
        while turns_left > .005:
            pos = p.fixture("Pivot", self.seat)[:3, 3]
            remaining = p.pose("Nut")[2, 3] - pos[2]
            turn = min(179.8/360., turns_left)
            turns_left -= turn
            # Track the actual vertical grip offset after each new clasp.
            z = p.chains["R"].fk(p.current("R")[:6])[2, 3] - min(remaining+.04, PITCH_MM*turn+take_up)
            take_up = 0.
            p.move("R", (*pos[:2], z), yaw=start-360.*turn, t=2.48, linear=True, tag="tighten nut")
            p.grip("R", 21., t=.32, tag="let go")
            if turns_left > .005:
                remaining = p.pose("Nut")[2, 3] - pos[2]
                p.move("R", pos+[0, 0, height+remaining], yaw=start, t=2.56, linear=True, tag="reset wrist")
                p.grip("R", pinch, t=.32, tag="grip flats")
        p.move("R", (*pos[:2], 110.), t=1.28, rot=p.tcp("R")[:3, :3], linear=True, tag="clear blade")
        p.home("R", t=2.08)
