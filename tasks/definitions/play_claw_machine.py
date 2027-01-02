"""A coin buys one descent. The winch only senses the cable and the physical controls."""

from contextlib import ExitStack, contextmanager

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, TaskConfig, body_pose, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.settling import settle_bodies
from tasks.core.transfer_task import arrange

FRONT = ("Bear", "Kitten", "Penguin", "Bunny")
# Keep each animal recognisable across dye lots.
COATS = {
    "Bunny2": "cream", "Bunny3": "pink", "Bunny4": "cream", "Bunny7": "pink",
    "Kitten2": "honey", "Kitten4": "cream", "Kitten6": "cream", "Kitten7": "honey",
    "Kitten8": "cream", "Frog2": "mint", "Frog4": "mint", "Frog5": "mint",
    "Penguin2": "blue", "Penguin4": "blue", "Penguin6": "blue", "Penguin9": "blue",
}


class PrizeLimits(Config):
    contact_n: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class CraneConfig(TaskConfig):
    success: PrizeLimits


def layout(seed):
    return sample_choice(seed, "crane.seat", range(4))


def ramp(time, start, duration):
    u = min(1., max(0., (time - start) / duration))
    return u*u*(3. - 2.*u)


class CraneController:
    """Speed control at the stick, slack switch on the winch, one cam cycle per coin."""

    home = np.array([222., -63.])
    chute = np.array([119., 222.])
    lower_mm = np.array([114., -218.])
    upper_mm = np.array([316., 63.])
    short_mm = 181.
    long_mm = 516.
    open_deg = -26.
    release_deg = -36.

    def __init__(self):
        self.xy = self.home.copy()
        self.cable_mm = self.short_mm
        self.elapsed = None
        self.stop = None
        self.take_up_mm = self.short_mm
        self.slack_s = 0.

    def advance(self, dt, stick_mm, key_mm, span_mm):
        if self.elapsed is None:
            if key_mm < 3.5:
                speed = 16. * np.sign(stick_mm)*np.clip(np.abs(stick_mm) - 2.2, 0., 8.)
                self.xy = np.clip(self.xy + speed * dt, self.lower_mm, self.upper_mm)
                return self.xy, self.short_mm, self.open_deg
            self.elapsed = 0.
        self.elapsed += dt
        if self.stop is None:
            self.slack_s = self.slack_s+dt if self.cable_mm-span_mm > 6. else 0.
            self.cable_mm = self.short_mm+(self.long_mm-self.short_mm)*ramp(self.elapsed, 0., 1.75)
            if self.slack_s < .032 and self.cable_mm < self.long_mm:
                return self.xy, self.cable_mm, self.open_deg
            self.stop = self.elapsed
            # Wind out the slack and ease the loaded shoes off the felt
            # during closure. Otherwise static friction can hold all three
            # tines open until the main lift, when they snap shut together.
            self.take_up_mm = np.clip(span_mm-14., self.short_mm, self.cable_mm)
        t = self.elapsed-self.stop
        # Close progressively while the shoes slide under the prize. Start
        # the main lift in the last 70 ms of closure, before moving sideways.
        length = (self.cable_mm + (self.take_up_mm-self.cable_mm)*ramp(t, .035, .56)
                  + (self.short_mm-self.take_up_mm)*ramp(t, .89, 1.72))
        # Spread the tines fully over the chute before returning to travel width.
        opening = (self.open_deg*(1.-ramp(t, .08, .88))
                   + self.release_deg*ramp(t, 7.35, .48)
                   + (self.open_deg-self.release_deg)*ramp(t, 8.87, .49))
        xy = self.xy+ramp(t, 2.94, 3.9)*(self.chute-self.xy)
        return xy, length, opening


class PlayClawMachine(BaseTask):
    Config = CraneConfig

    @contextmanager
    def simulation_options(self, stage):
        """Allow rays through the cabinet panes and shelf for this episode only."""
        import carb

        settings = carb.settings.get_settings()
        overrides = stage.GetMetadataByDictKey("customLayerData", "renderSettings") or {}
        with ExitStack() as restore:
            for name in ("maxBounces", "maxSpecularAndTransmissionBounces"):
                if f"rtx:rtpt:{name}" in overrides:
                    continue
                key = f"/rtx/rtpt/{name}"
                previous = settings.get(key)
                if previous is None:
                    restore.callback(settings.destroy_item, key)
                else:
                    restore.callback(settings.set, key, previous)
                settings.set(key, 8)
            yield

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom, UsdPhysics

        super().setup(stage, seed=seed)
        dx, dy = sample_xy(seed, "arcade.cabinet", 5, 7)
        config = self.config.objects
        crane = self.objects["Crane"]
        arrange(crane, config["Crane"], dx_mm=dx, dy_mm=dy)
        mounting = UsdGeom.XformCommonAPI(crane).GetXformVectors(0)
        origin = np.asarray(mounting[0])
        angle = float(mounting[1][2])
        turn = Gf.Rotation(Gf.Vec3d.ZAxis(), angle)
        shift = sample_xy(seed, "crane.pile", 11., 13.)
        seats = list(FRONT)
        pick = layout(seed)
        seats[0], seats[pick] = seats[pick], seats[0]
        for name, toy in self.objects.items():
            if name == "Crane":
                continue
            if name in COATS:
                toy.GetVariantSet("coat").SetVariantSelection(COATS[name])
            spec = config[seats[FRONT.index(name)]] if name in FRONT else config[name]
            x, y, z = spec.position
            jitter = 4. if x > .42 else 7.
            jx, jy = sample_xy(seed, name+".drift", jitter, jitter)
            if name in FRONT:
                jx, jy = jx+shift[0], jy+shift[1]
            yaw = angle + spec.yaw + sample_uniform(seed, name+".turn", -20., 20.)
            xf = UsdGeom.XformCommonAPI(toy)
            local = Gf.Vec3d(x+.001*jx, y+.001*jy, z)
            loose = .9 < z < 1.
            roll = sample_uniform(seed, name+".roll", -26., 26.) if loose else 0.
            pitch = sample_uniform(seed, name+".pitch", -23., 27.) if loose else 0.
            xf.SetRotate(Gf.Vec3f(roll, pitch, yaw))
            centre = Gf.Vec3d(*origin) + turn.TransformDir(local)
            if loose:
                # Tip the top layer about the stuffed core, keeping it clear
                # of the back panel and the acrylic lip during stocking.
                core = Gf.Vec3d(0., 0., .05)
                centre += core - UsdGeom.Xformable(toy).GetLocalTransformation().TransformDir(core)
            xf.SetTranslate(centre)
        bear = self.objects["Bear"]
        report_contacts(bear)
        self._com = np.r_[UsdPhysics.MassAPI(bear).GetCenterOfMassAttr().Get(), 1.]
        case = crane.GetChild("Case")
        self._lit = case.GetPrimAtPath("Looks/Digit/Surface").GetAttribute("inputs:emissiveColor").Get()
        self._segments = case.GetPrimAtPath("Looks/ExtraSegments/Surface").GetAttribute("inputs:emissiveColor")
        self._motors = []
        for name in ("Travel", "Traverse", "Grip0", "Grip1", "Grip2"):
            drive = UsdPhysics.DriveAPI(crane.GetChild(name), "angular" if name.startswith("Grip") else "linear")
            self._motors.append(drive.GetTargetPositionAttr())
        cable = UsdPhysics.DistanceJoint(crane.GetChild("Cable"))
        self._cable = cable.GetMaxDistanceAttr()
        self._outlet = np.array(cable.GetLocalPos0Attr().Get())
        self._eye = np.r_[cable.GetLocalPos1Attr().Get(), 1.]
        wire = UsdGeom.Xformable(crane.GetChild("Trolley").GetChild("Wire"))
        _, self._orient = wire.GetOrderedXformOps()
        self._leads = []
        for child in wire.GetPrim().GetChildren():
            points = UsdGeom.BasisCurves(child).GetPointsAttr()
            template = np.array(points.Get())
            self._leads.append((points, template, template[:, 2]/abs(template[-1, 2])))

    def settle(self, simulation, steps):
        # The loose layer rolls off the shoulders below it while the
        # cabinet is stocked. Wait for the last prize, not just the bear.
        toys = {"/World/" + name: 145. for name in self.objects if name != "Crane"}
        settle_bodies(simulation, steps, toys)

    def _reset(self, simulation):
        self._dt = simulation.settings.dt
        self._case = simulation.scene.rigid_objects["/World/Crane/Case"]
        self._bear = simulation.scene.rigid_objects["/World/Bear"]
        self._links = {name: simulation.scene.rigid_objects["/World/Crane/"+name]
                       for name in ("Stick", "Button", "Head", "Trolley")}
        others = ["/World/"+key for key in self.objects if key not in ("Crane", "Bear")]
        self._contacts = Contacts(simulation, "/World/Bear", "/World/Crane/Case",
                                  *(f"/World/Crane/Finger{i}" for i in range(3)), *others)
        # A compliant contact can shift by 0.05 mm or rotate by a fraction
        # of a degree in one solver tick. Average speeds over two camera
        # frames. Release, containment and support still gate every tick.
        self._rest = StableRelease(simulation, self.config.success, self._bear, speed_window_s=.08)
        self.controller = CraneController()
        # The USD limit excludes the solver allowance. Apply the same offset
        # to every drum command, leaving the slack switch in physical lengths.
        self._allowance = .001*self.controller.short_mm-self._cable.Get()
        self._last = tuple(s.Get() for s in [*self._motors, self._cable])
        self._hoisted = self._over_chute = self._delivered = False
        self._wire = None

    def before_step(self):
        from pxr import Gf, Vt

        case = body_pose(self._case)
        stick = np.linalg.solve(case, body_pose(self._links["Stick"]))
        lever = 73.*stick[:2, 2]
        button = np.linalg.solve(case, body_pose(self._links["Button"]))
        key = 826. - button[2, 3]*1000
        head = np.linalg.solve(body_pose(self._links["Trolley"]), body_pose(self._links["Head"]))
        wire = (head @ self._eye)[:3] - self._outlet
        span = float(np.linalg.norm(wire))
        if self._wire is None or np.linalg.norm(self._wire-wire) > .0001:
            self._wire = wire
            turn = Gf.Rotation(-Gf.Vec3d.ZAxis(), Gf.Vec3d(*wire))
            self._orient.Set(Gf.Quatf(turn.GetQuat()))
            for attr, points, fraction in self._leads:
                points[:, 2] = span*fraction
                attr.Set(Vt.Vec3fArray.FromNumpy(points))

        idle = self.controller.elapsed is None
        xy, cable, grip = self.controller.advance(self._dt, lever, key, span*1000)
        if idle and self.controller.elapsed is not None:
            self._segments.Set(self._lit)
        x, y = (xy-self.controller.home)*.001
        targets = (x, y, grip, grip, grip, cable*.001-self._allowance)
        for attr, old, new in zip([*self._motors, self._cable], self._last, targets):
            if abs(new - old) > 1e-8:
                attr.Set(float(new))
        self._last = targets

    def _evaluate(self):
        limits = self.config.success
        local = np.linalg.solve(body_pose(self._case), body_pose(self._bear))
        x, y, z = 1000*(local @ self._com)[:3]
        contact = self._contacts.read(limits.contact_n)
        fingers = contact.support[1:4]
        self._hoisted |= bool(z > 970 and fingers[:, 2].max() > limits.contact_n)
        in_chute = 22 < x < 224 and 132 < y < 326
        self._over_chute |= bool(z > 900 and in_chute)
        # Prizes can also be nudged off the rim during a paid play. The
        # cabinet detects passage through the chute in either case.
        spent = self.controller.elapsed is not None
        self._delivered |= bool(spent and in_chute and 610 < z < 765)
        # A prize on the rim, still held in the claw or hung in the duct is inaccessible.
        inside = 8 < x < 296 and 106 < y < 326 and 324 < z < 457
        # Two prizes may fall together. The other plush can support the bear in the bin.
        supported = contact.support[0, 2] + contact.support[4:, 2].sum() > limits.contact_n
        free = contact.released and np.linalg.norm(fingers, axis=1).max() < limits.contact_n
        stable = self._rest.update(placed=self._delivered and inside and free, contact=supported)
        return Outcome(stable >= limits.stable_s, dict(
            coin_spent=spent, lifted=self._hoisted, over_chute=self._over_chute, through_chute=self._delivered,
            prize_x_mm=float(x), prize_y_mm=float(y), prize_z_mm=float(z), in_return=bool(inside),
            released=bool(free), supported=self._rest.supported, stable_s=stable))

    def play_once(self, p):
        """Steer each axis by observation. Let the load stop swinging before pressing GO."""
        p.look("front glass")
        case = p.pose("Crane/Case")
        axes = case[:3, :3]
        rot = axes @ p.rotation("y", -37) @ p.vertical(0)
        centre = p.pose("Crane/Stick")[:3, 3] + [0, 0, 73]
        p.move("L", centre+[0, 0, 51], gap=54, rot=rot, t=2.28)
        p.move("L", centre, rot=rot, t=.76, linear=True)
        p.grip("L", 31, tag="take stick")
        for axis in (1, 0):
            if axis == 0:
                p.look("side glass")
            unit = axes[:, axis]
            # Aim at the projected centre of the stuffed body. Its feet
            # sit forward of the belly, and the bear may be leaning.
            bear = p.pose("Bear")
            point = bear[:3, 3] + bear[:3, :3] @ (1000. * self._com[:3])
            # A tilted prize can lean beyond the rail. Let the carriage
            # coast to its stop instead of driving into it and swinging the claw.
            position = unit @ (point - case[:3, 3])
            reachable = np.clip(position, CraneController.lower_mm[axis], CraneController.upper_mm[axis])
            goal = unit @ case[:3, 3] + reachable
            direction = np.sign(goal - unit @ p.pose("Crane/Trolley")[:3, 3])
            offset = unit*direction*8.
            p.move("L", centre+offset, rot=rot, t=.28, wait=0, linear=True, tag=f"steer {axis}")
            # The stick takes .28 s to come back to neutral. Estimate the
            # remaining travel at the observed speed, including the different
            # coast times of the trolley and bridge under the hanging load.
            coast = .18 if axis == 1 else .13
            # Use the nearest control tick for a free target. At a travel
            # limit, make sure the claw can reach it before easing off.
            if reachable == position:
                coast += .02
            previous = unit @ p.pose("Crane/Trolley")[:3, 3]
            for _ in range(75):
                p.hold(.04)
                current = unit @ p.pose("Crane/Trolley")[:3, 3]
                velocity = (current - previous) / .04
                if direction*(goal - current - coast*velocity) <= 0:
                    break
                previous = current
            p.move("L", centre, rot=rot, t=.28, wait=.36, linear=True, tag=f"align {axis}")
        p.grip("L", 53)
        p.move("L", centre+[0, 0, 54], rot=rot, t=.64, linear=True)
        # Follow the hands back to the console. The right hand can press
        # GO without reaching across the stick or blocking the camera.
        p.look("drop key")
        p.home("L", t=2.04)
        button = p.pose("Crane/Button")[:3, 3]
        p.move("R", button+[-5, 0, 63], gap=2, rot=rot, t=2.28, tag="over button")
        p.move("R", button+[-5, 0, 16.3], rot=rot, t=.8, linear=True, tag="press")
        p.move("R", button+[-5, 0, 67], rot=rot, t=.56, linear=True)
        p.look("follow claw")
        p.home("R", t=2.04)
        p.hold(3.88, tag="carry")
        p.hold(2.68, tag="over chute")
        p.look("return bin")
        p.hold(.68, tag="prize")
