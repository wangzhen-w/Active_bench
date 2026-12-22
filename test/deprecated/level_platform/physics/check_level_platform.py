"""Mechanical fixtures. No camera motion, perception algorithms or task policies."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.core.transfer_task import tilt_deg
from tasks.registry import load_task
from test.physics.fixtures import add, physics, scene


def worktops(ctx):
    """Release the real leaf onto three suitable spacers and one undersize spacer."""
    from pxr import Gf, UsdGeom
    from tasks.definitions.level_platform import on_seat

    stage = scene(ctx)
    cases = [(16, 16), (26, 26), (36, 36), (36, 26)]
    seats = []
    for i, (gap, block) in enumerate(cases):
        x, y = 350*(i//2)-175, 360*(i%2)-180
        bench = add(stage, f"Bench{i}", "tilting_bench", x, y)
        select_variant(bench, "Clearance", gap)
        top = bench.GetChild("Leaf")
        UsdGeom.XformCommonAPI(top).SetRotate(Gf.Vec3f(0., -6., 0.))
        report_contacts(top)
        seats.append(local_frame(bench.GetChild("Frame"), "SeatCentre"))
        add(stage, f"Block{i}", f"spacer_{block}", x+65, y, 52.2-gap)
    limits = load_task("level_platform").config.success
    with physics() as sim:
        bodies = sim.scene.rigid_objects
        views = [Contacts(sim, f"/World/Block{i}", f"/World/Bench{i}/Frame", f"/World/Bench{i}/Leaf")
                 for i in range(len(cases))]
        forces = []
        for tick in range(500):
            sim.step(render=False)
            if 60 <= tick < 100:
                forces.append([v.read(.01).support[:, 2] for v in views])
        for i, (gap, h) in enumerate(cases):
            block = bodies[f"/World/Block{i}"]
            base = body_pose(bodies[f"/World/Bench{i}/Frame"])
            top = body_pose(bodies[f"/World/Bench{i}/Leaf"])
            assert on_seat(np.linalg.solve(base @ seats[i], body_pose(block)), limits)
            up, down = np.mean(forces, axis=0)[i]
            print("Spacer", gap, h, "deg", tilt_deg(top), "support (N)", up, down, flush=True)
            assert (tilt_deg(top) < limits.level_deg) == (h == gap)
            if gap == h:
                assert min(up, -down) > limits.load_n
                np.testing.assert_allclose(up+down, 9.81*block.data.default_mass.item(), atol=.02)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        worktops(context)
