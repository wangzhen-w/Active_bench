"""Exercise the three loading conditions of the archived dishwasher."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose
from tasks.core.contact_sensors import Contacts
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import physics


def spray(ctx, *, all_layouts=False):
    """With the rack home, the same initial angular velocity tests three real loads."""
    from pxr import Gf, UsdGeom, UsdPhysics

    from env.scene.composition import compose_scene
    from tasks.definitions.clear_spray_arm import RACK, SPRAY, TOOLS, layout

    task = load_task("clear_spray_arm")
    seeds = seeds_for("clear_spray_arm") if all_layouts else (0, 1, 2, 3)
    for seed in seeds:
        side, _, blocked, _, opening = layout(seed)
        for moved in (None, "Short", blocked):
            ctx.new_stage()
            stage = ctx.get_stage()
            compose_scene(stage, limits=task.config.scene_limits)
            task.setup(stage, seed=seed)
            # Seat everything before the trial. Only the chosen blade changes slots.
            lifted = task._rack_home @ task._free
            for name in (*TOOLS, "BowlA", "BowlB", "Washer/Rack", "Washer/Spray"):
                body = stage.GetPrimAtPath("/World/"+name)
                xf = UsdGeom.XformCommonAPI(body)
                start = xf.GetXformVectors(0.)[0]
                point = (Gf.Vec3d(*lifted[:2, 3], start[2]) if name == moved
                         else start+Gf.Vec3d(.001*opening, 0., 0.))
                xf.SetTranslate(point)
            rotor = stage.GetPrimAtPath(SPRAY)
            UsdPhysics.RigidBodyAPI(rotor).CreateAngularVelocityAttr(Gf.Vec3f(0., 0., -side*92.))
            with physics() as sim:
                bodies = sim.scene.rigid_objects
                detector = Contacts(sim, SPRAY, *("/World/"+key for key in TOOLS))
                peak = np.zeros(len(TOOLS))
                angles = []
                for _ in range(round(6/sim.settings.dt)):
                    sim.step(render=False)
                    vane = body_pose(bodies[SPRAY])
                    angles.append(np.arctan2(vane[1, 0], vane[0, 0]))
                    force = detector.read(.01).support
                    peak = np.maximum(peak, np.linalg.norm(force, axis=1))
                turn = np.degrees(np.ptp(np.unwrap(angles)))
                hits = [key for key, value in zip(TOOLS, peak) if value > .01]
                print("Spray", seed, "moved", moved, "struck", hits, "turn", turn,
                      "peak N", peak, flush=True)
                assert abs(body_pose(bodies[RACK])[0, 3] - task._rack_home[0, 3]) < .003
                if moved == blocked:
                    assert not hits and turn >= 360.
                else:
                    assert hits == [blocked] and turn < 180.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    parser.add_argument("--all-spray-layouts", action="store_true",
                        help="Test blocked, wrong and cleared loads in every registered dishwasher layout")
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        context = omni.usd.get_context()
        spray(context, all_layouts=args.all_spray_layouts)
        print("Fixture passed", spray.__name__, flush=True)
