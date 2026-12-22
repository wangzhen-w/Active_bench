"""Drop complete two-storey stacks under gravity and measure each load path."""

import argparse
from itertools import product

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import tilt_deg
from tasks.registry import load_task
from test.physics.fixtures import add, check_mass, physics, scene


def check_stacks(ctx, chimney):
    """Check all four wall arrangements with the specified roof orientation."""
    stage = scene(ctx)
    config = load_task("build_card_house").config
    stacks = []
    for i, (lower, upper) in enumerate(product(("Blue", "Gold"), ("Jade", "Lilac"))):
        x, y = (-200, 100)[i // 2], (-180, 180)[i % 2]
        parts = {}
        goals = {}
        below = {}

        def piece(name, dx, dy, z, clearance, yaw=0):
            # Give each new layer a further 0.3 mm air gap before the drop.
            asset = config.objects[name].asset
            label = f"{name}{i}"
            parts[name] = "/World/" + label
            goals[name] = (dx, dy, z)
            return add(stage, label, asset, x + dx, y + dy, z + clearance, yaw)

        board = piece("Board", 0, 0, 0, 0)
        select_variant(board, "Design", lower + upper + chimney)
        for sign in (1, -1):
            base = lower if sign == 1 else ("Gold" if lower == "Blue" else "Blue")
            top = upper if sign == 1 else ("Lilac" if upper == "Jade" else "Jade")
            piece(base, -50, 23 * sign, 10, .3)
            piece(top, -50, 23 * sign, 47, .6)
            below[base] = ("Board",)
            below[top] = (base,)
        piece("Roof", -50, 0, 84, .9, 0 if chimney == "Left" else 180)
        below["Roof"] = ("Jade", "Lilac")
        stacks.append((parts, goals, below))

    with physics() as sim:
        bodies = sim.scene.rigid_objects
        contacts = {}
        for parts, _, below in stacks:
            for name, path in parts.items():
                check_mass(bodies[path], config.objects[name].asset, "default")
            for name, supports in below.items():
                contacts[parts[name]] = Contacts(sim, parts[name], *(parts[k] for k in supports))

        loads = {path: [] for path in contacts}
        lowest = 0.
        for step in range(250):
            sim.step(render=False)
            if step < 40:
                # Check the landing, too. A tilted block can cross the plane
                # with one edge even when its centre is at the correct height.
                for parts, _, below in stacks:
                    poses = {k: body_pose(bodies[path]) for k, path in parts.items()}
                    for name, supports in below.items():
                        half_x, half_y = (21.1, 50.) if name == "Roof" else (16., 16.)
                        for support in supports:
                            pose = np.linalg.solve(poses[support], poses[name])
                            top = 10. if support == "Board" else 37.
                            z = pose[2, 3] * 1000 - top
                            gap = z - half_x * abs(pose[2, 0]) - half_y * abs(pose[2, 1])
                            lowest = min(lowest, gap)
                            assert gap >= -.05, (name, support, step, gap)
            if 40 <= step < 85:
                for path, contact in contacts.items():
                    loads[path].append(contact.read(.01).support[:, 2].copy())
        forces = {path: np.mean(samples, axis=0) for path, samples in loads.items()}
        for parts, goals, below in stacks:
            base = body_pose(bodies[parts["Board"]])
            for k, supports in below.items():
                body = bodies[parts[k]]
                pose = np.linalg.solve(base, body_pose(body))
                np.testing.assert_allclose(pose[:3, 3] * 1000, goals[k], atol=.5)
                assert tilt_deg(pose) < 1
                assert float(body.data.root_lin_vel_w[0].norm()) < .002
                assert float(body.data.root_ang_vel_w[0].norm()) < .08
                # Each block carries its own weight plus the corresponding
                # reaction force from the storey immediately above it.
                upward = forces[parts[k]]
                downward = body.data.default_mass.item() * 9.81
                for top, support in below.items():
                    if k in support:
                        downward += forces[parts[top]][support.index(k)]
                assert np.all(upward > config.success.support_n)
                np.testing.assert_allclose(upward.sum(), downward, rtol=.04)
            print(chimney, parts["Board"], "roof support (N)", forces[parts["Roof"]].round(4), flush=True)
        print(chimney, "lowest landing clearance (mm)", round(lowest, 5), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        for direction in ("Left", "Right"):
            check_stacks(omni.usd.get_context(), direction)
