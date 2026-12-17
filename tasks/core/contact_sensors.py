"""Contact evidence for scoring, independent of the policy's observations."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ContactState:
    support: np.ndarray
    touched: bool
    pinched: bool
    released: bool


def robot_links(scene):
    """Return contact columns and the two finger indices of each parallel gripper."""
    from pxr import Usd, UsdPhysics

    links, pairs = [], []
    for path, arm in scene.articulations.items():
        links.extend(arm.root_physx_view.link_paths[0])
        if path == "/World/camera_arm":
            continue
        fingers = []
        for prim in Usd.PrimRange(scene.stage.GetPrimAtPath(path)):
            if prim.IsA(UsdPhysics.PrismaticJoint):
                child, = UsdPhysics.Joint(prim).GetBody1Rel().GetTargets()
                fingers.append(links.index(str(child)))
        if fingers:
            if len(fingers) != 2:
                raise ValueError(f"{path}: expected two prismatic finger links, found {len(fingers)}")
            pairs.append(tuple(fingers))
    return links, pairs


class Contacts:
    """Read forces on one rigid body. Call report_contacts on that body before startup."""

    def __init__(self, simulation, body_path, *support_paths):
        links, self._pairs = robot_links(simulation.scene)
        self._count = len(support_paths)
        self._dt = simulation.settings.dt
        self._view = simulation.context.physics_sim_view.create_rigid_contact_view(
            body_path, filter_patterns=[*support_paths, *links])

    def read(self, threshold_n: float) -> ContactState:
        # Tensor views are refreshed in place by PhysX. Keep the support readings independent.
        force = self._view.get_contact_force_matrix(dt=self._dt)[0].detach().cpu().numpy()
        active = np.linalg.norm(force[self._count:], axis=1) > threshold_n
        touched = any(active[i] or active[j] for i, j in self._pairs)
        pinched = any(active[i] and active[j] for i, j in self._pairs)
        return ContactState(force[:self._count].copy(), touched, pinched, not active.any())
