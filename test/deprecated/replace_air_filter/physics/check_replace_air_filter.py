"""Mechanical fixtures. No camera motion, perception algorithms or task policies."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, local_frame, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.registry import load_task
from test.physics.fixtures import add, check_mass, physics, scene


def filters(ctx):
    """Gravity-load both possible cartridge orientations."""
    from tasks.definitions.replace_air_filter import fit

    stage = scene(ctx)

    docks = []
    for i, (flow, angle) in enumerate((("positive", 0), ("negative", 180))):
        x = 300*i - 150
        cleaner = add(stage, f"Cleaner{i}", "air_cleaner", x, 0)
        select_variant(cleaner, "Airflow", flow)
        add(stage, f"Spare{i}", "clean_filter", x, 0, 23., angle)
        caddy = add(stage, f"Caddy{i}", "filter_caddy", x, -240)
        add(stage, f"Used{i}", "spent_filter", x+54, -240, 16., angle)
        docks.append((f"Spare{i}", f"Cleaner{i}", local_frame(cleaner, "Seat"), "clean_filter"))
        docks.append((f"Used{i}", f"Caddy{i}", local_frame(caddy, "ReturnSeat"), "spent_filter"))

    limits = load_task("replace_air_filter").config.success
    with physics() as sim:
        bodies = sim.scene.rigid_objects
        views = [Contacts(sim, "/World/"+key, "/World/"+lower) for key, lower, _, _ in docks]
        force = []
        for tick in range(250):
            sim.step(render=False)
            if 55 <= tick < 90:
                force.append([view.read(.005).support[0, 2] for view in views])
        force = np.mean(force, axis=0)
        for i, (key, target, seat, asset) in enumerate(docks):
            item = bodies["/World/"+key]
            check_mass(item, asset, "default")
            used = key.startswith("Used")
            if key == "Spare1":
                seat = seat @ np.diag([-1, -1, 1, 1])
            rel = np.linalg.solve(body_pose(bodies["/World/"+target]) @ seat, body_pose(item))
            print("Seated", key, rel[:3, 3]*1000, "N", force[i], flush=True)
            assert fit(rel, (94, 21) if used else (92, 20), limits, reversible=used)[0]
            np.testing.assert_allclose(force[i], 9.81*item.data.default_mass.item(), rtol=.05)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        filters(context)
