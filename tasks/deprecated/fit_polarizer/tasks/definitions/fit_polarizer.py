"""Identify a polarising filter with the light from an LCD, then mount it on a camera."""

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg

FILTERS = ("Near", "Far")
FIXTURES = {"Tray": (96, 199, 16), "Phone": (159, 84, 13), "Camera": (84, 160, 88)}
GREY = .4096
# Equal area quadrature over the clear opening. Points are in the plane of the glass.
_ANGLE = (np.arange(16) + .5) * np.pi / 8.
_RADIUS = 22.8 * np.sqrt((np.arange(4) + .5) / 4.)
_APERTURE = np.stack([np.outer(_RADIUS, f(_ANGLE)).ravel() for f in (np.cos, np.sin)])


class Limits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    lift_mm: PositiveFloat
    fixture_mm: PositiveFloat
    stable_s: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat


class CameraConfig(WorkstationConfig):
    assets = {"Tray": "filter_tray", "Phone": "lcd_handset", "Camera": "field_camera",
              **dict.fromkeys(FILTERS, "photographic_filter")}
    success: Limits


def layout(seed):
    offsets = tuple(sample_xy(seed, key, x, y) for key, x, y in (
        ("parts", 14., 11.), ("handset", 12., 8.), ("lens", 12., 11.)))
    return LayoutKey(sample_uniform(seed, "filter.axis", 0., 180.),
                     sample_choice(seed, "filter.kind", range(2)), offsets)


def transmission(relative, axis_deg):
    """Aperture-averaged Malus law near a linearly polarised screen, normal incidence approximation."""
    normal = relative[:3, 2]
    centre = relative[:3, 3]*1000 + normal*6.1
    if abs(normal[2]) < .86 or not 0. < centre[2] < 56.:
        return GREY
    points = centre[:, None] + relative[:3, :2] @ _APERTURE
    # Fade to ambient away from the display. The model is local to the filter,
    # independent of which camera, if any, is watching it.
    inside = (abs(points[0]) < 73.5) & (abs(points[1]) < 38.5) & (points[2] > 0.)
    fraction = np.mean(inside * np.clip((56. - points[2])/42., 0., 1.))
    axis = np.radians(axis_deg)
    projected = relative[:2, :2] @ [np.cos(axis), np.sin(axis)]
    alignment = projected[0]**2 / (projected @ projected)
    return float(GREY + fraction*(.002 + (2*GREY-.004)*alignment - GREY))


def on_seat(relative):
    """Test the pilot and the shoulder. A filter balanced on the lip sits 3 mm too high."""
    x, y, z = relative[:3, 3] * 1000
    return bool(np.hypot(x, y) < 1.95 and abs(z) < .85 and tilt_deg(relative) < 2.)


class FitPolarizer(BaseTask):
    Config = CameraConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        key = layout(seed)
        self._axis = key.setting
        self._polarizer, self._neutral = FILTERS[key.variant], FILTERS[1-key.variant]
        for names, (x, y) in zip((("Tray", *FILTERS), ("Phone",), ("Camera",)), key.offsets_mm, strict=True):
            for name in names:
                arrange(self.objects[name], self.config.objects[name], dx_mm=x, dy_mm=y)
                report_contacts(self.objects[name])
        self._face = local_frame(self.objects["Phone"], "Face")
        self._seat = local_frame(self.objects["Camera"], "Seat")
        self._rests = [local_frame(self.objects["Tray"], "Rest"+str(i)) for i in range(2)]
        self._glass = {name: stage.GetAttributeAtPath(f"/World/{name}/Looks/Glass/Optics.inputs:glass_color")
                       for name in FILTERS}
        self._preview = stage.GetAttributeAtPath(f"/World/{self._polarizer}/Looks/Glass/Surface.inputs:opacity")

    def _reset(self, simulation):
        self._body = {k: simulation.scene.rigid_objects["/World/"+k] for k in self.objects}
        self._contacts = {k: Contacts(simulation, "/World/"+k, "/World/Camera", "/World/Tray")
                          for k in self.objects}
        self._start = {k: body_pose(b) for k, b in self._body.items()}
        self._transmission = GREY
        self._lifted = False
        self._failure = None
        self._release = StableRelease(simulation, self.config.success, *self._body.values())

    def _evaluate(self):
        limits = self.config.success
        poses = {k: body_pose(v) for k, v in self._body.items()}
        ring = poses[self._polarizer]
        light = transmission(np.linalg.solve(poses["Phone"] @ self._face, ring), self._axis)
        if abs(light - self._transmission) > .002 or (light == GREY and light != self._transmission):
            tint = float(np.sqrt(light))  # Two faces of the pane.
            self._glass[self._polarizer].Set((tint, tint, tint))
            self._preview.Set(1.-tint)
            self._transmission = light
        if any(corner_motion_mm(poses[k], self._start[k], dims) > limits.fixture_mm for k, dims in FIXTURES.items()):
            self._failure = "station_displaced"
        touches = {k: view.read(limits.contact_n) for k, view in self._contacts.items()}
        active = touches[self._polarizer]
        if active.pinched and 1000*(ring[2, 3]-self._start[self._polarizer][2, 3]) > limits.lift_mm:
            self._lifted = True
        fitted = on_seat(np.linalg.solve(poses["Camera"] @ self._seat, ring))
        offsets = [np.linalg.solve(poses["Tray"] @ rest, poses[self._neutral]) for rest in self._rests]
        stored = any(np.linalg.norm(t[:3, 3]) < .008 and abs(t[2, 3]) < .001 and tilt_deg(t) < 3. for t in offsets)
        released = all(t.released for t in touches.values())
        stable = self._release.update(placed=fitted and self._lifted and stored and released,
                                      contact=active.support[0] @ poses["Camera"][:3, 2] > limits.support_n)
        metrics = dict(fitted=fitted, lifted=self._lifted, released=released, stored=stored,
                       supported=self._release.supported, stable_seconds=stable, transmission=light)
        return Outcome(not self._failure and stable >= limits.stable_s, metrics, self._failure)

    def play_once(self, p):
        """Compare three orientations. A single pair of readings can agree even on a polariser."""
        rot = p.rotation("y", -16.) @ p.vertical(0)
        screen = p.fixture("Phone", self._face)
        p.look("find filters")
        for i, name in enumerate(FILTERS):
            start = p.pose(name)
            p.pick("L", name, [0., 0., 16.], rot, 78., 56., 115., lift_view="watch screen" if i == 0 else None)
            p.guide("L", name, screen, [0., 0., 74.], 1.88, "over screen")
            p.guide("L", name, screen, [0., 0., 3.], .96, "cover screen")
            tcp = p.chains["L"].fk(p.current("L")[:6])
            readings = []
            for angle in (0, -45, -90):
                if angle:
                    p.move("L", tcp[:3, 3], rot=p.rotation("z", angle) @ tcp[:3, :3],
                           t=1.12, linear=True, tag="turn filter")
                p.hold(.44, f"read {name} {angle}")
                readings.append(float(self._glass[name].Get()[0])**2)
            if np.ptp(readings) > .18:
                p.grip("L", 78., t=.38, wait=.3, tag="rest on phone")
                p.look("lens mount")
                p.move("L", tcp[:3, 3]+[0., 0., 94.], rot=p.rotation("z", -90.) @ tcp[:3, :3],
                       linear=True, t=1.16, tag="clear screen")
                p.home("L", t=2.72)
                p.transfer(name, "Camera", self._seat, height=16.5, opening=78., pinch=56., high=126.,
                           drop=1.2, side="R", tilt=-20., lift_view="fit filter")
                p.hold(.56, "check shoulder")
                return
            p.guide("L", name, screen, [0., 0., 73.], 2.14, "turn back")
            p.guide("L", name, start, [0., 0., 75.], 1.62, "return grey")
            p.guide("L", name, start, [0., 0., 1.], .88, "lower grey")
            p.grip("L", 78., tag="put back")
            p.move("L", start[:3, 3]+[0., 0., 99.], rot=rot, t=.96, linear=True, tag="clear tray")
        raise RuntimeError("Neither filter changed transmission on the display")
