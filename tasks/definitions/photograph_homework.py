"""Frame a page, move the light past the phone silhouette and take a photograph."""

import numpy as np
from pydantic import Field, PositiveFloat

from env.seed import sample_choice
from tasks.core.base_task import BaseTask, Config, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.sightlines import arm_bounds, arm_solids, bounds_in_link, sightlines
from tasks.core.transfer_task import WorkstationConfig, arrange, tilt_deg


def layout(seed):
    return (sample_choice(seed, "photo.phone", (0, 180)), sample_choice(seed, "photo.page", (-61, -38)),
            sample_choice(seed, "photo.side", (-6, 6)), sample_choice(seed, "photo.lamp", (-5, 5)))


class PhotoLimits(Config):
    contact_n: PositiveFloat
    shutter_travel_mm: PositiveFloat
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


class PhotographHomework(BaseTask):
    Config = PhotoConfig

    def setup(self, stage, *, seed):
        from pxr import Gf, UsdGeom, UsdLux

        super().setup(stage, seed=seed)
        turn, dx, dy, angle = layout(seed)
        board, phone = self.objects["Board"], self.objects["Phone"]
        arrange(phone, self.config.objects["Phone"], yaw_deg=turn)
        arrange(board, self.config.objects["Board"], dx_mm=dx, dy_mm=dy)
        lamp = self.objects["Lamp"].GetChild("Boom")
        UsdGeom.XformCommonAPI(lamp).SetRotate(Gf.Vec3f(0, 0, angle))
        self._lens = local_frame(phone, "Lens")
        self._light = local_frame(lamp, "Diffuser")
        self._sheet = local_frame(board, "Sheet")
        self._handle = local_frame(lamp, "Handle")
        self._edge = local_frame(board, "Edge")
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
        p.look("frame")
        lens = p.fixture("Phone", self._lens)
        edge = p.fixture("Board", self._edge)[:3, 3]
        press = p.rotation("y", -30) @ p.vertical(0)
        # Push the folded steel clip, leaving the written face untouched.
        start = edge + [-21, 0, 6]
        p.move("L", start+[0, 0, 44], rot=press, t=2.52, tag="over clip")
        p.move("L", start, rot=press, linear=True, t=.88, tag="behind clip")
        travel = lens[0, 3] - p.fixture("Board", self._sheet)[0, 3]
        end = start + [travel+10.6, 0, 0]
        p.move("L", end, rot=press, linear=True, t=1.6, tag="frame page")
        p.move("L", start+[-8, 0, 28], rot=press, linear=True, t=1.12, tag="back away")
        p.home("L", t=2.16)
        p.look("shadow")
        p.look("lamp")
        handle = p.fixture("Lamp/Boom", self._handle)
        grip = handle[:3, :3] @ p.rotation("y", -26) @ p.vertical(0)
        target = handle[:3, 3]
        p.move("R", target-44*grip[:, 2], rot=grip, gap=37, t=2.52, tag="reach lever")
        p.move("R", target, rot=grip, linear=True, t=.88, tag="at lever")
        p.grip("R", 19.55, tag="grip lever")
        p.look("watch light")
        # The lens is near the corner of the phone. Illuminate from its exposed side.
        boom = p.pose("Lamp/Boom")
        angle = np.rad2deg(np.arctan2(boom[1, 0], boom[0, 0]))
        goal = -32 * np.sign(p.pose("Phone")[0, 0])
        p.swing("R", boom[:3, 3], goal-angle, 2.32, "swing lamp", axis="z")
        p.grip("R", 37, tag="release lamp")
        current = p.tcp("R")
        p.move("R", current[:3, 3]-42*current[:3, 2], rot=current[:3, :3], linear=True,
               t=.8, tag="clear lamp")
        p.home("R", t=2.48)
        p.look("light clear")
        p.look("remote")
        button = p.pose("Remote/Button")[:3, 3]
        p.move("L", button+[0, 0, 64], t=2.32, tag="over shutter")
        p.move("L", button+[0, 0, 17], t=.88, linear=True, tag="ready")
        p.move("L", button+[0, 0, 12.7], t=.36, wait=.28, linear=True, tag="take photo")
        p.move("L", button+[0, 0, 54], t=.76, linear=True, tag="release shutter")
        p.home("L", t=2.12)

    def _expose(self, poses):
        """Evaluate the most recent exposure, never a subsequent, better view."""
        sheet = poses["Board"] @ self._sheet
        lens = poses["Phone"] @ self._lens
        light = poses["Lamp/Boom"] @ self._light
        corners = on_plane(self._corners, sheet)
        writing = on_plane(self._print, sheet)
        framed, area = framing(corners, lens, self._aperture)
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
                           minimum_visible_light=float(visible.min()), weakest_illumination=float(irradiance.min()))
        limit = self.config.success
        self._valid = bool(framed and clear and area >= limit.minimum_fill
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
            self._expose({k: body_pose(obj) for k, obj in self._bodies.items()})
        released = all(c.released for c in contacts.values())
        resting = self._rest.update(placed=released and travel < .35, contact=self._valid)
        return Outcome(self._valid and resting >= limit.stable_s,
                       dict(shots=self._count, shutter_mm=float(travel), released=released,
                            stable_seconds=resting, **self._photo))
