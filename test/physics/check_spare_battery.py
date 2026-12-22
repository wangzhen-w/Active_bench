"""Isaac gravity fixtures for the camera charger and foam insert. No policy or camera motion."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, local_frame, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import tilt_deg
from tasks.registry import load_task
from tasks.definitions.pack_spare_battery import BAYS, fit
from test.physics.fixtures import add, check_mass, physics, scene


def check(ctx):
    stage = scene(ctx)
    mounts, models = {}, {}
    charger = add(stage, "Charger", "battery_charger", -163, 0)
    models["Charger"] = "battery_charger"
    select_variant(charger, "Charge", "Middle")
    for bay in BAYS:
        seat = local_frame(charger, bay+"Seat")
        x, y, h = seat[:3, 3]*1000
        add(stage, "Pack"+bay, "spare_battery", -163+x, y, h+3)
        mounts["Pack"+bay] = ("Charger", seat, 0.)
    # A reversed pack physically fits but fails the polarity test. A pack turned
    # across the pocket bridges the foam shoulders, 8 mm above the lining.
    cases = [("Left", -188, 194, 90, 0), ("Right", -188, -194, -90, 0),
             ("Reverse", 12, 194, 90, 180), ("Across", 12, -194, -90, 90)]
    for label, x, y, angle, turn in cases:
        name = "Case"+label
        case = add(stage, name, "battery_case", x, y, yaw=angle)
        models[name] = "battery_case"
        add(stage, label, "spare_battery", x, y, 22, yaw=angle+turn)
        mounts[label] = (name, local_frame(case, "Seat"), 8. if label == "Across" else 0.)

    limits = load_task("pack_spare_battery").config.success
    with physics() as sim:
        bodies = {key: sim.scene.rigid_objects["/World/"+key] for key in (*models, *mounts)}
        for key, body in bodies.items():
            check_mass(body, models.get(key, "spare_battery"), "default")
        sensors = {key: Contacts(sim, "/World/"+key, "/World/"+base)
                   for key, (base, _, _) in mounts.items()}
        forces = []
        for step in range(200):
            sim.step(render=False)
            if 45 <= step < 95:
                forces.append([sensor.read(limits.contact_n).support[0, 2] for sensor in sensors.values()])

        results = {}
        for i, (label, (base, seat, z)) in enumerate(mounts.items()):
            body = bodies[label]
            relative = np.linalg.solve(body_pose(bodies[base]) @ seat, body_pose(body))
            offset = relative[:3, 3]*1000
            force = float(np.mean(np.asarray(forces)[:, i]))
            print(label, "offset from seat (mm)", np.round(offset, 3),
                  "tilt (deg)", round(tilt_deg(relative), 4),
                  "support (N)", round(force, 4), flush=True)
            results[label] = (base, body, relative, z, force)

        for label, (base, body, relative, z, force) in results.items():
            offset = relative[:3, 3]*1000
            np.testing.assert_allclose(offset, (0, 0, z), atol=.35)
            np.testing.assert_allclose(force, 9.81*body.data.default_mass.item(), rtol=.045)
            assert tilt_deg(relative) < 1.
            assert body.data.root_lin_vel_w[0].norm() < limits.linear_mm_s*.001
            assert body.data.root_ang_vel_w[0].norm() < limits.angular_rad_s
            if base != "Charger":
                assert fit(relative, limits)[0] == (label in ("Left", "Right")), label


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        check(omni.usd.get_context())
