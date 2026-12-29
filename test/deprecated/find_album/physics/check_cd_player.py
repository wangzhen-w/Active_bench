"""Drop real discs onto the player's seat and across its raised lip."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, local_frame
from tasks.core.contact_sensors import Contacts
from tasks.registry import load_task
from test.physics.fixtures import add, check_mass, physics, scene


def check_drawer(ctx):
    from pxr import Gf, UsdGeom

    stage = scene(ctx)
    config = load_task("find_album").config
    limits = config.success
    trials = []
    for index, offset in enumerate((0., 1., 7.)):
        # Each assembly is free to move. Give the disc 4 mm to fall before
        # reaching the seat, enough to clear the lip even for the missed drop.
        y = (index - 1) * 270
        deck = add(stage, f"Deck{index}", "cd_player", 100, y)
        seat = local_frame(deck, "Seat")
        position = seat[:3, 3] * 1000 + [100, y + offset, 4.6]
        disc = add(stage, f"Disc{index}", "compact_disc", *position)
        UsdGeom.XformCommonAPI(disc).SetRotate(Gf.Vec3f(0, -90, 0))
        trials.append((offset, seat, str(deck.GetPath()), str(disc.GetPath())))

    with physics() as sim:
        bodies = sim.scene.rigid_objects
        sensors = [Contacts(sim, disc, deck) for _, _, deck, disc in trials]
        loads = []
        for step in range(200):
            sim.step(render=False)
            # Measure before the bodies can sleep and stop reporting force.
            if 40 <= step < 85:
                loads.append([sensor.read(limits.contact_n).support[0, 2] for sensor in sensors])

        for trial, force in zip(trials, np.mean(loads, axis=0), strict=True):
            offset, seat, deck, disc = trial
            check_mass(bodies[deck], "cd_player", "default")
            check_mass(bodies[disc], "compact_disc", "default")
            frame = np.linalg.solve(body_pose(bodies[deck]) @ seat, body_pose(bodies[disc]))
            radius = 1000 * np.linalg.norm(frame[:2, 3])
            height = 1000 * frame[2, 3]
            weight = bodies[disc].data.default_mass.item() * 9.81
            np.testing.assert_allclose(force, weight, rtol=.05)
            if offset <= 1.:
                # The tray supports the disc without snapping it to the centre.
                np.testing.assert_allclose([radius, height], [offset, .6], atol=.1)
                assert frame[2, 0] > np.cos(np.radians(.2))
            else:
                # This disc is supported too, but sits on the rim.
                assert radius > limits.center_mm and height > .6 + limits.height_mm
            print(f"drop {offset:g} mm  offset {radius:.3f} mm  height {height:.3f} mm  load {force:.4f} N")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        check_drawer(omni.usd.get_context())
