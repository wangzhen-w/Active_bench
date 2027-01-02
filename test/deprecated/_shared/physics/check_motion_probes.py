"""Exercise passive cues in isolated Isaac fixtures, independently of expert trajectories."""

import argparse

import numpy as np

from env.simulation.runtime import application
from tasks.core.base_task import body_pose, local_frame, report_contacts, select_variant
from tasks.core.contact_sensors import Contacts
from tasks.definitions.hang_tool_caddy import ENDS
from tasks.definitions.pack_tennis_ball import BALLS
from tasks.definitions.restack_loose_block import BLUE, link, loose_block
from tasks.definitions.serve_boiled_egg import EGGS
from tasks.definitions.slide_shuffle_puck import surface
from tasks.registry import load_task
from test.layouts.bank import seeds_for
from test.physics.fixtures import add, physics, scene


def settle(sim, ticks):
    for _ in range(ticks):
        sim.step(render=False)


def impulse(body, *, linear=(0., 0., 0.), spin=0.):
    """Controlled test input in m/s and rad/s. Never set an object's pose."""
    import torch

    state = torch.tensor([[*linear, 0., 0., spin]], device=body.device, dtype=torch.float32)
    body.write_root_velocity_to_sim(state)


def egg(ctx):
    name = "serve_boiled_egg"
    task = load_task(name)
    task.setup(scene(ctx), seed=seeds_for(name)[0])
    with physics() as sim:
        settle(sim, 100)
        shells = {}
        for key in EGGS:
            bodies = sim.scene.rigid_objects
            shells[key] = bodies["/World/"+key+"/Shell"]
            # Begin with both parts turning together. Briefly stop only the shell.
            impulse(shells[key], spin=4.)
            impulse(bodies["/World/"+key+"/Inside"], spin=4.)
        settle(sim, 30)
        for _ in range(16):
            for shell in shells.values():
                impulse(shell)
            settle(sim, 1)
        ref = {key: body_pose(shell) for key, shell in shells.items()}
        settle(sim, 175)
        turn = {}
        for key, shell in shells.items():
            relative = np.linalg.solve(ref[key], body_pose(shell))
            turn[key] = np.degrees(np.arctan2(relative[1, 0], relative[0, 0]))
        print("Shell rotations after release (deg)", turn, flush=True)
        assert abs(turn[task.boiled]) < 2. and turn[task.raw] > 12., turn


def tennis(ctx):
    """Compare the first rebound after simultaneous drops, with the fresh ball on either side."""
    from pxr import Gf, UsdGeom

    name = "pack_tennis_ball"
    height = .17
    sides = set()
    for seed in seeds_for(name):
        task = load_task(name)
        task.setup(scene(ctx), seed=seed)
        sides.add(task._good)
        rest = {}
        for key in BALLS:
            ball = task.objects[key]
            origin = ball.GetAttribute("xformOp:translate").Get()
            rest[key] = origin[2]
            UsdGeom.XformCommonAPI(ball).SetTranslate(origin + Gf.Vec3d(0., 0., height))
        with physics() as sim:
            bodies = {key: sim.scene.rigid_objects["/World/"+key] for key in BALLS}
            rises = {key: [] for key in BALLS}
            for _ in range(round(1.5 / sim.settings.dt)):
                sim.step(render=False)
                for key, body in bodies.items():
                    rises[key].append(body_pose(body)[2, 3] - rest[key])
            ratios = {}
            for key, samples in rises.items():
                landing = next(i for i, h in enumerate(samples) if h < .003)
                ratios[key] = max(samples[landing:]) / height
                assert abs(samples[-1]) < .001, (key, samples[-1])
            print("First bounce as fraction of drop", seed, task._good, ratios, flush=True)
            assert ratios[task._dead] < .2 and ratios[task._good] > .4, ratios
    assert sides == set(BALLS)


def shuffleboard(ctx):
    name = "slide_shuffle_puck"
    glides = {}
    for seed in seeds_for(name):
        task = load_task(name)
        task.setup(scene(ctx), seed=seed)
        with physics() as sim:
            settle(sim, 100)
            objects = sim.scene.rigid_objects
            axis = body_pose(objects["/World/Board"])[:3, 0]
            pucks = [objects["/World/"+key] for key in ("Blue", "Red")]
            starts = [body_pose(puck)[:3, 3] for puck in pucks]
            for puck in pucks:
                impulse(puck, linear=.40*axis)
            settle(sim, 400)
            runs = [1000.*(body_pose(puck)[:3, 3]-start) @ axis for puck, start in zip(pucks, starts, strict=True)]
            print(surface(seed), "blue and red free glide (mm)", np.round(runs, 1), flush=True)
            assert all(p.data.root_lin_vel_w[0].norm() < .003 for p in pucks)
            assert min(runs) > 25. and abs(runs[0]-runs[1]) < 5., runs
            glides[surface(seed)] = np.mean(runs)
    lengths = [glides[key] for key in sorted(glides)]
    assert len(lengths) == 6 and all(np.diff(lengths) < -5.), glides


def stack(ctx):
    name = "restack_loose_block"
    for seed in {loose_block(s): s for s in seeds_for(name)}.values():
        task = load_task(name)
        task.setup(scene(ctx), seed=seed)
        with physics() as sim:
            settle(sim, 100)
            objects = sim.scene.rigid_objects
            blocks = {k: objects["/World/"+link(k)] for k in BLUE}
            starts = {k: body_pose(b) for k, b in blocks.items()}
            along = -starts["BlueB"][:3, 0]
            for block in blocks.values():
                impulse(block, linear=.20*along)
            settle(sim, 125)
            distances = {k: 1000.*(body_pose(b)[:3, 3]-starts[k][:3, 3]) @ along for k, b in blocks.items()}
            print("Stack", task.loose, "coast distances (mm)", distances, flush=True)
            assert distances[task.loose] > 2.+max(v for k, v in distances.items() if k != task.loose), distances
            assert body_pose(objects["/World/TopB"])[2, 2] > .999


def caddy(ctx):
    from pxr import Gf, UsdGeom
    from scipy.spatial.transform import Rotation

    stage = scene(ctx)
    cases = []
    for x, packed in zip((-140., 140.), ENDS, strict=True):
        for y, state in zip((-240., 0., 240.), ("Empty", "Balanced", "Wrong"), strict=True):
            tag = packed+state
            stand = add(stage, tag+"Stand", "bench_peg_stand", x, y)
            # Start with the loop already threaded onto a real peg. The handle
            # and basket remain dynamic, and gravity sets the final angle.
            peg = local_frame(stand, "Peg")[:3, 3]*1000.
            # Start balanced loads slightly pitched. A rigid edge can excite an
            # oscillation on release even with the centre of mass below the peg.
            pitch = (2. if packed == "Left" else -2.) if state == "Balanced" else 0.
            rotation = Rotation.from_euler("y", pitch, degrees=True)
            origin = (x+peg[0], y, peg[2]+.6) - rotation.apply((0., 0., 140.))
            carrier = add(stage, tag, "swing_tool_caddy", *origin)
            UsdGeom.XformCommonAPI(carrier).SetRotate(Gf.Vec3f(0., pitch, 0.))
            basket = carrier.GetChild("Basket")
            select_variant(basket, "PackedAt", packed)
            report_contacts(carrier.GetChild("Grip"))
            if state != "Empty":
                side = packed if state == "Wrong" else next(end for end in ENDS if end != packed)
                seat = local_frame(basket, side)[:3, 3]*1000.
                centre = origin + rotation.apply(seat+(0., 0., .6))
                pack = add(stage, tag+"Pack", "cordless_tool_pack", *centre)
                UsdGeom.XformCommonAPI(pack).SetRotate(Gf.Vec3f(0., pitch, 0.))
            cases.append((tag, packed, state))
    with physics() as sim:
        hooks = [Contacts(sim, "/World/"+tag+"/Grip", "/World/"+tag+"Stand") for tag, _, _ in cases]
        loads = []
        for i in range(700):
            settle(sim, 1)
            if 50 <= i < 100:
                loads.append([h.read(.03).support[0, 2] for h in hooks])
            if i >= 575:
                for tag, _, state in cases:
                    if state == "Balanced":
                        tray = body_pose(sim.scene.rigid_objects["/World/"+tag+"/Basket"])
                        pitch = np.degrees(np.arcsin(tray[2, 0]))
                        assert abs(pitch) < .5, (tag, pitch)
        for (tag, packed, state), force in zip(cases, np.mean(loads, axis=0), strict=True):
            tray = body_pose(sim.scene.rigid_objects["/World/"+tag+"/Basket"])
            angle = np.degrees(np.arcsin(tray[2, 1]))
            print(tag, "angle (deg)", round(angle, 2), "peg load (N)", round(force, 3), flush=True)
            assert force > 2., tag
            if state == "Balanced":
                assert abs(angle) < 2., tag
            else:
                assert angle*(-1 if packed == "Left" else 1) > 5., tag


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer-gpu", type=int, default=0)
    args = parser.parse_args()
    with application(args.renderer_gpu):
        import omni.usd

        ctx = omni.usd.get_context()
        egg(ctx)
        tennis(ctx)
        shuffleboard(ctx)
        stack(ctx)
        caddy(ctx)
