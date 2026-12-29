"""Mechanical fixtures. No camera motion, perception algorithms or task policies."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, select_variant
from test.physics.fixtures import add, physics, scene


def pins(ctx):
    """Apply the same axial test load. A 9 mm offset must block the tip against the lug."""
    from pxr import UsdPhysics

    from tasks.core.instrument_task import set_slide_start

    stage = scene(ctx)
    cases = [(-9, 9), (0, 0), (9, -9), (9, 0)]
    for i, (dx, start) in enumerate(cases):
        root = add(stage, f"Clevis{i}", "clevis_fixture", 340*(i//2)-170, 380*(i%2)-165)
        select_variant(root, "Bore", dx+9)
        set_slide_start(root.GetChild("Lug"), start)
        drive = UsdPhysics.DriveAPI(root.GetChild("Travel"), "linear")
        drive.GetTargetPositionAttr().Set(.0505)
        drive.GetMaxForceAttr().Set(3.)
        drive.GetStiffnessAttr().Set(4000.)
        drive.GetDampingAttr().Set(55.)
    with physics() as sim:
        bodies = sim.scene.rigid_objects
        for _ in range(460):
            sim.step(render=False)
        for i, (dx, start) in enumerate(cases):
            frame, pin = (body_pose(bodies[f"/World/Clevis{i}/{name}"]) for name in ("Frame", "Pin"))
            projection = np.linalg.solve(frame, pin)[1, 3]*1000-30
            print("Clevis", dx, start, "pin projection (mm)", projection, flush=True)
            if dx+start == 0:
                assert 4.5 < projection < 6.1
            else:
                assert -42 < projection < -41


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        pins(context)
