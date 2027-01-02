"""Check a batch of preserve jars and put the one with a failed seal on ice."""

import numpy as np

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import SelectionLimits, WorkstationConfig, arrange, corner_motion_mm, tilt_deg


JARS = ("Jar0", "Jar1", "Jar2")
GLASSES = tuple(jar+"/Glass" for jar in JARS)
BUTTONS = tuple(jar+"/Button" for jar in JARS)


class PreserveConfig(WorkstationConfig):
    assets = dict.fromkeys(JARS, "preserve_jar") | {"Caddy": "ice_pack_caddy"}
    success: SelectionLimits


def displacement(seed):
    jars = [sample_xy(seed, "preserves."+name, 10, 6) for name in JARS]
    return *jars, sample_xy(seed, "preserves.Caddy", 12, 8)


def lid_height(glass, button):
    return float(glass[:3, 2] @ (button[:3, 3]-glass[:3, 3]))


class ChillUnsealedJar(BaseTask):
    Config = PreserveConfig

    @staticmethod
    def layout_key(seed):
        which = sample_choice(seed, "preserves.unsealed", range(len(JARS)))
        return LayoutKey(setting=None, variant=which, offsets_mm=displacement(seed))

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        layout = self.layout_key(seed)
        self._item = GLASSES[layout.variant]
        for name, (x, y) in zip((*JARS, "Caddy"), layout.offsets_mm, strict=True):
            rotation = 6 if name == "Caddy" else 28
            arrange(self.objects[name], self.config.objects[name], dx_mm=x, dy_mm=y,
                    yaw_deg=sample_uniform(seed, "preserves."+name+".yaw", -rotation, rotation))
        for glass, jar in zip(GLASSES, JARS, strict=True):
            # Effective travel of the passive lid centre. A vacuum holds the panel
            # against its seat. All three top surfaces start at the same height.
            if glass != self._item:
                self.objects[jar].GetChild("Flex").GetAttribute("physics:lowerLimit").Set(-.00018)
        self._seat = local_frame(self.objects["Caddy"], "Seat")
        for key in (*GLASSES, *BUTTONS, "Caddy"):
            report_contacts(stage.GetPrimAtPath("/World/"+key))

    def _reset(self, simulation):
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in (*GLASSES, *BUTTONS, "Caddy")}
        self._start = {name: body_pose(body) for name, body in self._bodies.items()}
        self._contacts = {k: Contacts(simulation, "/World/"+k, "/World/Caddy") if k == self._item
                          else Contacts(simulation, "/World/"+k) for k in self._bodies}
        self._release = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._lifted = False
        self._failure = None

    def _evaluate(self):
        limits = self.config.success
        poses = {key: body_pose(body) for key, body in self._bodies.items()}
        contacts = {key: view.read(limits.contact_n) for key, view in self._contacts.items()}
        tray, item, contact = poses["Caddy"], poses[self._item], contacts[self._item]
        motion = corner_motion_mm(tray, self._start["Caddy"], (115, 115, 29))
        other = max(corner_motion_mm(poses[k], self._start[k], (60, 60, 63))
                    for k in GLASSES if k != self._item)
        if motion > limits.station_motion_mm:
            self._failure = "carrier_moved"
        elif other > limits.other_motion_mm:
            self._failure = "sealed_jar_moved"
        if contact.pinched and 1000*(item[2, 3]-self._start[self._item][2, 3]) >= limits.lift_mm:
            self._lifted = True
        seat = np.linalg.solve(tray @ self._seat, item)
        tilt = tilt_deg(seat)
        # Keep the full 26.1 mm-radius footprint on the 101 mm square cold pack.
        x, y, z = seat[:3, 3]*1000
        inside = bool(max(abs(x), abs(y))+26.1 <= 50.5)
        seated = inside and tilt <= limits.tilt_deg and abs(z) <= limits.height_mm
        released = all(c.released for c in contacts.values())
        force = float(contact.support[0] @ tray[:3, 2])
        rest = self._release.update(placed=self._lifted and seated and released, contact=force >= limits.support_n)
        strokes = [1000*(lid_height(self._start[g], self._start[b])-lid_height(poses[g], poses[b]))
                   for g, b in zip(GLASSES, BUTTONS, strict=True)]
        return Outcome(self._failure is None and rest >= limits.stable_s,
                       dict(lid_travel_mm=strokes, lifted=self._lifted, inside=inside, tilt_deg=tilt,
                            height_mm=float(z), released=released, supported=self._release.supported,
                            station_motion_mm=motion, other_motion_mm=other, stable_seconds=rest),
                       self._failure)

    def play_once(self, p):
        """Watch each safety button relative to its rim, then carry the jar that flexed."""
        p.look("check lids")
        for i, (glass, button) in enumerate(zip(GLASSES, BUTTONS, strict=True)):
            height = lid_height(p.pose(glass), p.pose(button))
            centre = p.pose(button)[:3, 3]
            p.move("R", centre+[3, 0, 33], gap=0., t=.96 if i else 2.44, linear=bool(i), tag=f"over lid {i}")
            p.move("R", centre+[3, 0, 15.6], t=.40, linear=True, tag=f"aim {i}")
            p.move("R", centre+[3, 0, 8.2], t=.44, wait=.32, linear=True, tag=f"press {i}")
            under_load = lid_height(p.pose(glass), p.pose(button))
            p.move("R", centre+[3, 0, 33], t=.52, wait=.32, linear=True, tag=f"release lid {i}")
            recovered = lid_height(p.pose(glass), p.pose(button))
            if height - under_load > 1.3 and recovered - under_load > 1.3:
                break
        else:
            raise RuntimeError("None of the buttons sprang back")
        p.look("find cooler")
        # Put the jaws on a pair of opposite facets, clear of the rolled cap.
        jar = p.pose(glass)
        yaw = np.degrees(np.arctan2(jar[1, 0], jar[0, 0]))
        grip = p.vertical((yaw+15.) % 30. - 15.)
        xyz = jar[:3, 3] + (0, 0, 34)
        p.move("R", (*xyz[:2], 114.), rot=grip, gap=74., linear=True, t=1.16, tag="open over jar")
        p.move("R", xyz, rot=grip, t=.88, linear=True, tag="straddle jar")
        p.grip("R", 53.5, tag="grasp jar")
        p.move("R", (*xyz[:2], 114.), rot=grip, t=1., linear=True, tag="lift jar")
        seat = p.fixture("Caddy", self._seat)
        seat[:3, :3] = p.rotation("z", yaw)
        p.move("R", (*seat[:2, 3], 114.), rot=grip, t=2.16, linear=True, tag="carry jar")
        p.guide("R", glass, seat, (0, 0, 7), .84, "enter carrier")
        p.guide("R", glass, seat, (0, 0, .1), .4, "seat jar")
        p.grip("R", 74., t=.44, wait=.24, tag="release jar")
        p.move("R", (*seat[:2, 3], 121.), rot=grip, t=.84, linear=True, tag="clear jar")
        p.home("R", t=2.16)
