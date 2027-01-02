"""Square a worksheet in a phone viewfinder and take a photograph with a remote shutter."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.camera.viewfinder import Viewfinder
from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.sightlines import arm_bounds, arm_solids, bounds_in_link, sightlines
from tasks.core.transfer_task import WorkstationConfig, arrange, tilt_deg


def layout(seed):
    return (sample_choice(seed, "photo.page", (-69, -48)),
            sample_choice(seed, "photo.side", (-20, 20)),
            sample_choice(seed, "photo.skew", (-10, 10)))


def stand(seed):
    x, y = sample_xy(seed, "photo.stand", 18., 20.)
    return x, y, sample_uniform(seed, "photo.mount_angle", -3., 3.)


class PhotoLimits(Config):
    contact_n: PositiveFloat
    shutter_travel_mm: PositiveFloat
    skew_deg: float = Field(gt=0., lt=10.)
    centre_mm: float = Field(gt=0., lt=15.)
    minimum_fill: float = Field(gt=0., le=1.)
    light_visible: float = Field(gt=0., le=1.)
    relative_irradiance: float = Field(gt=0., le=1.)
    stand_tilt_deg: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class PhotoConfig(WorkstationConfig):
    assets = {"Board": "homework_clipboard", "Phone": "overhead_phone",
              "Lamp": "swing_desk_lamp", "Remote": "camera_remote"}
    success: PhotoLimits


def framing(corners, lens, aperture):
    """Project the four actual sheet corners into a normalised phone image."""
    camera = (corners - lens[:3, 3]) @ lens[:3, :3]
    if np.any(camera[:, 2] >= 0):
        return False, 0.
    uv = camera[:, :2] / (-camera[:, 2:] * aperture)
    x, y = uv.T
    area = .5 * abs(x @ np.roll(y, 1) - y @ np.roll(x, 1))
    return bool(np.all(abs(uv) <= .5)), float(area)


def on_plane(local, frame):
    return local @ frame[:3, :2].T + frame[:3, 3]


def shutter_yaw(handle_offset_mm):
    """Smallest wrist turn that clears the lamp handle while pressing straight down."""
    # At button height the low part of the wrist camera sweeps a 68 mm
    # radius about the fingertips. The handle is on the -Y side of the remote.
    dx, dy = handle_offset_mm
    reach, clearance = 68., 41.  # 25 mm camera radius + 14 mm grip radius + 2 mm
    distance = np.hypot(dx, dy)
    cosine = (distance**2 + reach**2 - clearance**2) / (2 * distance * reach)
    return np.degrees(max(0., np.arctan2(dy, dx) + np.arccos(min(1., cosine))))


class PhotographHomework(BaseTask):
    Config = PhotoConfig

    def camera_offsets(self, seed):
        x, y, turn = stand(seed)
        # The screen is offset from the rear camera in both dimensions.
        a = np.radians(turn)
        dx, dy = 1 - np.cos(a), np.sin(a)
        # Keep the live preview and shutter in frame. Shift the final
        # view slightly to include the last-exposure thumbnail.
        return {tag: (x + offset*dx + 25*dy, y - offset*dy + 25*dx, 0.)
                for tag, offset in (("viewfinder", 58.), ("review", 63.))}

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom, UsdLux

        super().setup(stage, seed=seed)
        dx, dy, skew = layout(seed)
        x, y, yaw = stand(seed)
        bx, by = sample_xy(seed, "photo.page_shift", 7., 7.)
        rx, ry = sample_xy(seed, "photo.remote", 26., 20.)
        board, phone = self.objects["Board"], self.objects["Phone"]
        arrange(phone, self.config.objects["Phone"], dx_mm=x, dy_mm=y, yaw_deg=yaw)
        arrange(board, self.config.objects["Board"], dx_mm=x+dx+bx, dy_mm=y+dy+by,
                yaw_deg=yaw+skew+sample_uniform(seed, "photo.page_angle", -3., 3.))
        arrange(self.objects["Remote"], self.config.objects["Remote"], dx_mm=rx, dy_mm=ry)
        # Start with a clear light path from beyond the top edge of the phone.
        arrange(self.objects["Lamp"], self.config.objects["Lamp"], dx_mm=x)
        lamp = self.objects["Lamp"].GetChild("Boom")
        angle = sample_uniform(seed, "photo.lamp_angle", -34., -30.)
        UsdGeom.XformCommonAPI(lamp).SetRotate(Gf.Vec3f(0, 0, angle))
        self._lens = local_frame(phone, "Lens")
        self.viewfinder = Viewfinder("/World/Phone/Lens", "/World/Phone/Looks/Viewfinder")
        self._light = local_frame(lamp, "Diffuser")
        self._handle = local_frame(lamp, "Handle")
        self._sheet = local_frame(board, "Sheet")
        self._grip = local_frame(board, "Grip")
        camera = UsdGeom.Camera(phone.GetChild("Lens"))
        self._aperture = np.array([camera.GetHorizontalApertureAttr().Get(),
                                   camera.GetVerticalApertureAttr().Get()]) / camera.GetFocalLengthAttr().Get()
        radius = UsdLux.DiskLight(lamp.GetChild("Diffuser")).GetRadiusAttr().Get()
        # Sample the centre and two annuli of the actual finite source.
        points = [(0., 0.)]
        for r, count in ((.52, 6), (.87, 12)):
            points.extend((r*np.cos(a), r*np.sin(a)) for a in np.arange(count)*2*np.pi/count)
        self._disk = radius*np.asarray(points)
        self._corners = np.array([[-105, -74], [-105, 74], [105, 74], [105, -74]]) * .001
        self._print = np.mgrid[-.092:.092:33j, -.063:.063:23j].reshape(2, -1).T
        self._links = {"Board": board, "Phone": phone, "Lamp/Boom": lamp,
                       "Lamp/Base": self.objects["Lamp"].GetChild("Base"),
                       "Remote/Case": self.objects["Remote"].GetChild("Case"),
                       "Remote/Button": self.objects["Remote"].GetChild("Button")}
        for prim in self._links.values():
            report_contacts(prim)

    def _reset(self, simulation):
        scene = simulation.scene
        self._bodies = {k: scene.rigid_objects["/World/"+k] for k in self._links}
        self._bounds = {k: bounds_in_link(prim) for k, prim in self._links.items() if k != "Board"}
        self._arms = arm_bounds(self.objects["Phone"].GetStage(), scene.articulations)
        self._contacts = {k: Contacts(simulation, "/World/"+k) for k in self._links}
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._pressed = self._valid = False
        self._count = 0
        self._photo = {}

    def play_once(self, p):
        # Hold the returned clip, keeping the page on the desk. First square
        # the long edges in the preview, then centre the top and bottom margins.
        board = p.pose("Board")
        lens = p.fixture("Phone", self._lens)
        rot = board[:3, :3] @ p.rotation("y", -36) @ p.vertical(0)
        # The tilted fingertips extend below the TCP. Straddle the rubber
        # cheeks high enough to clear the wider spring plate underneath.
        grip = p.fixture("Board", self._grip)[:3, 3] + [0., 0., 8.]
        high = np.array([-22., 0., 55.])
        # Enter between the phone and the camera-arm pedestal at wrist height.
        approach = np.array([-213., -86., 78.])
        p.move("R", approach, rot=rot, gap=70., t=2.32, tag="approach desk")
        p.move("R", grip+high, rot=rot, linear=True, t=1.32, tag="over clip")
        p.move("R", grip, rot=rot, linear=True, t=1.04, tag="straddle clip")
        # Hold the 52 mm clip just firmly enough to overcome desk friction.
        p.grip("R", 49.4, t=.5, tag="hold clip")
        # Look down at the live preview once the hand has a secure hold.
        p.look("viewfinder")
        target = board.copy()
        target[:3, :3] = p.pose("Phone")[:3, :3]
        target[1, 3] = lens[1, 3]
        p.guide("R", "Board", target, (0, 0, 0), 1.4, "square page")
        target[0, 3] = lens[0, 3]
        p.guide("R", "Board", target, (0, 0, 0), 1.52, "frame page")
        p.guide("R", "Board", target, (0, 0, 0), .68, "centre margins")
        # Release both rubber pads before opening wider for withdrawal.
        p.grip("R", 53., t=.36, tag="relax grip")
        p.grip("R", 70., t=.4, tag="release clip")
        p.hold(.64, "framed")
        p.look("shutter")
        hand = p.tcp("R")
        p.move("R", hand[:3, 3]+high, rot=hand[:3, :3], linear=True, t=1.08, tag="back away")
        # Clear the phone, then close the fingers together to press the button.
        p.move("R", approach, rot=hand[:3, :3], linear=True, t=1.24, tag="clear phone")
        button = p.pose("Remote/Button")[:3, 3]
        handle = p.fixture("Lamp/Boom", self._handle)[:3, 3]
        yaw = shutter_yaw(handle[:2] - button[:2])
        p.move("R", button+[0, 0, 64], yaw=yaw, gap=0., t=2.32, tag="over shutter")
        p.move("R", button+[0, 0, 17], yaw=yaw, t=.88, linear=True, tag="ready")
        p.move("R", button+[0, 0, 12.7], yaw=yaw, t=.36, wait=.28, linear=True, tag="take photo")
        p.move("R", button+[0, 0, 54], yaw=yaw, t=.76, linear=True, tag="release shutter")
        p.look("review")
        p.home("R", t=2.12)
        p.hold(.92, "review photo")

    def _expose(self, poses):
        """Evaluate the most recent exposure, never a subsequent, better view."""
        sheet = poses["Board"] @ self._sheet
        lens = poses["Phone"] @ self._lens
        light = poses["Lamp/Boom"] @ self._light
        corners = on_plane(self._corners, sheet)
        writing = on_plane(self._print, sheet)
        framed, area = framing(corners, lens, self._aperture)
        # The page's long edge (+X) should point to the top of the image (+Y).
        relative = np.linalg.solve(lens, sheet)
        skew = abs(float(np.degrees(np.arctan2(relative[0, 0], relative[1, 0]))))
        centre = float(1000 * np.linalg.norm(relative[:2, 3]))
        solids = [(poses[key], boxes) for key, boxes in self._bounds.items()]
        solids.extend(arm_solids(self._arms))
        clear = sightlines(np.vstack([writing, corners]), lens[None, :3, 3], solids).all()
        visible = sightlines(writing, on_plane(self._disk, light), solids).mean(axis=1)
        ray = light[:3, 3] - writing
        distance = np.linalg.norm(ray, axis=1)
        ray /= np.maximum(distance[:, None], 1.e-6)
        # Lambertian falloff relative to unobstructed, normal illumination at 450 mm.
        incidence = np.maximum(0., ray @ sheet[:3, 2])
        output = np.maximum(0., ray @ light[:3, 2])
        irradiance = visible * incidence * output * (.45 / np.maximum(distance, 1.e-6))**2
        self._photo = dict(corners_in_frame=framed, page_fraction=area, writing_clear=bool(clear),
                           skew_deg=skew, centre_mm=centre,
                           minimum_visible_light=float(visible.min()), weakest_illumination=float(irradiance.min()))
        limit = self.config.success
        self._valid = bool(framed and clear and area >= limit.minimum_fill
                           and skew <= limit.skew_deg and centre <= limit.centre_mm
                           and visible.min() >= limit.light_visible and irradiance.min() >= limit.relative_irradiance
                           and tilt_deg(poses["Phone"]) <= limit.stand_tilt_deg)

    def _evaluate(self):
        limit = self.config.success
        contacts = {k: view.read(limit.contact_n) for k, view in self._contacts.items()}
        base = body_pose(self._bodies["Remote/Case"])
        button = np.linalg.solve(base, body_pose(self._bodies["Remote/Button"]))
        travel = 13.4 - 1000*button[2, 3]
        if travel < .35:
            self._pressed = False
        elif travel >= limit.shutter_travel_mm and not self._pressed and contacts["Remote/Button"].touched:
            self._pressed = True
            self._count += 1
            self.viewfinder.shutter()
            self._expose({k: body_pose(obj) for k, obj in self._bodies.items()})
        released = all(c.released for c in contacts.values())
        resting = self._rest.update(placed=released and travel < .35, contact=self._valid)
        return Outcome(self._valid and resting >= limit.stable_s,
                       dict(shots=self._count, shutter_mm=float(travel), released=released,
                            stable_seconds=resting, **self._photo))
