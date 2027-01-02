"""Hydrostatics for a flexible circular tube in a shallow, upright basin. SI units."""

import numpy as np
from scipy.spatial.transform import Rotation


def wet_fraction(level):
    """Area below a chord of a unit circle. The centre is at zero."""
    u = np.clip(level, -1., 1.)
    return .5 + (np.arcsin(u) + u*np.sqrt(1.-u*u))/np.pi


class SurfaceWaves:
    """Small free-surface disturbances from the same displaced volume as the lift force.

    A damped linear wave equation spreads the change in locally displaced water.
    Neighbour fluxes cancel at the vessel wall. Remove the mean because Bath's
    volume balance already drives the uniform level. This model is one way.
    Slopes affect the optical interface, not the forces on the tube.
    """

    def __init__(self, radius=.1604, cells=100):
        from scipy.ndimage import distance_transform_edt

        self.dx = 2.*radius/cells
        axis = np.linspace(-radius, radius, cells+1)
        self.wet = (axis[:, None]**2 + axis[None, :]**2) <= radius**2
        self.links_x = self.wet[1:, :] & self.wet[:-1, :]
        self.links_y = self.wet[:, 1:] & self.wet[:, :-1]
        self.h = np.zeros_like(self.wet, dtype=float)
        self.velocity = self.h.copy()
        self.last = self.h.copy()
        self.count = self.wet.sum()
        # Extend the last in-basin value for interpolation at the wall. The
        # dry cells stay out of the wave equation and volume balance.
        self.extension = tuple(distance_transform_edt(~self.wet, return_distances=False, return_indices=True))

    def coordinates(self, xy):
        return xy / self.dx + (len(self.h)-1)*.5

    def _spread(self, sites, volumes):
        """Distribute each quadrature point over a patch the size of the wall."""
        from scipy.ndimage import gaussian_filter

        n = len(self.h)
        x, y = self.coordinates(sites).T
        x, y = x.clip(0., n-1.001), y.clip(0., n-1.001)
        i, j = x.astype(int), y.astype(int)
        u, v = x-i, y-j
        mass = np.zeros_like(self.h)
        np.add.at(mass, (i, j), volumes*(1-u)*(1-v))
        np.add.at(mass, (i+1, j), volumes*u*(1-v))
        np.add.at(mass, (i, j+1), volumes*(1-u)*v)
        np.add.at(mass, (i+1, j+1), volumes*u*v)
        return gaussian_filter(mass, .011/self.dx)/self.dx**2

    def advance(self, sites, volumes, dt):
        """Step by a camera exposure, substepping at a Courant number below 0.65."""
        # Effective group speed and damping for short waves in this shallow bowl.
        speed = .32
        steps = max(1, int(np.ceil(speed*dt/(.64*self.dx))))
        sub = dt/steps
        gain = (speed/self.dx)**2*sub
        loss = np.exp(-5.*sub)
        pushed = self._spread(sites, volumes)
        source = (pushed-self.last)*self.wet
        source -= self.wet*(source.sum()/self.count)
        # A fraction of the displacement travels as surface waves. The rest
        # equilibrates immediately through the volume term in Bath.step.
        source *= .23/steps
        self.last = pushed
        for _ in range(steps):
            x = np.diff(self.h, axis=0)*self.links_x*gain
            y = np.diff(self.h, axis=1)*self.links_y*gain
            self.velocity *= loss
            self.velocity[:-1] += x
            self.velocity[1:] -= x
            self.velocity[:, :-1] += y
            self.velocity[:, 1:] -= y
            self.h += self.velocity*sub + source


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
        self.displacement = None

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
        self.origin = base[:3].copy()
        self.rotation = rotation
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
        self.displacement = (local[:, :, :2].reshape(-1, 2), displaced.ravel())
        self.level = self.rest + float(displaced.sum())/self.area
        buoyancy = (998.*9.81*displaced)[:, :, None]*up
        # Drag is proportional to wetted width. Coefficients are estimates
        # for the 18 mm section radius, with a small linear term for wave losses.
        speed = np.linalg.norm(velocity, axis=2)
        resistance = np.sqrt(fraction)*(.075 + 998.*self.section*self.radius*np.pi/len(self.paths)*speed)
        load = buoyancy - resistance[:, :, None]*velocity
        self._apply(self.links, load.sum(axis=1), np.cross(offset, load).sum(axis=1), self.indices)
        reaction = -load.sum(axis=(0, 1))
        moment = -np.cross(sites-centre, load).sum(axis=(0, 1))
        self._apply(self.basin, reaction[None], moment[None], self.indices[:1])
