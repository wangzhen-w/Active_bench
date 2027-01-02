"""Leave a single model illuminated using the display's wireless remote."""

from itertools import permutations

import numpy as np
from pydantic import PositiveFloat

from env.seed import sample_choice, sample_uniform, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame
from tasks.core.base_task import report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm


class DisplayLimits(Config):
    contact_n: PositiveFloat
    cabinet_motion_mm: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat
    stable_s: PositiveFloat


class DisplayConfig(WorkstationConfig):
    assets = {"Display": "model_showcase", "Remote": "lighting_remote"}
    success: DisplayLimits


KEYS = tuple(f"Remote/Key{i}" for i in range(3))


def layout(seed):
    order = sample_choice(seed, "display.models", range(6))
    channels = sample_choice(seed, "display.pairing", permutations(range(3)))
    return order, channels


def placement(seed):
    return sample_xy(seed, "display.shelf", 18, 25), sample_xy(seed, "display.remote", 12, 19)


class LightDisplay(BaseTask):
    Config = DisplayConfig

    @staticmethod
    def layout_key(seed):
        order, channels = layout(seed)
        return LayoutKey(setting=order, variant=channels, offsets_mm=placement(seed))

    def setup(self, stage, *, seed):
        super().setup(stage, seed=seed)
        display, remote = self.objects["Display"], self.objects["Remote"]
        (x, y), (rx, ry) = placement(seed)
        arrange(display, self.config.objects["Display"], dx_mm=x, dy_mm=y)
        arrange(remote, self.config.objects["Remote"], dx_mm=rx, dy_mm=ry,
                yaw_deg=sample_uniform(seed, "display.remote.yaw", -12, 12))
        order, self._channels = layout(seed)
        select_variant(display, "Order", order)
        # The bulbs stay attached to the cabinet. Only the positions of the models change.
        boat = local_frame(display, "Sailboat")[0, 3]
        bulbs = [display.GetChild(f"Light{i}") for i in range(3)]
        self._target = min(range(3), key=lambda i: abs(local_frame(display, bulbs[i].GetName())[0, 3]-boat))
        self._outputs = [b.GetAttribute("inputs:intensity") for b in bulbs]
        self._power = [b.Get() for b in self._outputs]
        for b in self._outputs:
            b.Set(0.)
        self._height = [local_frame(remote, f"Key{i}")[2, 3] for i in range(3)]
        for name in ("Display", "Remote/Case", *KEYS):
            report_contacts(stage.GetPrimAtPath("/World/"+name))

    def _reset(self, simulation):
        names = ("Display", "Remote/Case", *KEYS)
        self._bodies = {k: simulation.scene.rigid_objects["/World/"+k] for k in names}
        self._contacts = {k: Contacts(simulation, "/World/"+k) for k in names}
        self._start = body_pose(self._bodies["Display"])
        self._rest = StableRelease(simulation, self.config.success, *self._bodies.values())
        self._down = [False]*3
        self._presses = 0
        self._touched = False

    def _travel(self):
        case = body_pose(self._bodies["Remote/Case"])
        return [float(1000*(height - case[:3, 2] @ (body_pose(self._bodies[key])[:3, 3]-case[:3, 3])))
                for height, key in zip(self._height, KEYS, strict=True)]

    def before_step(self):
        """Toggle on the downstroke. Holding a key sends no repeat until it springs back."""
        for i, travel in enumerate(self._travel()):
            if travel < .5:
                self._down[i] = False
            elif travel >= 1.6 and not self._down[i]:
                self._down[i] = True
                self._presses += 1
                channel = self._channels[i]
                output = self._outputs[channel]
                output.Set(0. if output.Get() else self._power[channel])

    def _evaluate(self):
        limits = self.config.success
        display = body_pose(self._bodies["Display"])
        motion = corner_motion_mm(display, self._start, (394, 116, 178))
        travel = self._travel()
        contacts = {key: view.read(limits.contact_n) for key, view in self._contacts.items()}
        self._touched |= any(contacts[key].touched and travel[i] >= 1.6 for i, key in enumerate(KEYS))
        released = max(travel) < .5 and all(contact.released for contact in contacts.values())
        on = [i for i, bulb in enumerate(self._outputs) if bulb.Get() > 0]
        ready = self._touched and released and on == [self._target] and motion <= limits.cabinet_motion_mm
        stable = self._rest.update(placed=ready, contact=True)
        return Outcome(stable >= limits.stable_s,
                       dict(presses=self._presses, lit_count=len(on), sailboat_lit=self._target in on,
                            released=released, cabinet_motion_mm=motion, stable_seconds=stable))

    def play_once(self, p):
        """Try keys in order and inspect the actual lamp output before choosing the next stroke."""
        p.look("watch bays")
        for i, key in enumerate(KEYS):
            centre = p.pose(key)[:3, 3]
            p.move("R", centre+[0, 0, 39], gap=0., t=.68 if i else 2.36, linear=bool(i), tag=f"over key {i}")
            p.move("R", centre+[0, 0, 18], t=.44, linear=True, tag=f"aim {i}")
            p.move("R", centre+[0, 0, 13.3], t=.28, wait=.16, linear=True, tag=f"press {i}")
            p.move("R", centre+[0, 0, 20], t=.32, wait=.52, linear=True, tag=f"read bay {i}")
            # A privileged read of the same illumination visible from the front.
            # Do not look up the transmitter's channel mapping.
            if self._outputs[self._target].Get() > 0:
                break
            p.move("R", centre+[0, 0, 13.3], t=.32, wait=.16, linear=True, tag=f"switch back {i}")
            p.move("R", centre+[0, 0, 39], t=.44, wait=.24, linear=True, tag=f"clear key {i}")
        p.move("R", centre+[0, 0, 76], t=.68, linear=True, tag="lift off")
        p.home("R", t=2.28)
