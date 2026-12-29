"""Optional finger-only contact check for privileged demonstrations."""

import math

from tasks.core.base_task import report_contacts
from tasks.core.contact_sensors import robot_links


def enable_arm_reports(env):
    """Enable PhysX contact events before the fresh demonstration scene starts."""
    from pxr import Usd, UsdPhysics

    for name in env._arms:
        for prim in Usd.PrimRange(env._stage.GetPrimAtPath(f"/World/{name}")):
            if prim.HasAPI(UsdPhysics.RigidBodyAPI):
                report_contacts(prim)


def _path(identifier):
    """Resolve on the current stage. PhysX can reuse identifiers after a reset."""
    from pxr import PhysicsSchemaTools

    return str(PhysicsSchemaTools.intToSdfPath(identifier))


def check_report(report):
    """Reject measured collisions even when the task itself succeeded."""
    if not report:
        raise ValueError("No measured gripper contact in the contact report")
    bad = [pair for pair, entry in report.items() if not entry["allowed"]]
    if bad:
        raise ValueError("Unexpected robot contacts: " + ", ".join(bad))


class ArmContacts:
    """Collect peak loads and flag contacts outside the intended gripper surfaces."""

    def __init__(self, env):
        from omni.physx import get_physx_simulation_interface

        self.env = env
        links, pairs = robot_links(env._sim.scene)
        self.links = set(links)
        self.jaws = {frozenset((links[a], links[b])) for a, b in pairs}
        self.fingers = set().union(*self.jaws)
        self.objects = set(env._task.objects)
        self.report = {}
        self.touched = False
        self._dt = env._sim.settings.dt
        self._subscription = get_physx_simulation_interface().subscribe_contact_report_events(self._update)

    def close(self):
        self._subscription = None

    def _allowed(self, arm, other):
        if other in self.links:
            return frozenset((arm, other)) in self.jaws
        return arm in self.fingers and other.removeprefix("/World/").split("/")[0] in self.objects

    def _update(self, headers, points):
        for header in headers:
            if not header.num_contact_data:
                continue
            a, b = sorted((_path(header.actor0), _path(header.actor1)))
            if a not in self.links:
                a, b = b, a
            if a not in self.links:
                continue
            start = header.contact_data_offset
            force = depth = 0.
            for i in range(start, start + header.num_contact_data):
                point = points[i]
                impulse = math.hypot(*point.impulse)
                if impulse:
                    force += impulse / self._dt
                    depth = max(depth, -1000 * point.separation)
            # PhysX also sends proximity reports for surfaces within the contact offset.
            if force <= 1e-5:
                continue
            self.touched |= b not in self.links
            key = f"{a} <> {b}"
            entry = self.report.setdefault(key, dict(allowed=self._allowed(a, b), peak_n=0., depth_mm=0.))
            if force > entry["peak_n"]:
                entry.update(peak_n=force, action_index=self.env._steps)
            entry["depth_mm"] = max(entry["depth_mm"], depth)

    def check(self):
        check_report(self.report)
        if not self.touched:
            raise ValueError("No measured gripper contact with a task object")
