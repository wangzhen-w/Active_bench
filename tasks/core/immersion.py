"""Hydrostatics for a flexible circular tube in a shallow, upright basin. SI units."""

import numpy as np
from scipy.spatial.transform import Rotation


def wet_fraction(level):
    """Area below a chord of a unit circle. The centre is at zero."""
    u = np.clip(level, -1., 1.)
    return .5 + (np.arcsin(u) + u*np.sqrt(1.-u*u))/np.pi


class Bath:
    """A free surface with displacement, buoyancy, drag and reaction on the vessel.

    The tube is integrated at two Gauss points per link. Air volume is constant
    over an inspection. The bath moves with the bowl and does not simulate slosh.
    """

    def __init__(self, radius, section, paths):
        self.radius = radius
        self.section = section
        self.paths = paths
        angle = np.pi/len(paths)
        self.samples = radius*np.array([
            [np.cos(a)-1., np.sin(a), 0.] for a in (-angle/np.sqrt(3), angle/np.sqrt(3))])
        self.volume = np.pi*section**2 * radius*angle
        self.area = np.pi*.1604**2
        self.rest = .065
        self.level = self.rest

    def bind(self, simulation):
        import torch

        view = simulation.context.physics_sim_view
        self.links = view.create_rigid_body_view("/World/Tube/Arc*")
        self.basin = view.create_rigid_body_view("/World/Basin")
        self.order = np.array([self.links.prim_paths.index(path) for path in self.paths])
        self.indices = torch.arange(self.links.count, dtype=torch.int32, device=self.links.get_transforms().device)
        self.com = self.links.get_coms()[:, :3].cpu().numpy()
        self.basin_com = self.basin.get_coms()[0, :3].cpu().numpy()

    @staticmethod
    def _apply(view, force, moment, indices):
        import torch

        view.apply_forces_and_torques_at_position(
            force_data=torch.as_tensor(force, dtype=torch.float32, device=indices.device),
            torque_data=torch.as_tensor(moment, dtype=torch.float32, device=indices.device),
            position_data=None, indices=indices, is_global=True)

    def poses(self):
        pose = self.links.get_transforms().cpu().numpy()[self.order]
        return pose[:, :3], Rotation.from_quat(pose[:, 3:]).as_matrix()

    def step(self):
        base = self.basin.get_transforms()[0].cpu().numpy()
        v = self.basin.get_velocities()[0].cpu().numpy()
        rotation = Rotation.from_quat(base[3:]).as_matrix()
        up = rotation[:, 2]
        centre = base[:3]+rotation@self.basin_com
        pose = self.links.get_transforms().cpu().numpy()
        motion = self.links.get_velocities().cpu().numpy()
        frame = Rotation.from_quat(pose[:, 3:]).as_matrix()
        sites = pose[:, None, :3] + self.samples @ frame.transpose(0, 2, 1)
        cm = pose[:, :3] + np.einsum("nij,nj->ni", frame, self.com)
        offset = sites - cm[:, None]
        velocity = motion[:, None, :3] + np.cross(motion[:, None, 3:], offset)
        velocity -= v[:3] + np.cross(v[3:], sites-centre)
        local = (sites-base[:3])@rotation
        z = local[:, :, 2]
        inside = (np.linalg.norm(local[:, :, :2], axis=2) < .162) & (z > .005)
        # A tilted cross section projects to a smaller vertical radius.
        vertical = self.section * np.sqrt(np.maximum(.001, 1.-(frame[:, :, 1]@up)**2))
        fraction = wet_fraction((self.level-z)/vertical[:, None])*inside
        displaced = self.volume*fraction
        self.level = self.rest + float(displaced.sum())/self.area
        buoyancy = (998.*9.81*displaced)[:, :, None]*up
        # Drag is proportional to wetted width. Coefficients are estimates
        # for 19 mm of rubber, with a small linear term for wave losses.
        speed = np.linalg.norm(velocity, axis=2)
        resistance = np.sqrt(fraction)*(.075 + 998.*self.section*self.radius*np.pi/len(self.paths)*speed)
        load = buoyancy - resistance[:, :, None]*velocity
        self._apply(self.links, load.sum(axis=1), np.cross(offset, load).sum(axis=1), self.indices)
        reaction = -load.sum(axis=(0, 1))
        moment = -np.cross(sites-centre, load).sum(axis=(0, 1))
        self._apply(self.basin, reaction[None], moment[None], self.indices[:1])
