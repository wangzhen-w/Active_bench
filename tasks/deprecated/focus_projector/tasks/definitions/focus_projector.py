"""Focus a holiday slide by watching the picture while turning a mechanical focus wheel."""

from contextlib import contextmanager
from functools import lru_cache
from itertools import count
from math import atan2, degrees

import numpy as np
from PIL import Image, ImageFilter
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import (BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose,
                                  local_frame, report_contacts)
from tasks.core.contact_sensors import Contacts
from tasks.core.sightlines import arm_bounds, arm_solids, sightlines
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm, tilt_deg

BASE = "Projector/Body"
WHEEL = "Projector/Wheel"
SIZES = {BASE: (198., 222., 95.), "Screen": (174., 646., 436.)}
PUPIL_MM = 34.
THROW = .450
CLOTH = (.584, .346)
OFFSET = .168  # centre above the lens at the nominal throw
DEFOCUS = 2.12  # incident vergence error in dioptres, equal on both sides
# Chief rays of the four corners of the 544 × 306 mm picture.
RAYS = np.array([(1., y/THROW, (OFFSET+z)/THROW) for y in (-.272, .272) for z in (-.153, .153)])
_TEXTURES = count()


class FocusLimits(Config):
    contact_n: PositiveFloat
    support_n: PositiveFloat
    blur_diameter_mm: PositiveFloat
    shift_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class ProjectorConfig(WorkstationConfig):
    assets = {"Projector": "album_projector", "Screen": "tabletop_screen"}
    success: FocusLimits


def wheel_degrees(case, wheel):
    relative = case[:3, :3].T @ wheel[:3, :3]
    return degrees(atan2(relative[1, 0], relative[0, 0]))


def blur_mm(distance, power):
    """Diameter of a geometrical defocus disc on a screen at distance d from the exit pupil."""
    return PUPIL_MM * abs(1.-distance*power)


def field(plane, power):
    """Trace the corner rays. The least sharp edge and every corner must still be on the screen."""
    normal, centre = plane[:3, 0], plane[:3, 3]
    depth = (centre @ normal)/np.maximum(RAYS @ normal, 1.e-6)
    uv = (RAYS*depth[:, None]-centre) @ plane[:3, 1:3]
    return float(np.max(blur_mm(depth, power))), bool(np.all(np.abs(uv) <= np.array(CLOTH)/2))


def near_wheel(centre, solids):
    """Keep the wheel centre in the frames of links near its 26.5 mm bounding sphere."""
    nearby = {}
    for i, (pose, boxes) in enumerate(solids):
        point = (centre-pose[:3, 3]) @ pose[:3, :3]
        for low, high in boxes:
            near = np.clip(point, low, high)-point
            if near @ near < .0265**2:
                nearby[i] = point
                break
    return nearby


@lru_cache(maxsize=1)
def slide(path):
    """Linear radiance. The optical blur must conserve light, including in the dark parts."""
    with Image.open(path) as source:
        c = np.asarray(source, dtype=np.float32)/255
    value = np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)
    y, x = np.ogrid[-1:1:complex(len(c)), -1:1:complex(c.shape[1])]
    value *= (1.-.105*x*x-.085*y*y)[:, :, None]
    return Image.fromarray(np.rint(255*value).astype(np.uint8)).convert("RGBA")


def screen_map(plane, size):
    """Map cloth texels back to the slide via the actual screen-to-lens transform."""
    u, v = np.array(size)/CLOTH
    w, h = np.array(size)/2
    # Columns express a pixel on the cloth in projector coordinates (+X out, +Z up).
    step = -plane[:3, 1:3]/(u, v)
    rays = np.column_stack((step, plane[:3, 3]-step @ (w, h)))
    proj = np.array([[w, -THROW*u, 0.], [h+OFFSET*v, 0., -THROW*v], [1., 0., 0.]]) @ rays
    return (proj/proj[2, 2]).ravel()[:8]


class Projection:
    """One texture fixed to the physical cloth, including any shadows cast into the beam."""

    def __init__(self, source):
        self.source, self.provider = source, None
        self._last = None
        self.clear = True
        u, v = [span*(.5-(np.arange(n)+.5)/n) for span, n in zip(CLOTH, (47, 27))]
        self._points = np.array(np.meshgrid(u, v)).reshape(2, -1).T

    def paint(self, lens, screen, diameter, solids):
        # A uniform disc has per-axis standard deviation diameter/4.
        # A Gaussian with this variance approximates the defocused lens.
        plane = np.linalg.solve(lens, screen)
        samples = screen[:3, 3]+self._points @ screen[:3, 1:3].T
        lit = sightlines(samples, lens[None, :3, 3], solids)
        self.clear = bool(lit.all())
        # Avoid uploads in a resting scene. Quantisation is well below one texel.
        key = (round(diameter*20), np.rint(plane*1e5).astype(np.int32).tobytes(), lit.tobytes())
        if key == self._last:
            return
        self._last = key
        coeffs = screen_map(plane, self.source.size)
        radius = self.source.width*diameter/(4000*CLOTH[0])
        image = self.source.filter(ImageFilter.GaussianBlur(radius))
        image = image.transform(image.size, Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BILINEAR)
        if not self.clear:
            mask = Image.fromarray(lit.reshape(27, 47).astype(np.uint8)*255)
            image = Image.composite(image, Image.new("RGBA", image.size, "black"),
                                    mask.resize(image.size, Image.Resampling.BILINEAR))
        self.pixels = np.array(image)
        if self.provider is not None:
            self.provider.set_data_array(self.pixels.ravel(), list(image.size))


def detail(pixels):
    """Edge energy at about the width seen from the head, ignoring the outer border."""
    picture = Image.fromarray(pixels).getchannel("G").reduce(3)
    grey = np.asarray(picture, dtype=np.float32)[18:-18, 18:-18]
    return float(np.mean(np.diff(grey, axis=0)**2) + np.mean(np.diff(grey, axis=1)**2))


class FocusProjector(BaseTask):
    Config = ProjectorConfig

    @staticmethod
    def layout_key(seed):
        # The internal lens starts either side of focus. Cam sensitivity varies
        # independently, so neither direction nor required throw is printed on the dial.
        sign = sample_choice(seed, "focus.side", (-1, 1))
        gain = sample_uniform(seed, "focus.cam", .039, .085)
        return LayoutKey(setting=sample_uniform(seed, "focus.yaw", -2.6, 2.6), variant=(sign, gain),
                         offsets_mm=(sample_xy(seed, "focus.origin", 18., 26.),
                                     sample_xy(seed, "focus.screen", 4., 8.)))

    def setup(self, stage, *, seed):
        from pxr import UsdGeom, UsdShade

        super().setup(stage, seed=seed)
        key = self.layout_key(seed)
        (x, y), (dx, dy) = key.offsets_mm
        projector, screen = self.objects["Projector"], self.objects["Screen"]
        cfg = self.config.objects
        arrange(projector, cfg["Projector"], dx_mm=x, dy_mm=y, yaw_deg=key.setting)
        angle = np.radians(key.setting)
        delta = 1000*(np.subtract(cfg["Screen"].position, cfg["Projector"].position)[:2])
        shift = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]]) @ delta - delta
        arrange(screen, cfg["Screen"], dx_mm=x+dx+shift[0], dy_mm=y+dy+shift[1], yaw_deg=key.setting)
        body, wheel = projector.GetChild("Body"), projector.GetChild("Wheel")
        for obj in (body, wheel, screen):
            report_contacts(obj)
        self._pupil = local_frame(body, "Pupil")
        self._centre = local_frame(screen, "Centre")
        self._grip = local_frame(wheel, "Grip")
        self._side, self._gain = key.variant
        self._initial_support = dict.fromkeys(SIZES, False)
        self._slide = UsdShade.Shader.Get(stage, "/World/Screen/Looks/Matte/Slide")
        self._picture = Projection(slide(self._slide.GetInput("file").Get().resolvedPath))
        cache = UsdGeom.XformCache()
        self._lens = np.asarray(cache.GetLocalToWorldTransform(body)).T @ self._pupil
        self._screen = np.asarray(cache.GetLocalToWorldTransform(screen)).T @ self._centre

    @contextmanager
    def simulation_options(self, stage):
        import carb
        from pxr import Sdf

        if carb.settings.get_settings().get("/isaaclab/render/offscreen"):
            import omni.ui as ui

            name = f"AlbumSlide{next(_TEXTURES)}"
            self._picture.provider = ui.DynamicTextureProvider(name)
            distance = np.linalg.solve(self._lens, self._screen)[0, 3]
            self._picture.paint(self._lens, self._screen, PUPIL_MM*distance*DEFOCUS, ())
            self._slide.GetInput("file").Set(Sdf.AssetPath("dynamic://"+name))
            self._slide.GetInput("sourceColorSpace").Set("raw")
        try:
            yield
        finally:
            self._picture.provider = None

    def settle(self, simulation, steps):
        # The untouched screen can sleep before reset. Capture its table load
        # while PhysX is still reporting the first resting contacts.
        sensors = {k: Contacts(simulation, "/World/"+k, "/World/Table/tabletop") for k in SIZES}
        for _ in range(steps):
            simulation.step()
            for k, sensor in sensors.items():
                load = sensor.read(self.config.success.contact_n).support[0, 2]
                if load:
                    self._initial_support[k] = bool(load > self.config.success.support_n)

    def _reset(self, simulation):
        self._sim = simulation
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in (*SIZES, WHEEL)}
        self._contacts = {k: Contacts(simulation, "/World/"+k, "/World/Table/tabletop") for k in self._bodies}
        self._arms = arm_bounds(self.objects["Screen"].GetStage(), simulation.scene.articulations)
        self._start = {k: body_pose(obj) for k, obj in self._bodies.items()}
        self._zero = wheel_degrees(self._start[BASE], self._start[WHEEL])
        self._lens = self._start[BASE] @ self._pupil
        self._screen = self._start["Screen"] @ self._centre
        distance = np.linalg.solve(self._lens, self._screen)[0, 3]
        self._power = 1./distance + self._side*DEFOCUS
        self._blur = PUPIL_MM*distance*DEFOCUS
        self._wheel = self._start[WHEEL][:3, 3]
        self._expose()
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._operated = False
        self._failure = None
        self._held = {}
        self._support = self._initial_support.copy()

    def before_step(self):
        # Refresh at both 50 Hz exposures, immediately before the render tick.
        if (self._sim.physics_steps+1) % 5 == 0:
            self._expose()

    def _expose(self):
        solids = list(arm_solids(self._arms))
        self._near = near_wheel(self._wheel, solids)
        self._picture.paint(self._lens, self._screen, self._blur, solids)

    def _evaluate(self):
        limits = self.config.success
        pose = {k: body_pose(body) for k, body in self._bodies.items()}
        states = {k: c.read(limits.contact_n) for k, c in self._contacts.items()}
        self._lens = pose[BASE] @ self._pupil
        self._screen = pose["Screen"] @ self._centre
        self._wheel = pose[WHEEL][:3, 3]
        angle = wheel_degrees(pose[BASE], pose[WHEEL])-self._zero
        plane = np.linalg.solve(self._lens, self._screen)
        power = self._power+self._gain*angle
        self._blur = blur_mm(plane[0, 3], power)
        worst, fits = field(plane, power)
        self._operated |= bool(states[WHEEL].touched and abs(angle) > .3)
        for k, dims in SIZES.items():
            if corner_motion_mm(pose[k], self._start[k], dims) > limits.shift_mm:
                self._failure = self._failure or ("screen_moved" if k == "Screen" else "projector_moved")
            flat = abs(pose[k][2, 3]-self._start[k][2, 3]) < .00045 and tilt_deg(pose[k]) < .4
            self._support[k] = bool(flat and states[k].released and
                                    (self._support[k] or states[k].support[0, 2] > limits.support_n))
        # A resting pinch can stop generating contact reports. Preserve it only
        # while the same links stay at their measured contact positions. Opening
        # the jaws is sufficient even if their loose bounds still span the grip.
        if not states[WHEEL].released:
            self._held = self._near
        elif self._held:
            self._held = {i: p for i, p in self._held.items()
                          if i in self._near and np.linalg.norm(p-self._near[i]) < .0004}
        released = not self._held and all(state.released for state in states.values())
        sharp = worst <= limits.blur_diameter_mm
        ready = sharp and fits and released and self._operated and self._picture.clear and all(self._support.values())
        elapsed = self._rest.update(placed=ready and self._failure is None, contact=True)
        return Outcome(elapsed >= limits.stable_s,
                       dict(wheel_deg=angle, blur_diameter_mm=worst, sharp=sharp, on_screen=fits,
                            unobstructed=self._picture.clear, operated=self._operated, released=released,
                            projector_down=self._support[BASE], screen_down=self._support["Screen"],
                            stable_seconds=elapsed), self._failure)

    def play_once(self, p):
        """Look past the hand. Try one direction, follow increasing contrast, then back off to the peak."""
        p.look("find wheel")
        grip = p.fixture(WHEEL, self._grip)[:3, 3]
        approach = p.rotation("z", 34.) @ p.rotation("y", -17.) @ p.vertical(0.)
        above = grip+(0., 0., 55.)
        p.move("R", above, rot=approach, gap=61., t=2.52, tag="reach projector")
        p.move("R", grip, yaw=34., linear=True, t=1.12, tag="straddle wheel")
        p.grip("R", 42., t=.48, tag="grasp wheel")
        p.look("watch slide")
        start = p.current("R").copy()
        for retry, probe in enumerate((17., 2.)):
            if retry:
                p.grip("R", 42., t=.44, tag="retake wheel")
            current = p.current("R").copy()
            first = detail(self._picture.pixels)
            current[5] -= np.radians(probe)
            p.joint("R", current, t=.36 if retry else .92, wait=.36, tag="fine turn" if retry else "trial turn")
            peak = detail(self._picture.pixels)
            direction = 1 if peak > first else -1
            best = current.copy()
            # The vertical tool rolls about the knob axis. Keep going until
            # edges soften again, then return to the clearest wrist setting.
            for i in range(90):
                current[5] -= direction*np.radians(min(1., (i+1)*.2))
                if abs(current[5]-start[5]) > np.radians(66.):
                    break
                p.step(R=current)
                strength = detail(self._picture.pixels)
                if strength > peak:
                    best, peak = current.copy(), strength
                elif strength < .50*peak:
                    break
            p.mark("past focus again" if retry else "past focus")
            p.joint("R", best, t=.56, wait=.36, tag="refocused" if retry else "sharp picture")
            p.grip("R", 61., t=.44, wait=.32, tag="let go again" if retry else "let go")
            if detail(self._picture.pixels) >= .8*peak:
                break
        turn = np.degrees(start[5]-best[5])
        p.move("R", above, rot=approach @ p.rotation("z", -turn), linear=True, t=1.04, tag="clear wheel")
        p.look("check slide")
        p.home("R", t=2.56)
        p.hold(.56, "check picture")
