"""Find a steel stud behind gypsum and leave a vertical crayon mark on its centre."""

import numpy as np
from pydantic import PositiveFloat
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from env.seed import sample_choice, sample_xy
from tasks.core.base_task import BaseTask, Config, LayoutKey, Outcome, StableRelease, body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import WorkstationConfig, arrange, corner_motion_mm

GRIP = "Finder/Handle"
BOB = "Finder/Pendulum"
WAX_RADIUS_MM = 3.5
WAX_SIDES = 16


class Limits(Config):
    point_n: PositiveFloat
    contact_n: PositiveFloat
    centre_mm: PositiveFloat
    width_mm: PositiveFloat
    min_length_mm: PositiveFloat
    max_length_mm: PositiveFloat
    stable_s: PositiveFloat
    linear_mm_s: PositiveFloat
    angular_rad_s: PositiveFloat


class PartitionConfig(WorkstationConfig):
    assets = {"Wall": "drywall_panel", "Finder": "magnetic_finder", "Crayon": "layout_crayon", "Rest": "crayon_rest"}
    success: Limits


def layout(seed):
    positions = tuple(sample_xy(seed, key, x, y) for key, x, y in (
        ("partition", 8, 11), ("finder", 14, 12), ("cradle", 14, 18)))
    return LayoutKey("partition", sample_choice(seed, "stud.centre", range(-84, 85, 12)), positions)


def pull(position, centre):
    """Finite-width approximation to a pole near the steel flange. SI, in panel coordinates.

    Five equally spaced samples over the face of the channel. A softened inverse fourth
    power approximates falloff outside the magnet. The absolute pull is an estimate.
    """
    x, y, z = position
    dz = np.clip(z, .051, .519)-z
    d = np.empty((5, 3))
    d[:, 0] = .0125-x
    d[:, 1] = centre-y+np.arange(-2, 3)*.0068
    d[:, 2] = dz
    weight = (.017**2+np.einsum("ij,ij->i", d, d))**-2.5
    return (1.15e-6/len(d))*(weight @ d)


def line_score(points_mm, centre_mm, limits):
    if not len(points_mm):
        return False, dict(marked=False)
    y, z = np.asarray(points_mm).T
    span = float(np.ptp(z))
    width = float(np.ptp(y))
    error = float(np.max(np.abs(y-centre_mm)))
    # The inscribed circles of adjacent wax deposits must meet in the wall plane.
    overlap = 2 * WAX_RADIUS_MM * np.cos(np.pi / WAX_SIDES)
    tree = cKDTree(points_mm)
    neighbours = tree.sparse_distance_matrix(tree, overlap, output_type="coo_matrix")
    connected = connected_components(neighbours, directed=False, return_labels=False) == 1
    valid = (connected and limits.min_length_mm <= span <= limits.max_length_mm
             and width <= limits.width_mm and error <= limits.centre_mm)
    return valid, dict(marked=True, centre_error_mm=error, width_mm=width, length_mm=span, continuous=connected)


def draw(mesh, marks_mm):
    """Small overlapping wax deposits on the movable plaster face, independent of the stud."""
    from pxr import Vt

    n = WAX_SIDES
    t = -np.arange(n)*(2.*np.pi/n)
    off = WAX_RADIUS_MM*np.stack([np.cos(t), np.sin(t)], axis=-1)
    points = np.full((len(marks_mm), n, 3), -.23)
    points[:, :, 1:] = np.asarray(marks_mm)[:, None]+off
    xyz = Vt.Vec3fArray.FromNumpy((.001*points).reshape(-1, 3).astype("float32"))
    mesh.CreatePointsAttr(xyz)
    mesh.CreateExtentAttr(mesh.ComputeExtent(xyz))
    mesh.CreateFaceVertexCountsAttr([n]*len(marks_mm))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(np.arange(n*len(marks_mm), dtype="int32")))
    mesh.MakeVisible()


def wax_centre(site, tip):
    """Locate a 7 mm wax patch on the 8 mm flat end, in wall coordinates (mm)."""
    # A contact manifold can switch from one edge of the nib to the other
    # without moving the crayon. Keep the patch inside the tip's footprint.
    offset = site - tip
    room = 4. - WAX_RADIUS_MM
    return tip + offset * (room / max(room, np.linalg.norm(offset)))


class MarkWallStud(BaseTask):
    Config = PartitionConfig
    layout_key = staticmethod(layout)

    def setup(self, stage, *, seed):
        from pxr import UsdGeom, UsdShade

        super().setup(stage, seed=seed)
        key = layout(seed)
        wall = self.objects["Wall"]
        select_variant(wall, "Framing", (key.variant+84)//12)
        self.steel = local_frame(wall, "Stud")[1, 3]
        for names, (x, y) in zip((("Wall",), ("Finder",), ("Rest", "Crayon")), key.offsets_mm, strict=True):
            for k in names:
                arrange(self.objects[k], self.config.objects[k], dx_mm=x, dy_mm=y)
        self.pole = local_frame(self.objects["Finder"].GetChild("Pendulum"), "Pole")
        self.seat = local_frame(self.objects["Rest"], "Seat")
        self.point = local_frame(self.objects["Crayon"], "Point")
        self.paint = UsdGeom.Mesh.Define(stage, "/World/Wall/CrayonMarks")
        self.paint.CreateSubdivisionSchemeAttr("none")
        self.paint.MakeInvisible()
        wax = UsdShade.Material.Get(stage, "/World/Crayon/Looks/Wax")
        UsdShade.MaterialBindingAPI.Apply(self.paint.GetPrim()).Bind(wax)
        for path in (GRIP, BOB, "Crayon"):
            report_contacts(stage.GetPrimAtPath("/World/"+path))

    def _bind(self, simulation):
        import torch

        self._body = {k: simulation.scene.rigid_objects["/World/"+k] for k in (GRIP, BOB, "Wall", "Crayon")}
        self._wall = self._body["Wall"].root_physx_view
        self._magnet = self._body[BOB].root_physx_view
        self._index = torch.zeros(1, dtype=torch.int32, device=self._magnet.get_transforms().device)

    def settle(self, simulation, steps):
        self._bind(simulation)
        for _ in range(steps):
            self.before_step()
            simulation.step()

    def _reset(self, simulation):
        self._bind(simulation)
        self._dt = simulation.settings.dt
        self._contacts = [Contacts(simulation, "/World/"+k) for k in (GRIP, BOB, "Crayon")]
        self._tip = simulation.context.physics_sim_view.create_rigid_contact_view(
            "/World/Crayon", filter_patterns=["/World/Wall"], max_contact_data_count=32)
        self._release = StableRelease(simulation, self.config.success, *self._body.values())
        self._original = body_pose(self._body["Wall"])
        self.marks = []
        self._stroke = line_score(self.marks, self.steel*1000, self.config.success)
        self.swing_deg = 0.
        self._failure = None

    def before_step(self):
        """Apply attraction at the pole and its equal and opposite reaction to the panel."""
        import torch

        wall = body_pose(self._body["Wall"])
        pole = (body_pose(self._body[BOB]) @ self.pole)[:3, 3]
        local = (pole-wall[:3, 3]) @ wall[:3, :3]
        force = wall[:3, :3] @ pull(local, self.steel)
        data = torch.as_tensor(force[None], dtype=torch.float32, device=self._index.device)
        point = torch.as_tensor(pole[None], dtype=torch.float32, device=self._index.device)
        for view, load in ((self._magnet, data), (self._wall, -data)):
            view.apply_forces_and_torques_at_position(force_data=load, torque_data=None, position_data=point,
                                                      indices=self._index, is_global=True)

    def _transfer(self, crayon, wall):
        force, points, _, _, counts, starts = self._tip.get_contact_data(dt=self._dt)
        n, first = int(counts[0, 0]), int(starts[0, 0])
        old = len(self.marks)
        for i in range(first, first+n):
            if abs(float(force[i, 0])) < self.config.success.point_n:
                continue
            site = points[i].cpu().numpy()
            nib = (site-crayon[:3, 3]) @ crayon[:3, :3]
            if nib[0] < self.point[0, 3]-.003 or np.linalg.norm(nib[1:]) > .006:
                continue
            x, *contact = 1000*((site-wall[:3, 3]) @ wall[:3, :3])
            tip = (crayon @ self.point)[:3, 3]
            projected = 1000*((tip-wall[:3, 3]) @ wall[:3, 1:3])
            y, z = wax_centre(contact, projected)
            if abs(x) < 1.5 and 51 < z < 538 and abs(y) < 386:
                if not self.marks or np.min(np.linalg.norm(np.asarray(self.marks)-[y, z], axis=1)) > 1.8:
                    self.marks.append((y, z))
        if len(self.marks) != old:
            draw(self.paint, self.marks)
            self._stroke = line_score(self.marks, self.steel*1000, self.config.success)
        return n > 0

    def _evaluate(self):
        limits = self.config.success
        wall, marker = (body_pose(self._body[k]) for k in ("Wall", "Crayon"))
        swing = body_pose(self._body[GRIP])[:3, 1] @ body_pose(self._body[BOB])[:3, 2]
        self.swing_deg = max(self.swing_deg, float(np.degrees(np.arcsin(min(1., abs(swing))))))
        contact = self._transfer(marker, wall)
        valid, stroke = self._stroke
        metrics = stroke.copy()
        released = all(sensor.read(limits.contact_n).released for sensor in self._contacts)
        motion = corner_motion_mm(wall, self._original, (150, 816, 559))
        if motion > 8.:
            self._failure = "partition_moved"
        seconds = self._release.update(placed=released and not contact and valid, contact=released)
        metrics.update(released=released, stable_seconds=seconds, peak_swing_deg=self.swing_deg, panel_motion_mm=motion)
        return Outcome(not self._failure and seconds >= limits.stable_s, metrics, self._failure)

    def _sweep(self, p, direction, label):
        """Stop when the bob is tracking the wall rather than the hand. Read the bob's actual position."""
        start = p.chains["R"].fk(p.current("R")[:6])
        for i in range(98):
            now = p.current("R")
            goal = start[:3, 3]+[0., direction*(i+1)*3.2, 0.]
            q = p.chains["R"].solve(goal, seed=now[:6], rot=start[:3, :3], continuous=True)
            p.step(R=np.r_[q, now[6]])
            pole = p.fixture(BOB, self.pole)
            offset = direction*(pole[1, 3]-p.pose(BOB)[1, 3])
            if i > 4 and offset < -17.:
                p.hold(.48)
                if direction*(p.fixture(BOB, self.pole)[1, 3]-p.pose(BOB)[1, 3]) < -12.:
                    p.mark(label)
                    return p.fixture(BOB, self.pole)[1, 3]
        raise RuntimeError("No sustained deflection across the partition")

    def _locate(self, p):
        start = p.pose(GRIP)
        rot = p.rotation("y", -55) @ p.vertical(0)
        p.look("approach finder")
        p.pick("R", GRIP, (-43, 0, 77), rot, 48., 20.8, 166., lift_view="watch pendulum")
        scan = p.pose("Wall")
        p.guide("R", GRIP, scan, [-16, -150, 79], 1.98, "near plaster")
        one = self._sweep(p, 1, "first pull")
        p.look("opposite side")
        # The iron attracts the magnet over a band. Cross the band from the
        # other side and average the two observations to cancel the lag.
        p.guide("R", GRIP, scan, [-16, min(148., one-scan[1, 3]+74.), 79], 1.52, "beyond stud")
        p.hold(.42)
        two = self._sweep(p, -1, "return pull")
        y = (one+two)/2
        p.guide("R", GRIP, scan, [-16, y-scan[1, 3], 79], .76, "centre bob")
        p.hold(.52)
        p.guide("R", GRIP, scan, [-77, y-scan[1, 3], 79], .92, "clear wall")
        p.look("reach for red")
        p.guide("R", GRIP, start, [0, 0, 75], 2.08, "carry back")
        p.guide("R", GRIP, start, [0, 0, 1.6], .98, "park finder")
        p.grip("R", 48, tag="release finder")
        p.move("R", start[:3, 3]+[-43, 0, 174], rot=rot, linear=True, t=1.1)
        p.home("R", t=2.34)
        return y

    def play_once(self, p):
        y = self._locate(p)
        rot = p.rotation("y", -53) @ p.vertical(0)
        p.pick("L", "Crayon", [0, 0, 0], rot, 40, 18.4, 173, lift_view="mark centre")
        goal = p.pose("Wall")
        goal[1, 3] = y
        gap = -1000*self.point[0, 3]
        p.guide("L", "Crayon", goal, [gap-34, 0, 158], 2.08, "align crayon")
        p.guide("L", "Crayon", goal, [gap+1.45, 0, 158], .8, "touch wall")
        p.guide("L", "Crayon", goal, [gap+1.7, 0, 105], 1.28, "draw line")
        p.guide("L", "Crayon", goal, [gap-45, 0, 105], .84, "lift tip")
        seat = p.fixture("Rest", self.seat)
        p.guide("L", "Crayon", seat, [0, 0, 79], 1.96, "return crayon")
        p.guide("L", "Crayon", seat, [0, 0, 1.6], .88, "lower crayon")
        p.grip("L", 42., tag="release crayon")
        p.move("L", seat[:3, 3]+[0, 0, 94], rot=rot, linear=True, t=1.04)
        p.home("L", t=2.4)
