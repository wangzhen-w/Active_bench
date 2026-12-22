"""Drop a rework marker into each inspection tray recess under gravity in Isaac."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, local_frame, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import corner_motion_mm, tilt_deg
from tasks.registry import load_task
from test.physics.fixtures import add, check_mass, physics, scene


def check(ctx):
    stage = scene(ctx)
    task = load_task("mark_surface_defect")
    limits = task.config.success
    wells = []
    # Each tray carries just one block, as in the task. Start 3 mm above the floor.
    for i, x in enumerate((-220, 0, 220)):
        tray = add(stage, f"Tray{i}", "inspection_tray", x, 0)
        select_variant(tray, "Scuff", i)
        well = local_frame(tray, f"Well{i}")
        dx, y, height = well[:3, 3]*1000
        add(stage, f"Marker{i}", "rework_marker", x+dx, y, height+3)
        wells.append(well)

    with physics() as sim:
        bodies = sim.scene.rigid_objects
        sensors, starts = [], []
        for i in range(len(wells)):
            tray = bodies[f"/World/Tray{i}"]
            check_mass(tray, "inspection_tray", i)
            check_mass(bodies[f"/World/Marker{i}"], "rework_marker", "default")
            starts.append(body_pose(tray))
            sensors.append(Contacts(sim, f"/World/Marker{i}", f"/World/Tray{i}"))

        forces = []
        for step in range(200):
            sim.step(render=False)
            # Sample after impact but before the bodies can sleep.
            if 45 <= step < 95:
                forces.append([sensor.read(limits.contact_n).support[0, 2] for sensor in sensors])

        for i, well in enumerate(wells):
            tray, marker = bodies[f"/World/Tray{i}"], bodies[f"/World/Marker{i}"]
            relative = np.linalg.solve(body_pose(tray) @ well, body_pose(marker))
            offset = relative[:3, 3]*1000
            motion = corner_motion_mm(body_pose(tray), starts[i], task.station_mm)
            support = float(np.mean(np.asarray(forces)[:, i]))
            weight = 9.81 * marker.data.default_mass.item()
            print(f"Well{i}", "offset (mm)", np.round(offset, 3), "tilt (deg)", round(tilt_deg(relative), 4),
                  "tray motion (mm)", round(motion, 3), "support and weight (N)",
                  round(support, 4), round(weight, 4), flush=True)
            np.testing.assert_allclose(offset, 0., atol=.35)
            np.testing.assert_allclose(support, weight, rtol=.045)
            assert support >= limits.support_n
            assert tilt_deg(relative) < 1.
            assert motion <= limits.station_motion_mm
            for body in (tray, marker):
                assert body.data.root_lin_vel_w[0].norm() < limits.linear_mm_s*.001
                assert body.data.root_ang_vel_w[0].norm() < limits.angular_rad_s


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        check(omni.usd.get_context())
